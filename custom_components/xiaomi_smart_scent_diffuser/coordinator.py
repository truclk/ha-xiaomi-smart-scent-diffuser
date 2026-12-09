"""Coordinator holding the last known diffuser state."""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .device import State, XiaomiDiffuser
from .miot_ble import DiffuserError

_LOGGER = logging.getLogger(__name__)


class DiffuserCoordinator(DataUpdateCoordinator[State]):
    """Refreshes only on demand, or on a slow optional interval."""

    def __init__(
        self,
        hass: HomeAssistant,
        device: XiaomiDiffuser,
        name: str,
        poll_minutes: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=name,
            update_interval=timedelta(minutes=poll_minutes) if poll_minutes else None,
        )
        self.device = device

    async def _async_update_data(self) -> State:
        try:
            return await self.device.async_read_state()
        except DiffuserError as exc:
            raise UpdateFailed(str(exc)) from exc

    async def async_write(self, items) -> None:
        """Write properties, then publish the state read back from the device."""
        state = await self.device.async_write(items)
        self.async_set_updated_data(state)

    async def async_action(self, siid: int, aiid: int) -> None:
        """Run an action, then publish the state read back from the device."""
        state = await self.device.async_action(siid, aiid)
        self.async_set_updated_data(state)
