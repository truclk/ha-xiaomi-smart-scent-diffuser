"""Diffuser on/off switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DiffuserConfigEntry
from .const import CONF_ADDRESS, PROP_POWER
from .coordinator import DiffuserCoordinator
from .entity import DiffuserEntity
from .miot_ble import TYPELEN_BOOL


async def async_setup_entry(
    hass: HomeAssistant, entry: DiffuserConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the switch."""
    async_add_entities([DiffuserSwitch(entry.runtime_data, entry.data[CONF_ADDRESS])])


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
