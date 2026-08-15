"""DataUpdateCoordinator and BLE client manager for KKL BLE integration."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakError

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIMEOUT,
    DOMAIN,
    ISSC_CHAR_RX_UUID,
    ISSC_CHAR_TX_UUID,
    ISSC_SERVICE_UUID,
)
from .protocol import KKLBLEMeterSocket, KKLDeviceBase, chunk_frame
from .protocol.cloud_api import KKLCloudClient

_LOGGER = logging.getLogger(__name__)


class KKLDataUpdateCoordinator(DataUpdateCoordinator[KKLDeviceBase]):
    """Data update coordinator for KKL BLE devices."""

    def __init__(
        self,
        hass: HomeAssistant,
        device: KKLDeviceBase,
        token: str | None = None,
        scan_interval_sec: int = DEFAULT_SCAN_INTERVAL,
    ) -> None:
        """Initialize KKL BLE coordinator."""
        self.device = device
        self.mac = device.mac
        self._client: BleakClient | None = None
        self._lock = asyncio.Lock()
        self._connected = False
        self._cached_working_frame: bytes | None = None
        self._response_future: asyncio.Future[bytes] | None = None
        self._failed_poll_count: int = 0
        self._ble_device: Any | None = None
        self.cloud_client: KKLCloudClient | None = KKLCloudClient(token) if token else None

        # Register device update listener to notify HA entities
        self.device.register_callback(self._on_device_updated)

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.mac}",
            update_interval=timedelta(seconds=scan_interval_sec),
        )

    def set_token(self, token: str | None) -> None:
        """Update cloud token dynamically."""
        if token and token.strip():
            self.cloud_client = KKLCloudClient(token.strip())
        else:
            self.cloud_client = None

    @callback
    def _on_device_updated(self) -> None:
        """Callback when device internal data is updated."""
        self._async_sync_device_registry()
        self.async_set_updated_data(self.device)

    def _async_sync_device_registry(self) -> None:
        """Update Home Assistant device registry with latest model, firmware and SN."""
        try:
            from homeassistant.helpers import device_registry as dr
            dev_reg = dr.async_get(self.hass)
            device_entry = dev_reg.async_get_device(identifiers={(DOMAIN, self.mac)})
            if device_entry:
                dev_reg.async_update_device(
                    device_entry.id,
                    model=self.device.model,
                    sw_version=self.device.firmware_version,
                    serial_number=self.device.sn,
                )
        except Exception as err:
            _LOGGER.debug("Could not sync device registry for %s: %s", self.mac, err)

    @callback
    def handle_bluetooth_advertisement(
        self, service_info: BluetoothServiceInfoBleak, change: Any = None
    ) -> None:
        """Handle incoming Bluetooth advertisements from HA bluetooth scanner."""
        self.device.rssi = service_info.rssi
        if service_info.device:
            self._ble_device = service_info.device
        if service_info.advertisement.local_name:
            _LOGGER.debug(
                "Advertisement from %s (RSSI: %d, Name: %s)",
                self.mac,
                service_info.rssi,
                service_info.advertisement.local_name,
            )
        # Proactively trigger reconnect when fresh advertisement is heard after a disconnect
        if not self._connected and self.device.available:
            self.hass.async_create_task(self.async_request_refresh())

    def _get_ble_device(self) -> Any:
        """Fetch fresh connectable BLE device from HA bluetooth manager."""
        dev = bluetooth.async_ble_device_from_address(
            self.hass, self.mac, connectable=True
        )
        if dev is not None:
            self._ble_device = dev
        if not self._ble_device:
            _LOGGER.debug("BLE device %s waiting for fresh advertisement from HA bluetooth cache", self.mac)
        return self._ble_device

    async def async_connect(self) -> bool:
        """Establish BLE connection and enable notifications."""
        if self._connected and self._client and self._client.is_connected:
            return True

        ble_device = self._get_ble_device()
        if not ble_device:
            self.device.available = False
            return False

        # Clean up any stale client instance before connecting
        if self._client is not None:
            try:
                if self._client.is_connected:
                    await self._client.disconnect()
            except Exception:
                pass
            self._client = None

        try:
            _LOGGER.debug("Connecting to KKL BLE device %s...", self.mac)
            try:
                from bleak_retry_connector import establish_connection, BleakClientWithServiceCache
                self._client = await establish_connection(
                    BleakClientWithServiceCache,
                    ble_device,
                    self.device.name,
                    disconnected_callback=self._on_disconnected,
                    max_attempts=2,
                )
            except ImportError:
                self._client = BleakClient(
                    ble_device,
                    disconnected_callback=self._on_disconnected,
                    timeout=DEFAULT_TIMEOUT,
                )
                await self._client.connect()

            # Subscribe to RX Notification Characteristic
            await self._client.start_notify(
                ISSC_CHAR_RX_UUID, self._on_notification_received
            )
            # Brief delay after subscription before sending commands (matches miniprogram J(200))
            await asyncio.sleep(0.3)
            self._connected = True
            self.device.available = True
            self._failed_poll_count = 0
            _LOGGER.debug("Connected and subscribed to %s", self.mac)
            return True

        except (BleakError, asyncio.TimeoutError, Exception) as err:
            _LOGGER.warning("Failed to connect to %s: %s", self.mac, err)
            if self._client is not None:
                try:
                    if self._client.is_connected:
                        await self._client.disconnect()
                except Exception:
                    pass
                self._client = None
            self._ble_device = None
            self._connected = False
            return False

    @callback
    def _on_disconnected(self, client: BleakClient) -> None:
        """Handle BLE disconnection."""
        _LOGGER.debug("Disconnected from KKL BLE device %s", self.mac)
        self._connected = False
        self._client = None
        self._ble_device = None
        self.device.reassembler.reset()
        if self._response_future and not self._response_future.done():
            self._response_future.cancel()
        self._on_device_updated()

    @callback
    def _on_notification_received(self, sender: Any, data: bytearray) -> None:
        """Handle incoming notification chunk from device."""
        raw_bytes = bytes(data)
        _LOGGER.info(
            "Received BLE notification from %s (%d bytes): %s",
            self.mac,
            len(raw_bytes),
            raw_bytes.hex(),
        )
        full_payload = self.device.handle_notification_chunk(raw_bytes)
        if full_payload is None and len(raw_bytes) == 18 and raw_bytes.startswith(b"\xca\xc4"):
            # Single-chunk V5 raw telemetry format (04A5)
            try:
                self.device.parse_payload(raw_bytes)
                self.device.available = True
                self.device.notify_callbacks()
                full_payload = raw_bytes
            except Exception as err:
                _LOGGER.debug("Error parsing raw V5 notification for %s: %s", self.mac, err)

        if full_payload is not None:
            _LOGGER.info(
                "Successfully reassembled payload from %s (%d bytes): %s",
                self.mac,
                len(full_payload),
                full_payload.hex(),
            )
            if self._response_future and not self._response_future.done():
                self._response_future.set_result(full_payload)

    async def async_send_command(
        self,
        frame: bytes,
        wait_response: bool = True,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> bytes | None:
        """Send command frame over BLE in 20-byte chunks and optionally wait for response."""
        async with self._lock:
            if not await self.async_connect():
                _LOGGER.warning("Cannot send command: %s not connected", self.mac)
                return None

            chunks = chunk_frame(frame, chunk_size=20)
            if wait_response:
                loop = asyncio.get_running_loop()
                self._response_future = loop.create_future()
                self.device.reassembler.reset()

            try:
                _LOGGER.info(
                    "Sending command frame to %s (len=%d, %d chunks): %s",
                    self.mac,
                    len(frame),
                    len(chunks),
                    frame.hex(),
                )
                for idx, chunk in enumerate(chunks):
                    _LOGGER.debug(
                        "Writing chunk %d/%d to %s: %s",
                        idx + 1,
                        len(chunks),
                        self.mac,
                        chunk.hex(),
                    )
                    await self._client.write_gatt_char(
                        ISSC_CHAR_TX_UUID, chunk, response=False
                    )
                    if len(chunks) > 1:
                        await asyncio.sleep(0.1)

                if wait_response and self._response_future:
                    response = await asyncio.wait_for(self._response_future, timeout=timeout)
                    return response

            except asyncio.TimeoutError:
                _LOGGER.warning("Timeout waiting for response from %s", self.mac)
                return None
            except (BleakError, Exception) as err:
                _LOGGER.error("Error transmitting command to %s: %s", self.mac, err)
                return None
            finally:
                self._response_future = None

        return None

    async def _async_update_data(self) -> KKLDeviceBase:
        """Periodic update task to poll live socket telemetry directly via BLE."""
        # 1. Background cloud task: Token renewal & device SN mapping
        session = async_get_clientsession(self.hass)
        dynamic_bytecode = None
        if self.cloud_client:
            try:
                dev_label = f"{self.device.name} (SN: {self.device.sn or 'unknown'}, MAC: {self.mac})"
                await self.cloud_client.async_refresh_token(session, label=dev_label)
                dev_meta = await self.cloud_client.async_resolve_device_metadata(session, self.mac)
                if dev_meta:
                    if dev_meta.get("sn"):
                        self.device.sn = str(dev_meta["sn"])
                    if dev_meta.get("version") or dev_meta.get("soft_ver"):
                        self.device.firmware_version = str(dev_meta.get("version") or dev_meta.get("soft_ver"))
                    if dev_meta.get("device_model") or dev_meta.get("model"):
                        self.device.model = str(dev_meta.get("device_model") or dev_meta.get("model"))
                    self._async_sync_device_registry()
                if self.device.sn and self.device.sn.startswith("KK"):
                    dynamic_bytecode = await self.cloud_client.async_fetch_sync_bytecode(session, self.device.sn)
            except Exception as err:
                _LOGGER.debug("Cloud sync check failed for %s: %s", self.mac, err)

        # 2. Build candidate frames: prioritized by cached working frame, device model / MAC
        candidate_frames: list[bytes] = []
        if self._cached_working_frame:
            candidate_frames.append(self._cached_working_frame)

        from .protocol.commands import create_long_frame

        f_v4 = create_long_frame(self.mac, bytes([0xd3, 0xdb, 0xd3]), mode=1)
        f_v5 = bytes([0xb1, 0xb0, 0xb1])
        f_v5_alt = bytes([0xb8, 0xb0, 0xb8])
        f_v4_mode3 = create_long_frame(self.mac, bytes([0xd3, 0xdb, 0xd3]), mode=3)

        # Distinct device preset selection:
        clean_mac = self.mac.upper()
        is_v5 = bool(
            clean_mac.startswith("24:10")
            or clean_mac.endswith("04:A5")
            or "04A5" in (self.device.sn or "")
            or "04A5" in self.device.name
        )

        ordered_presets = [f_v5, f_v5_alt, f_v4, f_v4_mode3] if is_v5 else [f_v4, f_v4_mode3, f_v5, f_v5_alt]
        for f in ordered_presets:
            if f not in candidate_frames:
                candidate_frames.append(f)

        if dynamic_bytecode:
            dyn_bytes = bytes(dynamic_bytecode)
            if dyn_bytes not in candidate_frames:
                candidate_frames.append(dyn_bytes)
            f_dyn = create_long_frame(self.mac, dyn_bytes, mode=1)
            if f_dyn not in candidate_frames:
                candidate_frames.append(f_dyn)

        # 1. Connect once for this polling cycle
        if not await self.async_connect():
            self._failed_poll_count += 1
            if self._failed_poll_count < 6 and self.device.data.voltage > 0:
                _LOGGER.debug(
                    "Transient BLE connection miss for %s (%d/6), retaining active state",
                    self.mac,
                    self._failed_poll_count,
                )
                return self.device

            self.device.available = False
            raise UpdateFailed(
                f"KKL BLE device {self.mac} could not be connected ({self._failed_poll_count} consecutive misses)"
            )

        response = None
        for frame in candidate_frames:
            timeout = 2.5 if frame == self._cached_working_frame else 3.0
            response = await self.async_send_command(frame, wait_response=True, timeout=timeout)
            if response is not None:
                self._cached_working_frame = frame
                _LOGGER.info(
                    "Successfully received live BLE response for %s with frame %s",
                    self.mac,
                    frame.hex(),
                )
                break

        if response is not None:
            self.device.parse_payload(response)
            self.device.available = True
            self._failed_poll_count = 0

            # Auto-detect firmware version and model from protocol response
            if len(response) == 18 or response.startswith(b"\xca\xc4"):
                if self.device.firmware_version in ("1.0.0", "unknown"):
                    self.device.firmware_version = "V5"
                if self.device.model.startswith("KKL-"):
                    self.device.model = "YM-S1-BE"
            elif len(response) >= 24 or self._cached_working_frame == f_v4:
                if self.device.firmware_version in ("1.0.0", "unknown"):
                    self.device.firmware_version = "V4"
                if self.device.model.startswith("KKL-"):
                    self.device.model = "YM-S1-BES"

            self._async_sync_device_registry()

            _LOGGER.info(
                "Live BLE telemetry from %s: %s V, %s W, %s kWh",
                self.mac,
                self.device.data.voltage,
                self.device.data.power,
                self.device.data.energy,
            )
            return self.device

        # If connected but no response was received, disconnect to allow fresh reconnection on next cycle
        await self.async_disconnect()

        # Handle transient polling failures gracefully (retain last known state for up to 6 cycles)
        self._failed_poll_count += 1
        if self._failed_poll_count < 6 and self.device.data.voltage > 0:
            _LOGGER.debug(
                "Transient BLE poll miss for %s (%d/6), retaining active state",
                self.mac,
                self._failed_poll_count,
            )
            return self.device

        # If BLE communication failed 6 times consecutively, mark entity as unavailable
        self.device.available = False
        raise UpdateFailed(f"KKL BLE device {self.mac} did not respond to Bluetooth query ({self._failed_poll_count} consecutive misses)")

    async def async_disconnect(self) -> None:
        """Disconnect BLE client."""
        async with self._lock:
            if self._client:
                try:
                    if self._client.is_connected:
                        await self._client.stop_notify(ISSC_CHAR_RX_UUID)
                        await self._client.disconnect()
                except Exception as err:
                    _LOGGER.debug("Error while disconnecting %s: %s", self.mac, err)
                finally:
                    self._client = None
                    self._connected = False
