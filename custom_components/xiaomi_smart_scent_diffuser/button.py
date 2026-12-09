"""Quick diffusion button."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DiffuserConfigEntry
from .const import ACTION_QUICK_DIFFUSION, CONF_ADDRESS
from .coordinator import DiffuserCoordinator
from .entity import DiffuserEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: DiffuserConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the button."""
    async_add_entities([QuickDiffusionButton(entry.runtime_data, entry.data[CONF_ADDRESS])])


class QuickDiffusionButton(DiffuserEntity, ButtonEntity):
    """Sprays once (uses scent)."""

    _attr_translation_key = "quick_diffusion"

    def __init__(self, coordinator: DiffuserCoordinator, address: str) -> None:
        super().__init__(coordinator, address, "quick_diffusion")

    async def async_press(self) -> None:
        """Trigger one spray."""
        await self._action(*ACTION_QUICK_DIFFUSION)
