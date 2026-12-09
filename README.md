# Xiaomi Smart Scent Diffuser for Home Assistant

Custom integration that controls the **Xiaomi Smart Scent Diffuser** (Mi Home, BLE) directly over
Bluetooth through Home Assistant's own Bluetooth stack. No add-on, no bridge service, no MQTT, no
cloud at runtime. Works on Home Assistant Container (Docker), Core, and OS.

Mi Home model id: `xiaomi.diffuser.xw002` (confirmed on a real unit; the retail model number was not
confirmed from the device itself).

> **Experimental.** Tested on one real unit (on/off and light). It is an independent community
> project, not affiliated with Xiaomi. "Xiaomi" and "Mi Home" are trademarks of their owners.

## What you get

| Entity | Notes |
|---|---|
| Switch: Diffuser | Starts/stops spraying |
| Light: Ambient light | On/off, RGB colour, brightness |
| Sensor: Battery | Diagnostic |
| Switches (config): Spray when someone is detected, Motion night light, Light auto off | The diffuser's own motion-sensor settings. *Light auto off* exists on MIoT spec v2 units only. |

If your leave-home automation must keep the diffuser off, also turn off *Spray when someone is detected*, since the diffuser can otherwise start itself when its sensor sees someone.

Spray time/interval and the scent-cartridge consumption are not exposed.

## Install

1. Home Assistant: **Marketplace (HACS)** → ⋮ → **Custom repositories** → add
   `https://github.com/truclk/ha-xiaomi-smart-scent-diffuser`, category **Integration**.
2. Download it, restart Home Assistant.
3. **Settings → Devices & services → Add integration → Xiaomi Smart Scent Diffuser**.
4. Pick the diffuser (or type its Bluetooth MAC) and paste your 64-character login key.

### Getting the login key
The diffuser only accepts a BLE login derived from a per-device secret (`gatt_ltmk`) that lives in
your Xiaomi cloud account. Fetch it once with `tools/get_ltmk.py` (see `tools/README.md`).
Never share or commit the key.

### Bluetooth requirements
* Home Assistant needs a working Bluetooth adapter, or an ESPHome Bluetooth proxy within range.
* In Docker the host needs BlueZ, and the container needs `-v /run/dbus:/run/dbus:ro` plus
  `NET_ADMIN`/`NET_RAW` (see the Home Assistant Bluetooth docs).
* The diffuser accepts **one** BLE connection at a time. Close Mi Home on your phone, or it will
  block Home Assistant. The integration connects on demand and disconnects afterwards, and a
  login takes a few seconds, so commands are not instant.

## Example: stop when everyone leaves

```yaml
automation:
  - alias: Diffuser off when I leave
    triggers:
      - trigger: zone
        entity_id: person.me
        zone: zone.home
        event: leave
    actions:
      - action: switch.turn_off
        target:
          entity_id: switch.xiaomi_smart_scent_diffuser_diffuser
```

Options: an optional polling interval (default off, state is refreshed after each command).

## Credits
Protocol work builds on
[clairefiorettiythzr6802-eng/xiaomi-diffuser-ble](https://github.com/clairefiorettiythzr6802-eng/xiaomi-diffuser-ble)
(MIT) and the
[Xiaomi Cloud Tokens Extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor)
by Piotr Machowski. MIT licensed.
