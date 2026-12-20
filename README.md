# Light FX for Home Assistant

A Home Assistant add-on that runs WLED-style synced effects on any color light
Home Assistant controls (Zigbee, Yeelight, Hue, WLED, ...), through HA's own light
services. Add-on docs are in [light_fx/DOCS.md](light_fx/DOCS.md).

## Install on Home Assistant (local add-on)

1. Copy the `light_fx` folder to `/addons/light_fx` on the HA host (for example
   with the Samba share add-on: `\\homeassistant\addons\light_fx`).
2. **Settings → Add-ons → Add-on store → ⋮ → Check for updates**. "Light FX"
   appears under *Local add-ons*.
3. Install it, start it, and turn on **Show in sidebar**.

## Run locally with simulated lights

From the `light_fx` folder:

```powershell
python -m pip install -r requirements.txt pytest
python -m pytest -q tests
python -m app.main --dry-run --data .\data
```

Then open http://localhost:8742. Dry-run mode simulates Home Assistant with 4
Zigbee floods, their group light and 5 Yeelight bulbs. Nothing is sent to real
lights. To run against a real HA, set `HA_URL` (for example
`ws://homeassistant.local:8123/api/websocket`) and `HA_TOKEN` (a long-lived token)
and leave out `--dry-run`.

## Layout

- `app/effects/`: the effect library (pure functions of time)
- `app/palettes.py`: the palette library
- `app/backends/hass.py`: Home Assistant driver (rate limiter, diffs, group lights, takeover detection)
- `app/backends/haclient.py`: Home Assistant websocket client
- `app/backends/fakeha.py`: simulated Home Assistant for the dry run and tests
- `app/scheduler.py`: the engine that turns frames into light commands
- `app/api.py` + `app/web/`: REST/WebSocket API and the ingress UI
