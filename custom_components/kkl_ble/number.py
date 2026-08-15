"""Number platform for KKL BLE integration."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfPower, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import KKLDataUpdateCoordinator
from .protocol import KKLBLEMeterSocket

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class KKLNumberEntityDescription(NumberEntityDescription):
    """Class describing KKL number entities."""

    get_value_fn: Callable[[KKLBLEMeterSocket], float] = lambda dev: 0.0
    set_value_fn: Callable[[KKLBLEMeterSocket, float], Any] = lambda dev, val: None


NUMBER_DESCRIPTIONS: tuple[KKLNumberEntityDescription, ...] = (
    KKLNumberEntityDescription(
        key="electric_price",
        translation_key="electric_price",
        native_min_value=0.01,
        native_max_value=10.0,
        native_step=0.01,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        get_value_fn=lambda dev: dev.electric_price,
        set_value_fn=lambda dev, val: dev.build_set_cfg_meter_command(unit_price=val),
    ),
    KKLNumberEntityDescription(
        key="power_limit",
        translation_key="power_limit",
        device_class=NumberDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        native_min_value=100,
        native_max_value=4000,
        native_step=50,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        get_value_fn=lambda dev: float(dev.power_limit),
        set_value_fn=lambda dev, val: dev.build_set_power_limit_command(upper_limit=int(val)),
    ),
    KKLNumberEntityDescription(
        key="inching_time",
        translation_key="inching_time",
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        native_min_value=1,
        native_max_value=3600,
        native_step=1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        get_value_fn=lambda dev: float(dev.data.inching_time),
        set_value_fn=lambda dev, val: dev.build_set_inching_command(enable=dev.data.inching_switch, duration_seconds=int(val)),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up KKL BLE numbers from a config entry."""
    coordinator: KKLDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    if isinstance(coordinator.device, KKLBLEMeterSocket):
        entities = [
            KKLBLENumberEntity(coordinator, description)
            for description in NUMBER_DESCRIPTIONS
        ]
        async_add_entities(entities)


class KKLBLENumberEntity(CoordinatorEntity[KKLDataUpdateCoordinator], NumberEntity):
    """Representation of a KKL BLE configurable number."""

    entity_description: KKLNumberEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: KKLDataUpdateCoordinator,
        description: KKLNumberEntityDescription,
    ) -> None:
        """Initialize the number entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.mac}_{description.key}"
        self._attr_device_info = coordinator.device.device_info

    @property
    def native_value(self) -> float | None:
        """Return current value."""
        if isinstance(self.coordinator.device, KKLBLEMeterSocket):
            return self.entity_description.get_value_fn(self.coordinator.device)
        return None

    async def async_set_native_value(self, value: float) -> None:
        """Update the current value on the device."""
        if isinstance(self.coordinator.device, KKLBLEMeterSocket):
            cmd_frame = self.entity_description.set_value_fn(self.coordinator.device, value)
            if cmd_frame is not None:
                await self.coordinator.async_send_command(cmd_frame, wait_response=True)
            self.async_write_ha_state()
