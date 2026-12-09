"""Fault and charging binary sensors."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DiffuserConfigEntry
from .const import CONF_ADDRESS, PROP_CHARGING, PROP_FAULT
from .coordinator import DiffuserCoordinator
from .entity import DiffuserEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: DiffuserConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the binary sensors."""
    coordinator, address = entry.runtime_data, entry.data[CONF_ADDRESS]
    async_add_entities(
        [
            DiffuserBinarySensor(
                coordinator, address, "fault", PROP_FAULT, BinarySensorDeviceClass.PROBLEM, lambda v: v != 0
            ),
            # charging-state: 1 charging, 2 not charging, 3 not chargeable
            DiffuserBinarySensor(
                coordinator, address, "charging", PROP_CHARGING, BinarySensorDeviceClass.BATTERY_CHARGING, lambda v: v == 1
            ),
        ]
    )


class DiffuserBinarySensor(DiffuserEntity, BinarySensorEntity):
    """A diagnostic flag read from the diffuser."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, address, key, prop, device_class, is_on_fn) -> None:
        super().__init__(coordinator, address, key)
        self._attr_translation_key = key
        self._attr_device_class = device_class
        self._prop = prop
        self._is_on_fn = is_on_fn

    @property
    def is_on(self) -> bool | None:
        """Return the last known state."""
        value = (self.coordinator.data or {}).get(self._prop)
        return None if value is None else bool(self._is_on_fn(value))
