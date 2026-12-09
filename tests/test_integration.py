"""Config flow and entity tests (device access is faked)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.xiaomi_smart_scent_diffuser.const import (
    CONF_ADDRESS,
    CONF_LTMK,
    DOMAIN,
)
from custom_components.xiaomi_smart_scent_diffuser.miot_ble import (
    DiffuserAuthError,
    DiffuserConnectionError,
)

ADDRESS = "AA:BB:CC:DD:EE:FF"
KEY = "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff"
STATE = {(2, 1): 0, (2, 3): 3, (2, 4): 15, (5, 2): 2, (4, 1): 1, (4, 2): 0, (4, 3): 1, (2, 2): 0, (3, 1): 1, (3, 2): 50, (3, 3): 0xFF8000, (5, 1): 90}

READ = "custom_components.xiaomi_smart_scent_diffuser.device.XiaomiDiffuser.async_read_state"
WRITE = "custom_components.xiaomi_smart_scent_diffuser.device.XiaomiDiffuser.async_write"


async def _start_flow(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ADDRESS: ADDRESS.lower()}
    )
    assert result["step_id"] == "key"
    return result


async def test_flow_creates_entry(hass: HomeAssistant) -> None:
    result = await _start_flow(hass)
    with patch(READ, AsyncMock(return_value=STATE)), patch(
        "custom_components.xiaomi_smart_scent_diffuser.async_setup_entry", return_value=True
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_LTMK: KEY.upper()}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_ADDRESS: ADDRESS, CONF_LTMK: KEY}


async def test_flow_rejects_bad_key_format(hass: HomeAssistant) -> None:
    result = await _start_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_LTMK: "abc"})
    assert result["errors"] == {CONF_LTMK: "invalid_key_format"}


async def test_flow_error_mapping(hass: HomeAssistant) -> None:
    result = await _start_flow(hass)
    for exc, error in (
        (DiffuserAuthError("x"), "invalid_auth"),
        (DiffuserConnectionError("x"), "cannot_connect"),
        (RuntimeError("x"), "unknown"),
    ):
        with patch(READ, AsyncMock(side_effect=exc)):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], {CONF_LTMK: KEY}
            )
        assert result["errors"] == {"base": error}


async def test_flow_rejects_bad_address_and_duplicates(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_ADDRESS: "nope"})
    assert result["errors"] == {CONF_ADDRESS: "invalid_address"}

    MockConfigEntry(
        domain=DOMAIN, unique_id=ADDRESS, data={CONF_ADDRESS: ADDRESS, CONF_LTMK: KEY}
    ).add_to_hass(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_ADDRESS: ADDRESS})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=ADDRESS, data={CONF_ADDRESS: ADDRESS, CONF_LTMK: KEY}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_entities_show_state(hass: HomeAssistant) -> None:
    with patch(READ, AsyncMock(return_value=STATE)):
        await _setup(hass)
    assert hass.states.get("switch.xiaomi_smart_scent_diffuser_diffuser").state == "off"
    light = hass.states.get("light.xiaomi_smart_scent_diffuser_ambient_light")
    assert light.state == "on"
    assert light.attributes["brightness"] == 128  # 50 / 100 * 255
    assert light.attributes["rgb_color"] == (255, 128, 0)
    assert hass.states.get("sensor.xiaomi_smart_scent_diffuser_battery").state == "90"


async def test_setting_switches(hass: HomeAssistant) -> None:
    write = AsyncMock(return_value={**STATE, (4, 1): 0})
    with patch(READ, AsyncMock(return_value=STATE)), patch(WRITE, write):
        await _setup(hass)
        eid = "switch.xiaomi_smart_scent_diffuser_spray_when_someone_is_detected"
        assert hass.states.get(eid).state == "on"
        assert hass.states.get("switch.xiaomi_smart_scent_diffuser_motion_night_light").state == "off"
        assert hass.states.get("switch.xiaomi_smart_scent_diffuser_light_auto_off").state == "on"
        await hass.services.async_call("switch", "turn_off", {"entity_id": eid}, blocking=True)
        assert write.call_args.args[0] == [(4, 1, 0x0001, b"\x00")]
        assert hass.states.get(eid).state == "off"


async def test_numbers_sensors_and_button(hass: HomeAssistant) -> None:
    write = AsyncMock(return_value=STATE)
    action = AsyncMock(return_value=STATE)
    with patch(READ, AsyncMock(return_value=STATE)), patch(WRITE, write), patch(
        "custom_components.xiaomi_smart_scent_diffuser.device.XiaomiDiffuser.async_action", action
    ):
        await _setup(hass)
        assert hass.states.get("number.xiaomi_smart_scent_diffuser_spray_time").state == "3.0"
        assert hass.states.get("number.xiaomi_smart_scent_diffuser_spray_interval").state == "15.0"
        assert hass.states.get("binary_sensor.xiaomi_smart_scent_diffuser_fault").state == "off"
        assert hass.states.get("binary_sensor.xiaomi_smart_scent_diffuser_charging").state == "off"
        await hass.services.async_call(
            "number", "set_value",
            {"entity_id": "number.xiaomi_smart_scent_diffuser_spray_time", "value": 5}, blocking=True,
        )
        assert write.call_args.args[0] == [(2, 3, 0x1001, b"\x05")]
        await hass.services.async_call(
            "button", "press", {"entity_id": "button.xiaomi_smart_scent_diffuser_quick_diffusion"}, blocking=True
        )
        assert action.call_args.args == (4, 1)


async def test_commands_write_expected_properties(hass: HomeAssistant) -> None:
    write = AsyncMock(return_value={**STATE, (2, 2): 1})
    with patch(READ, AsyncMock(return_value=STATE)), patch(WRITE, write):
        await _setup(hass)
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": "switch.xiaomi_smart_scent_diffuser_diffuser"}, blocking=True
        )
        assert write.call_args.args[0] == [(2, 2, 0x0001, b"\x01")]
        assert hass.states.get("switch.xiaomi_smart_scent_diffuser_diffuser").state == "on"

        await hass.services.async_call(
            "light",
            "turn_on",
            {
                "entity_id": "light.xiaomi_smart_scent_diffuser_ambient_light",
                "brightness": 255,
                "rgb_color": [1, 2, 3],
            },
            blocking=True,
        )
        assert write.call_args.args[0] == [
            (3, 3, 0x5004, (0x010203).to_bytes(4, "little")),
            (3, 2, 0x1001, bytes([100])),
            (3, 1, 0x0001, b"\x01"),
        ]


async def test_failed_command_raises_and_setup_survives_out_of_range(hass: HomeAssistant) -> None:
    import pytest
    from homeassistant.exceptions import HomeAssistantError

    with patch(READ, AsyncMock(side_effect=DiffuserConnectionError("out of range"))), patch(
        WRITE, AsyncMock(side_effect=DiffuserConnectionError("out of range"))
    ):
        await _setup(hass)  # must not fail
        # still controllable, state unknown
        assert hass.states.get("switch.xiaomi_smart_scent_diffuser_diffuser").state == "unknown"
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                "switch", "turn_off", {"entity_id": "switch.xiaomi_smart_scent_diffuser_diffuser"}, blocking=True
            )
