"""Diffuser on/off switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DiffuserConfigEntry
from .const import (
    CONF_ADDRESS,
    PROP_AUTO_FRAGRANCE,
    PROP_AUTO_LIGHT,
    PROP_LIGHT_AUTO_OFF,
    PROP_POWER,
)
from .coordinator import DiffuserCoordinator
from .entity import DiffuserEntity
from .miot_ble import TYPELEN_BOOL


async def async_setup_entry(
    hass: HomeAssistant, entry: DiffuserConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the switch."""
    coordinator, address = entry.runtime_data, entry.data[CONF_ADDRESS]
    async_add_entities(
        [
            DiffuserSwitch(coordinator, address),
            DiffuserSettingSwitch(coordinator, address, "auto_fragrance", PROP_AUTO_FRAGRANCE),
            DiffuserSettingSwitch(coordinator, address, "auto_light", PROP_AUTO_LIGHT),
            # Only exists on spec v2 units; state stays unknown on v1.
            DiffuserSettingSwitch(coordinator, address, "light_auto_off", PROP_LIGHT_AUTO_OFF),
        ]
    )


class DiffuserSwitch(DiffuserEntity, SwitchEntity):
    """Turns the diffuser (scent spraying) on or off."""

    _attr_translation_key = "diffuser"

    def __init__(self, coordinator: DiffuserCoordinator, address: str) -> None:
        super().__init__(coordinator, address, "diffuser")

    @property
    def is_on(self) -> bool | None:
        """Return the last known state."""
        value = (self.coordinator.data or {}).get(PROP_POWER)
        return None if value is None else bool(value)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        await self._write([(*PROP_POWER, TYPELEN_BOOL, b"\x01")])

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        await self._write([(*PROP_POWER, TYPELEN_BOOL, b"\x00")])


class DiffuserSettingSwitch(DiffuserEntity, SwitchEntity):
    """A boolean setting of the diffuser (siid 4)."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: DiffuserCoordinator,
        address: str,
        key: str,
        prop: tuple[int, int],
    ) -> None:
        super().__init__(coordinator, address, key)
        self._attr_translation_key = key
        self._prop = prop

    @property
    def is_on(self) -> bool | None:
        """Return the last known state."""
        value = (self.coordinator.data or {}).get(self._prop)
        return None if value is None else bool(value)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        await self._write([(*self._prop, TYPELEN_BOOL, b"\x01")])

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        await self._write([(*self._prop, TYPELEN_BOOL, b"\x00")])
