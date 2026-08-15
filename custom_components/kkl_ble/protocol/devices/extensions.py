"""Extensible device class skeletons for future KKL platform devices."""
from __future__ import annotations

import logging
from typing import Any

from ...const import KKLDeviceType
from .base import KKLDeviceBase

_LOGGER = logging.getLogger(__name__)


class KKLBLEMultipleSwitch(KKLDeviceBase):
    """Device class for KKL BLE Multi-gang Switches (多路开关/分控插座)."""

    def __init__(self, mac: str, sn: str, pin: str | None = None, name: str | None = None, mode: int = 1) -> None:
        super().__init__(mac=mac, sn=sn, pin=pin, name=name, device_type=KKLDeviceType.MULTIPLE, mode=mode)
        self.gang_states: dict[int, bool] = {1: False, 2: False, 3: False, 4: False}

    def parse_payload(self, payload: bytes) -> None:
        """Parse multi-gang switch state payload."""
        if len(payload) >= 2:
            mask = payload[1]
            for i in range(1, 5):
                self.gang_states[i] = bool(mask & (1 << (i - 1)))

    def build_poll_command(self) -> bytes:
        """Build command to poll multi-switch state."""
        return bytes([0x10, 0x00])


class KKLBLEPowerMeter(KKLDeviceBase):
    """Device class for KKL BLE Electricity Meter (电表)."""

    def __init__(self, mac: str, sn: str, pin: str | None = None, name: str | None = None, mode: int = 1) -> None:
        super().__init__(mac=mac, sn=sn, pin=pin, name=name, device_type=KKLDeviceType.METER, mode=mode)
        self.total_energy: float = 0.0
        self.surplus_energy: float = 0.0
        self.switch_state: bool = True

    def parse_payload(self, payload: bytes) -> None:
        """Parse electricity meter telemetry payload."""
        if len(payload) >= 9:
            self.switch_state = bool(payload[0] == 1)
            raw_total = (payload[1] << 24) | (payload[2] << 16) | (payload[3] << 8) | payload[4]
            raw_surplus = (payload[5] << 24) | (payload[6] << 16) | (payload[7] << 8) | payload[8]
            self.total_energy = round(raw_total / 100.0, 2)
            self.surplus_energy = round(raw_surplus / 100.0, 2)

    def build_poll_command(self) -> bytes:
        """Build command to poll electricity meter."""
        return bytes([0x20, 0x00])


class KKLBLEAirController(KKLDeviceBase):
    """Device class for KKL BLE AC IR Remote Controller (空调控制器)."""

    def __init__(self, mac: str, sn: str, pin: str | None = None, name: str | None = None, mode: int = 1) -> None:
        super().__init__(mac=mac, sn=sn, pin=pin, name=name, device_type=KKLDeviceType.AIR_CONTROLLER, mode=mode)
        self.power: bool = False
        self.target_temperature: int = 26
        self.mode_str: str = "cool"
        self.fan_speed: str = "auto"

    def parse_payload(self, payload: bytes) -> None:
        """Parse AC controller state payload."""
        if len(payload) >= 4:
            self.power = bool(payload[0] == 1)
            self.target_temperature = payload[1]

    def build_poll_command(self) -> bytes:
        """Build command to poll AC state."""
        return bytes([0x30, 0x00])


class KKLBLEBatteryCharger(KKLDeviceBase):
    """Device class for KKL BLE Battery Charger (充电桩)."""

    def __init__(self, mac: str, sn: str, pin: str | None = None, name: str | None = None, mode: int = 1) -> None:
        super().__init__(mac=mac, sn=sn, pin=pin, name=name, device_type=KKLDeviceType.BATTERY_CHARGER, mode=mode)
        self.is_charging: bool = False
        self.charged_energy: float = 0.0
        self.charging_time_seconds: int = 0

    def parse_payload(self, payload: bytes) -> None:
        """Parse battery charger state."""
        if len(payload) >= 6:
            self.is_charging = bool(payload[0] == 1)
            raw_e = (payload[1] << 16) | (payload[2] << 8) | payload[3]
            self.charged_energy = round(raw_e / 1000.0, 3)

    def build_poll_command(self) -> bytes:
        """Build command to poll charger."""
        return bytes([0x40, 0x00])


class KKLBLESensor(KKLDeviceBase):
    """Device class for KKL BLE Environmental / Water Sensor (传感器)."""

    def __init__(self, mac: str, sn: str, pin: str | None = None, name: str | None = None, mode: int = 1) -> None:
        super().__init__(mac=mac, sn=sn, pin=pin, name=name, device_type=KKLDeviceType.SENSOR, mode=mode)
        self.battery_level: int = 100
        self.water_leak_detected: bool = False

    def parse_payload(self, payload: bytes) -> None:
        """Parse sensor report payload."""
        if len(payload) >= 2:
            self.water_leak_detected = bool(payload[0] == 1)
            self.battery_level = payload[1]

    def build_poll_command(self) -> bytes:
        """Build command to poll sensor."""
        return bytes([0x50, 0x00])
