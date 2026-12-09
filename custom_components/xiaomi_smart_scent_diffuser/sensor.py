"""Battery sensor."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DiffuserConfigEntry
from .const import CONF_ADDRESS, PROP_BATTERY
from .coordinator import DiffuserCoordinator
from .entity import DiffuserEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: DiffuserConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the sensor."""
    async_add_entities([DiffuserBattery(entry.runtime_data, entry.data[CONF_ADDRESS])])


class DiffuserBattery(DiffuserEntity, SensorEntity):
    """Battery level, as of the last connection."""

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: DiffuserCoordinator, address: str) -> None:
        super().__init__(coordinator, address, "battery")

    @property
    def native_value(self) -> int | None:
        """Return the battery percentage."""
        value = (self.coordinator.data or {}).get(PROP_BATTERY)
        return None if value is None else int(value)
