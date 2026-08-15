"""Switch platform for KKL BLE integration."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.switch import (
    SwitchDeviceClass,
    SwitchEntity,
    SwitchEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import KKLDataUpdateCoordinator
from .protocol import KKLBLEMeterSocket

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up KKL BLE switches from a config entry."""
    coordinator: KKLDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    if isinstance(coordinator.device, KKLBLEMeterSocket):
        async_add_entities([KKLBLEOutletSwitch(coordinator)])


class KKLBLEOutletSwitch(CoordinatorEntity[KKLDataUpdateCoordinator], SwitchEntity):
    """Representation of KKL BLE metering socket relay switch."""

    _attr_has_entity_name = True
    _attr_translation_key = "outlet"
    _attr_device_class = SwitchDeviceClass.OUTLET

    def __init__(self, coordinator: KKLDataUpdateCoordinator) -> None:
        """Initialize the switch."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.mac}_outlet"
        self._attr_device_info = coordinator.device.device_info

    @property
    def is_on(self) -> bool | None:
        """Return true if relay is on."""
        if isinstance(self.coordinator.device, KKLBLEMeterSocket):
            return self.coordinator.device.data.is_on
        return None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the outlet relay on."""
        if isinstance(self.coordinator.device, KKLBLEMeterSocket):
            cmd_frame = self.coordinator.device.build_set_onoff_command(is_on=True)
            await self.coordinator.async_send_command(cmd_frame, wait_response=True)
            self.coordinator.device.data.is_on = True
            self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the outlet relay off."""
        if isinstance(self.coordinator.device, KKLBLEMeterSocket):
            cmd_frame = self.coordinator.device.build_set_onoff_command(is_on=False)
            await self.coordinator.async_send_command(cmd_frame, wait_response=True)
            self.coordinator.device.data.is_on = False
            self.async_write_ha_state()
