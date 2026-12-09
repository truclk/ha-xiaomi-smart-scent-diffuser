"""Base entity."""

from __future__ import annotations

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DiffuserCoordinator
from .miot_ble import DiffuserError


class DiffuserEntity(CoordinatorEntity[DiffuserCoordinator]):
    """Shared device info and error handling."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DiffuserCoordinator, address: str, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{address}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, address)},
            connections={(CONNECTION_BLUETOOTH, address)},
            manufacturer="Xiaomi",
            model="Xiaomi Smart Scent Diffuser",
            name="Xiaomi Smart Scent Diffuser",
        )

    @property
    def available(self) -> bool:
        """Stay controllable even if the last refresh failed (device out of range)."""
        return True

    async def _write(self, items) -> None:
        try:
            await self.coordinator.async_write(items)
        except DiffuserError as exc:
            raise HomeAssistantError(f"Xiaomi Smart Scent Diffuser: {exc}") from exc

    async def _action(self, siid: int, aiid: int) -> None:
        try:
            await self.coordinator.async_action(siid, aiid)
        except DiffuserError as exc:
            raise HomeAssistantError(f"Xiaomi Smart Scent Diffuser: {exc}") from exc
