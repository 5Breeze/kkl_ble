"""Button platform for KKL BLE integration."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, SocketClearType
from .coordinator import KKLDataUpdateCoordinator
from .protocol import KKLBLEMeterSocket

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class KKLButtonEntityDescription(ButtonEntityDescription):
    """Class describing KKL button entities."""

    press_action: Callable[[KKLDataUpdateCoordinator], Any] = lambda coord: None


BUTTON_DESCRIPTIONS: tuple[KKLButtonEntityDescription, ...] = (
    KKLButtonEntityDescription(
        key="sync_data",
        translation_key="sync_data",
        device_class=ButtonDeviceClass.UPDATE,
        press_action=lambda coord: coord.async_request_refresh(),
    ),
    KKLButtonEntityDescription(
        key="clear_energy",
        translation_key="clear_energy",
        entity_category=EntityCategory.CONFIG,
        press_action=lambda coord: _async_clear(coord, SocketClearType.ENERGY),
    ),
    KKLButtonEntityDescription(
        key="clear_time",
        translation_key="clear_time",
        entity_category=EntityCategory.CONFIG,
        press_action=lambda coord: _async_clear(coord, SocketClearType.TIME),
    ),
    KKLButtonEntityDescription(
        key="clear_cost",
        translation_key="clear_cost",
        entity_category=EntityCategory.CONFIG,
        press_action=lambda coord: _async_clear(coord, SocketClearType.COST),
    ),
    KKLButtonEntityDescription(
        key="clear_all",
        translation_key="clear_all",
        entity_category=EntityCategory.CONFIG,
        press_action=lambda coord: _async_clear(coord, SocketClearType.ALL),
    ),
)


async def _async_clear(coord: KKLDataUpdateCoordinator, clear_type: SocketClearType) -> None:
    """Send clear zero command and refresh."""
    if isinstance(coord.device, KKLBLEMeterSocket):
        cmd = coord.device.build_clear_zero_command(clear_type)
        await coord.async_send_command(cmd, wait_response=True)
        await coord.async_request_refresh()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up KKL BLE buttons from a config entry."""
    coordinator: KKLDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    if isinstance(coordinator.device, KKLBLEMeterSocket):
        entities = [
            KKLBLEButtonEntity(coordinator, description)
            for description in BUTTON_DESCRIPTIONS
        ]
        async_add_entities(entities)


class KKLBLEButtonEntity(CoordinatorEntity[KKLDataUpdateCoordinator], ButtonEntity):
    """Representation of a KKL BLE action button."""

    entity_description: KKLButtonEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: KKLDataUpdateCoordinator,
        description: KKLButtonEntityDescription,
    ) -> None:
        """Initialize the button."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.mac}_{description.key}"
        self._attr_device_info = coordinator.device.device_info

    async def async_press(self) -> None:
        """Handle button press."""
        result = self.entity_description.press_action(self.coordinator)
        if result is not None:
            await result
