"""Sensor platform for KKL BLE integration."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EntityCategory,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfMass,
    UnitOfPower,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import KKLDataUpdateCoordinator
from .protocol import KKLBLEMeterSocket, KKLDeviceBase


@dataclass(frozen=True)
class KKLSensorEntityDescription(SensorEntityDescription):
    """Description for KKL sensor entities."""

    value_fn: Callable[[KKLDeviceBase], Any] = lambda device: None


SOCKET_SENSOR_DESCRIPTIONS: tuple[KKLSensorEntityDescription, ...] = (
    KKLSensorEntityDescription(
        key="voltage",
        translation_key="voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        value_fn=lambda dev: getattr(dev, "data", None).voltage if isinstance(dev, KKLBLEMeterSocket) else None,
    ),
    KKLSensorEntityDescription(
        key="current",
        translation_key="current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=3,
        value_fn=lambda dev: getattr(dev, "data", None).current if isinstance(dev, KKLBLEMeterSocket) else None,
    ),
    KKLSensorEntityDescription(
        key="power",
        translation_key="power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=1,
        value_fn=lambda dev: getattr(dev, "data", None).power if isinstance(dev, KKLBLEMeterSocket) else None,
    ),
    KKLSensorEntityDescription(
        key="power_factor",
        translation_key="power_factor",
        device_class=SensorDeviceClass.POWER_FACTOR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda dev: getattr(dev, "data", None).power_factor if isinstance(dev, KKLBLEMeterSocket) else None,
    ),
    KKLSensorEntityDescription(
        key="energy",
        translation_key="energy",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=3,
        value_fn=lambda dev: getattr(dev, "data", None).energy if isinstance(dev, KKLBLEMeterSocket) else None,
    ),
    KKLSensorEntityDescription(
        key="cost",
        translation_key="cost",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda dev: getattr(dev, "data", None).cost if isinstance(dev, KKLBLEMeterSocket) else None,
    ),
    KKLSensorEntityDescription(
        key="duration",
        translation_key="duration",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda dev: getattr(dev, "data", None).duration if isinstance(dev, KKLBLEMeterSocket) else None,
    ),
    KKLSensorEntityDescription(
        key="co2_emission",
        translation_key="co2_emission",
        device_class=SensorDeviceClass.WEIGHT,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfMass.KILOGRAMS,
        suggested_display_precision=3,
        value_fn=lambda dev: getattr(dev, "data", None).co2_emission if isinstance(dev, KKLBLEMeterSocket) else None,
    ),
    KKLSensorEntityDescription(
        key="rssi",
        translation_key="rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda dev: dev.rssi,
    ),
    KKLSensorEntityDescription(
        key="protocol_mode",
        translation_key="protocol_mode",
        icon="mdi:swap-horizontal-bold",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda dev: getattr(dev, "protocol_mode", None),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up KKL BLE sensors from a config entry."""
    coordinator: KKLDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities = [
        KKLSensorEntity(coordinator, description)
        for description in SOCKET_SENSOR_DESCRIPTIONS
    ]
    async_add_entities(entities)


class KKLSensorEntity(CoordinatorEntity[KKLDataUpdateCoordinator], SensorEntity):
    """Representation of a KKL BLE sensor entity."""

    entity_description: KKLSensorEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: KKLDataUpdateCoordinator,
        description: KKLSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.mac}_{description.key}"
        self._attr_device_info = coordinator.device.device_info

    @property
    def native_value(self) -> Any:
        """Return sensor value."""
        return self.entity_description.value_fn(self.coordinator.device)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra attributes for diagnostic sensors."""
        if self.entity_description.key == "protocol_mode":
            return getattr(self.coordinator.device, "protocol_attributes", None)
        return None

    @property
    def available(self) -> bool:
        """Return if entity is available."""
        # RSSI and protocol_mode remain available even during temporary poll misses
        if self.entity_description.key in ("rssi", "protocol_mode"):
            return True
        return self.coordinator.device.available
