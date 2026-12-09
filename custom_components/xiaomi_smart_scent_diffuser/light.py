"""Ambient light."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DiffuserConfigEntry
from .const import CONF_ADDRESS, PROP_LIGHT_BRIGHTNESS, PROP_LIGHT_COLOR, PROP_LIGHT_ON
from .coordinator import DiffuserCoordinator
from .entity import DiffuserEntity
from .miot_ble import TYPELEN_BOOL, TYPELEN_UINT8, TYPELEN_UINT32


async def async_setup_entry(
    hass: HomeAssistant, entry: DiffuserConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the light."""
    async_add_entities([DiffuserLight(entry.runtime_data, entry.data[CONF_ADDRESS])])


class DiffuserLight(DiffuserEntity, LightEntity):
    """The diffuser's ambient light (brightness 1..100, RGB colour)."""

    _attr_translation_key = "ambient_light"
    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}

    def __init__(self, coordinator: DiffuserCoordinator, address: str) -> None:
        super().__init__(coordinator, address, "ambient_light")

    @property
    def is_on(self) -> bool | None:
        """Return the last known state."""
        value = (self.coordinator.data or {}).get(PROP_LIGHT_ON)
        return None if value is None else bool(value)

    @property
    def brightness(self) -> int | None:
        """Device 1..100 to Home Assistant 0..255."""
        value = (self.coordinator.data or {}).get(PROP_LIGHT_BRIGHTNESS)
        return None if value is None else max(1, round(int(value) * 255 / 100))

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """Device uint32 0xRRGGBB."""
        value = (self.coordinator.data or {}).get(PROP_LIGHT_COLOR)
        if value is None:
            return None
        value = int(value)
        return (value >> 16) & 255, (value >> 8) & 255, value & 255

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on, optionally setting colour and brightness first."""
        items = []
        if (rgb := kwargs.get(ATTR_RGB_COLOR)) is not None:
            r, g, b = (max(0, min(255, int(x))) for x in rgb)
            items.append(
                (*PROP_LIGHT_COLOR, TYPELEN_UINT32, ((r << 16) | (g << 8) | b).to_bytes(4, "little"))
            )
        if (brightness := kwargs.get(ATTR_BRIGHTNESS)) is not None:
            pct = max(1, min(100, round(int(brightness) * 100 / 255)))
            items.append((*PROP_LIGHT_BRIGHTNESS, TYPELEN_UINT8, bytes([pct])))
        items.append((*PROP_LIGHT_ON, TYPELEN_BOOL, b"\x01"))
        await self._write(items)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        await self._write([(*PROP_LIGHT_ON, TYPELEN_BOOL, b"\x00")])
