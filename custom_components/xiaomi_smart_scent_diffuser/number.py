"""Spray time and interval."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DiffuserConfigEntry
from .const import CONF_ADDRESS, PROP_SPRAY_INTERVAL, PROP_SPRAY_TIME
from .coordinator import DiffuserCoordinator
from .entity import DiffuserEntity
from .miot_ble import TYPELEN_UINT8


async def async_setup_entry(
    hass: HomeAssistant, entry: DiffuserConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the numbers."""
    coordinator, address = entry.runtime_data, entry.data[CONF_ADDRESS]
    async_add_entities(
        [
            DiffuserNumber(
                coordinator, address, "spray_time", PROP_SPRAY_TIME, 2, 6, 1, UnitOfTime.SECONDS
            ),
            DiffuserNumber(
                coordinator, address, "spray_interval", PROP_SPRAY_INTERVAL, 10, 20, 5, UnitOfTime.MINUTES
            ),
        ]
    )


class DiffuserNumber(DiffuserEntity, NumberEntity):
    """A uint8 setting with a fixed range."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        coordinator: DiffuserCoordinator,
        address: str,
        key: str,
        prop: tuple[int, int],
        minimum: int,
        maximum: int,
        step: int,
        unit: UnitOfTime,
    ) -> None:
        super().__init__(coordinator, address, key)
        self._attr_translation_key = key
        self._prop = prop
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self) -> float | None:
        """Return the last known value."""
        value = (self.coordinator.data or {}).get(self._prop)
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write the value."""
        await self._write([(*self._prop, TYPELEN_UINT8, bytes([int(value)]))])
