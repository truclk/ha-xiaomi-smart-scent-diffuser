"""Xiaomi Smart Scent Diffuser over Bluetooth, no add-on or bridge needed."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_ADDRESS, CONF_LTMK, CONF_POLL_MINUTES, DEFAULT_POLL_MINUTES
from .coordinator import DiffuserCoordinator
from .device import XiaomiDiffuser

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
]

type DiffuserConfigEntry = ConfigEntry[DiffuserCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: DiffuserConfigEntry) -> bool:
    """Set up one diffuser."""
    device = XiaomiDiffuser(
        hass, entry.data[CONF_ADDRESS], bytes.fromhex(entry.data[CONF_LTMK])
    )
    coordinator = DiffuserCoordinator(
        hass,
        device,
        entry.title,
        entry.options.get(CONF_POLL_MINUTES, DEFAULT_POLL_MINUTES),
    )
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Best effort: do not make setup fail (and retry forever) if the diffuser is
    # out of range right now; entities simply stay without a state until the
    # next command or refresh.
    await coordinator.async_refresh()

    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: DiffuserConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: DiffuserConfigEntry) -> bool:
    """Unload."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
