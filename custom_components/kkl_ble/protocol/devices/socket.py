"""KKL Bluetooth Metering Socket device handler."""
from __future__ import annotations

import logging
from typing import Any

from ...const import (
    DEFAULT_ELECTRIC_PRICE,
    DEFAULT_POWER_LIMIT,
    KKLDeviceType,
    PowerOnState,
    SocketClearType,
)
from ..commands import (
    SocketData,
    build_clear_zero_cmd,
    build_get_socket_data_cmd,
    build_set_cfg_meter_cmd,
    build_set_inching_cmd,
    build_set_onoff_cmd,
    build_set_power_limit_cmd,
    build_set_power_on_status_cmd,
    parse_socket_data_payload,
)
from .base import KKLDeviceBase

_LOGGER = logging.getLogger(__name__)


class KKLBLEMeterSocket(KKLDeviceBase):
    """Device class for KKL BLE Metering Socket (控控乐 蓝牙计量插座)."""

    def __init__(
        self,
        mac: str,
        sn: str,
        pin: str | None = None,
        name: str | None = None,
        electric_price: float = DEFAULT_ELECTRIC_PRICE,
        power_limit: int = DEFAULT_POWER_LIMIT,
        mode: int = 1,
    ) -> None:
        """Initialize the metering socket."""
        super().__init__(
            mac=mac,
            sn=sn,
            pin=pin,
            name=name,
            device_type=KKLDeviceType.SOCKET,
            mode=mode,
        )
        self.electric_price = electric_price
        self.power_limit = power_limit
        self.data: SocketData = SocketData(
            unit_price=electric_price,
            power_limit=power_limit,
        )

        clean_mac = self.mac.upper()
        if clean_mac.startswith("24:10") or clean_mac.endswith("04:A5") or "04A5" in (self.sn or ""):
            self.model = "YM-S1-BE"
            self.firmware_version = "V5"
        elif clean_mac.startswith("25:12") or clean_mac.endswith("C4:B3") or "C4B3" in (self.sn or ""):
            self.model = "YM-S1-BES"
            self.firmware_version = "V4"
        else:
            self.model = "YM-S1"
            self.firmware_version = "V4"

    def parse_payload(self, payload: bytes) -> None:
        """Parse received socket telemetry and update data model."""
        parsed = parse_socket_data_payload(payload, default_price=self.electric_price)
        if self.data and getattr(self.data, "energy", 0.0) > 0:
            if parsed.energy < self.data.energy and parsed.energy == 0.0:
                parsed.energy = self.data.energy
                parsed.cost = round(parsed.energy * parsed.unit_price, 2)
                parsed.co2_emission = round(parsed.energy * 0.785, 3)
        self.data = parsed

    def build_poll_command(self) -> bytes:
        """Build command frame to query real-time socket data (sync_socket_data)."""
        return build_get_socket_data_cmd(self.mac, mode=self.mode)

    def build_set_onoff_command(self, is_on: bool) -> bytes:
        """Build command frame to switch relay ON or OFF (set_dev_onoff)."""
        return build_set_onoff_cmd(self.mac, is_on=is_on, mode=self.mode)

    def build_clear_zero_command(self, clear_type: SocketClearType) -> bytes:
        """Build command frame to clear statistics (clear_zero)."""
        return build_clear_zero_cmd(self.mac, clear_type=clear_type, mode=self.mode)

    def build_set_cfg_meter_command(
        self,
        unit_price: float | None = None,
        power_threshold: int | None = None,
    ) -> bytes:
        """Build command frame to configure electric price and power threshold."""
        price = unit_price if unit_price is not None else self.electric_price
        thresh = power_threshold if power_threshold is not None else 0
        self.electric_price = price
        return build_set_cfg_meter_cmd(
            self.mac,
            unit_price=price,
            power_threshold=thresh,
            mode=self.mode,
        )

    def build_set_power_limit_command(
        self,
        upper_limit: int,
        lower_limit: int = 0,
    ) -> bytes:
        """Build command frame to configure power overload/alarm limit."""
        self.power_limit = upper_limit
        return build_set_power_limit_cmd(
            self.mac,
            upper_limit=upper_limit,
            lower_limit=lower_limit,
            mode=self.mode,
        )

    def build_set_power_on_status_command(self, status: PowerOnState) -> bytes:
        """Build command frame to configure power-on default state."""
        self.data.power_on_status = status
        return build_set_power_on_status_cmd(self.mac, status=status, mode=self.mode)

    def build_set_inching_command(self, enable: bool, duration_seconds: int) -> bytes:
        """Build command frame to configure inching switch duration."""
        self.data.inching_switch = enable
        self.data.inching_time = duration_seconds
        return build_set_inching_cmd(
            self.mac,
            enable=enable,
            duration_seconds=duration_seconds,
            mode=self.mode,
        )
