"""Constants for the Xiaomi Smart Scent Diffuser integration."""

from __future__ import annotations

DOMAIN = "xiaomi_smart_scent_diffuser"

CONF_ADDRESS = "address"
CONF_LTMK = "ltmk"
CONF_POLL_MINUTES = "poll_minutes"

DEFAULT_POLL_MINUTES = 0  # 0 = never poll; state is refreshed after each command

# MIoT BLE service advertised by Xiaomi devices
XIAOMI_SERVICE_UUID = "0000fe95-0000-1000-8000-00805f9b34fb"

# MIoT spec properties (siid, piid)
PROP_POWER = (2, 2)  # diffuser on/off
PROP_LIGHT_ON = (3, 1)
PROP_LIGHT_BRIGHTNESS = (3, 2)  # 1..100
PROP_LIGHT_COLOR = (3, 3)  # uint32 0xRRGGBB
PROP_BATTERY = (5, 1)  # percent

READ_PROPS = [PROP_POWER, PROP_LIGHT_ON, PROP_LIGHT_BRIGHTNESS, PROP_LIGHT_COLOR, PROP_BATTERY]
