"""Select platform for KKL BLE integration."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PowerOnState
from .coordinator import KKLDataUpdateCoordinator
from .protocol import KKLBLEMeterSocket

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up KKL BLE select entities from a config entry."""
    coordinator: KKLDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    if isinstance(coordinator.device, KKLBLEMeterSocket):
        async_add_entities([KKLBLEPowerOnStatusSelect(coordinator)])


class KKLBLEPowerOnStatusSelect(CoordinatorEntity[KKLDataUpdateCoordinator], SelectEntity):
    """Representation of KKL power-on default state select."""

    _attr_has_entity_name = True
    _attr_translation_key = "power_on_status"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = [state.value for state in PowerOnState]

    def __init__(self, coordinator: KKLDataUpdateCoordinator) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.mac}_power_on_status"
        self._attr_device_info = coordinator.device.device_info

    @property
    def current_option(self) -> str | None:
        """Return current selected option."""
        if isinstance(self.coordinator.device, KKLBLEMeterSocket):
            return self.coordinator.device.data.power_on_status.value
        return None

    async def async_select_option(self, option: str) -> None:
        """Change power on status."""
        if isinstance(self.coordinator.device, KKLBLEMeterSocket):
            state = PowerOnState(option)
            cmd_frame = self.coordinator.device.build_set_power_on_status_command(state)
            await self.coordinator.async_send_command(cmd_frame, wait_response=True)
            self.coordinator.device.data.power_on_status = state
            self.async_write_ha_state()
