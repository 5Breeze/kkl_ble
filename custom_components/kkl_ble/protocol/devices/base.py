"""Base device class for all KKL BLE devices."""
from __future__ import annotations

from abc import ABC, abstractmethod
import logging
from typing import Any

try:
    from homeassistant.helpers.device_registry import (
        CONNECTION_BLUETOOTH,
        DeviceInfo,
    )
except ImportError:
    CONNECTION_BLUETOOTH = "bluetooth"
    # Fallback for standalone protocol usage and testing
    class DeviceInfo(dict):  # type: ignore[no-redef]
        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)

from ...const import DOMAIN, KKLDeviceType
from ..framing import FrameReassembler

_LOGGER = logging.getLogger(__name__)


class KKLDeviceBase(ABC):
    """Abstract base class for KKL BLE devices."""

    def __init__(
        self,
        mac: str,
        sn: str,
        pin: str | None = None,
        name: str | None = None,
        device_type: KKLDeviceType = KKLDeviceType.SOCKET,
        mode: int = 1,
    ) -> None:
        """Initialize the base device."""
        self.mac = mac.upper()
        self.sn = sn
        self.pin = pin
        self.device_type = device_type
        self.mode = mode
        self.name = name or f"KKL {device_type.value.capitalize()} ({self.mac[-5:].replace(':', '')})"
        self.model = f"KKL-{device_type.value.upper()}"
        self.firmware_version = "1.0.0"
        self.protocol_mode: str = "協商中 (Probing)"
        self.protocol_attributes: dict[str, Any] = {}
        self.rssi: int | None = None
        self.available: bool = False

        self.reassembler = FrameReassembler(self.mac, mode=mode)
        self._update_callbacks: list[Any] = []

    def register_callback(self, callback: Any) -> None:
        """Register a callback for state changes."""
        if callback not in self._update_callbacks:
            self._update_callbacks.append(callback)

    def unregister_callback(self, callback: Any) -> None:
        """Unregister a callback for state changes."""
        if callback in self._update_callbacks:
            self._update_callbacks.remove(callback)

    def notify_callbacks(self) -> None:
        """Trigger all registered callbacks."""
        for callback in self._update_callbacks:
            try:
                callback()
            except Exception as err:
                _LOGGER.error("Error in KKL device callback: %s", err)

    def handle_notification_chunk(self, chunk: bytes) -> bytes | None:
        """Process incoming raw notification chunk from BLE.

        Returns full payload if reassembly is completed, else None.
        """
        payload = self.reassembler.push_chunk(chunk)
        if payload is not None:
            self.parse_payload(payload)
            self.available = True
            self.notify_callbacks()
            return payload
        return None

    @abstractmethod
    def parse_payload(self, payload: bytes) -> None:
        """Parse complete reassembled payload and update internal device state."""

    @abstractmethod
    def build_poll_command(self) -> bytes:
        """Build binary frame to poll current telemetry / state from device."""

    @property
    def device_info(self) -> DeviceInfo:
        """Return Home Assistant DeviceInfo for device registry."""
        info = DeviceInfo(
            identifiers={(DOMAIN, self.mac)},
            connections={(CONNECTION_BLUETOOTH, self.mac)},
            name=self.name,
            manufacturer="KKL / Yunmu",
            model=self.model,
            sw_version=self.firmware_version,
        )
        clean_sn = self.sn.strip() if self.sn else ""
        if clean_sn and clean_sn != self.mac and clean_sn != self.mac.replace(":", ""):
            info["serial_number"] = clean_sn
        return info
