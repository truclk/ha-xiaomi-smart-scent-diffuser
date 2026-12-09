"""Connects to the diffuser on demand through Home Assistant's Bluetooth stack."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging

from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from .const import READ_PROPS
from .miot_ble import Client, DiffuserConnectionError

_LOGGER = logging.getLogger(__name__)

SESSION_TIMEOUT = 60  # whole connect + login + command, seconds

State = dict[tuple[int, int], int | str]


class XiaomiDiffuser:
    """One diffuser. Connects only when needed, so Mi Home can still reach it."""

    def __init__(self, hass: HomeAssistant, address: str, ltmk: bytes) -> None:
        self.hass = hass
        self.address = address
        self._ltmk = ltmk
        self._lock = asyncio.Lock()

    async def _connect(self) -> object:
        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if ble_device is None:
            raise DiffuserConnectionError(
                f"{self.address} is not in range of any Bluetooth adapter or proxy"
            )
        return await establish_connection(
            BleakClientWithServiceCache, ble_device, self.address, max_attempts=3
        )

    async def _run(self, action: Callable[[Client], object]):
        async with self._lock:
            client = Client(self._connect, self._ltmk)
            try:
                async with asyncio.timeout(SESSION_TIMEOUT):
                    await client.connect()
                    return await action(client)
            except TimeoutError as exc:
                raise DiffuserConnectionError("timed out talking to the diffuser") from exc
            finally:
                await client.close()

    async def async_read_state(self) -> State:
        """Connect, read the main properties, disconnect."""

        async def action(client: Client) -> State:
            return await client.get_props(READ_PROPS)

        return await self._run(action)

    async def async_write(self, items) -> State:
        """Connect, write (siid, piid, typelen, value) items, read back, disconnect."""

        async def action(client: Client) -> State:
            await client.set_props(items)
            return await client.get_props(READ_PROPS)

        return await self._run(action)

    async def async_action(self, siid: int, aiid: int) -> State:
        """Connect, run an action, read back the state, disconnect."""

        async def action(client: Client) -> State:
            await client.do_action(siid, aiid)
            return await client.get_props(READ_PROPS)

        return await self._run(action)
