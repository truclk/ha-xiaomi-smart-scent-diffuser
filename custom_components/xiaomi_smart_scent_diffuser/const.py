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
PROP_FAULT = (2, 1)
PROP_POWER = (2, 2)  # diffuser on/off
PROP_SPRAY_TIME = (2, 3)  # seconds, 2..6
PROP_SPRAY_INTERVAL = (2, 4)  # minutes, 10..20 step 5
PROP_LIGHT_ON = (3, 1)
PROP_LIGHT_BRIGHTNESS = (3, 2)  # 1..100
PROP_LIGHT_COLOR = (3, 3)  # uint32 0xRRGGBB
PROP_BATTERY = (5, 1)  # percent
PROP_CHARGING = (5, 2)  # 1 charging, 2 not charging, 3 not chargeable
PROP_AUTO_FRAGRANCE = (4, 1)  # spray when the motion sensor sees someone
PROP_AUTO_LIGHT = (4, 2)  # motion night light
PROP_LIGHT_AUTO_OFF = (4, 3)  # spec v2 only

READ_PROPS = [
    PROP_POWER,
    PROP_LIGHT_ON,
    PROP_LIGHT_BRIGHTNESS,
    PROP_LIGHT_COLOR,
    PROP_BATTERY,
    PROP_FAULT,
    PROP_SPRAY_TIME,
    PROP_SPRAY_INTERVAL,
    PROP_CHARGING,
    PROP_AUTO_FRAGRANCE,
    PROP_AUTO_LIGHT,
    PROP_LIGHT_AUTO_OFF,
]

# MIoT action: Quick diffusion (siid, aiid)
ACTION_QUICK_DIFFUSION = (4, 1)
