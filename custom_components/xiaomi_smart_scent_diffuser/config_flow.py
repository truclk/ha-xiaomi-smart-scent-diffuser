"""Config flow: pick the diffuser, paste the gatt_ltmk key, verify by logging in."""

from __future__ import annotations

import logging
import re
from typing import Any

import voluptuous as vol

from homeassistant.components.bluetooth import async_discovered_service_info
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_ADDRESS,
    CONF_LTMK,
    CONF_POLL_MINUTES,
    DEFAULT_POLL_MINUTES,
    DOMAIN,
    XIAOMI_SERVICE_UUID,
)
from .device import XiaomiDiffuser
from .miot_ble import DiffuserAuthError, DiffuserConnectionError

_LOGGER = logging.getLogger(__name__)

_MAC = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")
_KEY = re.compile(r"^[0-9a-fA-F]{64}$")


class XiaomiDiffuserConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1

    def __init__(self) -> None:
        self._address: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Options flow."""
        return DiffuserOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the Bluetooth address."""
        errors: dict[str, str] = {}
        if user_input is not None:
            address = user_input[CONF_ADDRESS].strip().upper()
            if not _MAC.match(address):
                errors[CONF_ADDRESS] = "invalid_address"
            else:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                self._address = address
                return await self.async_step_key()

        options = [
            SelectOptionDict(value=info.address, label=f"{info.name} ({info.address})")
            for info in async_discovered_service_info(self.hass, connectable=True)
            if XIAOMI_SERVICE_UUID in info.service_data
            or XIAOMI_SERVICE_UUID in info.service_uuids
        ]
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): SelectSelector(
                        SelectSelectorConfig(
                            options=options,
                            custom_value=True,
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_key(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Enter the 32-byte gatt_ltmk key and verify it by logging in."""
        errors: dict[str, str] = {}
        assert self._address is not None
        if user_input is not None:
            ltmk = user_input[CONF_LTMK].strip()
            if not _KEY.match(ltmk):
                errors[CONF_LTMK] = "invalid_key_format"
            else:
                device = XiaomiDiffuser(self.hass, self._address, bytes.fromhex(ltmk))
                try:
                    await device.async_read_state()
                except DiffuserAuthError:
                    errors["base"] = "invalid_auth"
                except DiffuserConnectionError as exc:
                    _LOGGER.debug("Connection check failed: %s", exc)
                    errors["base"] = "cannot_connect"
                except Exception:  # noqa: BLE001
                    _LOGGER.exception("Unexpected error")
                    errors["base"] = "unknown"
                else:
                    return self.async_create_entry(
                        title="Xiaomi Smart Scent Diffuser",
                        data={CONF_ADDRESS: self._address, CONF_LTMK: ltmk.lower()},
                    )
        return self.async_show_form(
            step_id="key",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LTMK): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            description_placeholders={"address": self._address},
            errors=errors,
        )


class DiffuserOptionsFlow(OptionsFlow):
    """Optional slow polling."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage options."""
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_POLL_MINUTES: int(user_input[CONF_POLL_MINUTES])}
            )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_POLL_MINUTES,
                        default=self.config_entry.options.get(
                            CONF_POLL_MINUTES, DEFAULT_POLL_MINUTES
                        ),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=0, max=1440, step=1, mode=NumberSelectorMode.BOX
                        )
                    )
                }
            ),
        )
