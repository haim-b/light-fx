# Light FX for Home Assistant

A Home Assistant add-on that runs WLED-style synced effects on any color light
Home Assistant controls (Zigbee, Yeelight, Hue, WLED, ...), through HA's own light
services. Add-on docs are in [light_fx/DOCS.md](light_fx/DOCS.md).

## Install on Home Assistant

From GitHub:

1. **Settings → Add-ons → Add-on store → ⋮ → Repositories**, add
   `https://github.com/haim-b/light-fx`.
2. Find "Light FX" in the store, install it, start it, and turn on **Show in sidebar**.

As a local add-on (for development):

1. Copy the `light_fx` folder to `/addons/light_fx` on the HA host (for example
   with the Samba share add-on: `\\homeassistant\addons\light_fx`).
2. **Settings → Add-ons → Add-on store → ⋮ → Check for updates**. "Light FX"
   appears under *Local add-ons*.
3. Install it, start it, and turn on **Show in sidebar**. After copying a new
   version, Check for updates again and press Update.

## Run locally with simulated lights

Both scripts run the add-on in a `python:3.12-slim` Docker container, so only
Docker is needed (from WSL, Docker Desktop works with or without its WSL
integration):

```bash
scripts/test.sh       # run the tests
scripts/dry-run.sh    # serve the panel on http://localhost:8097 (PORT=... to change)
```

Dry-run mode simulates Home Assistant with 4 Zigbee floods, their group light and
5 Yeelight bulbs. Nothing is sent to real lights. To run against a real HA, set
`HA_URL` (for example `ws://homeassistant.local:8123/api/websocket`) and `HA_TOKEN`
(a long-lived token) and run `python -m app.main` from `light_fx/` without
`--dry-run`.

## Layout

- `app/effects/`: the effect library (pure functions of time)
- `app/palettes.py`: the palette library
- `app/backends/hass.py`: Home Assistant driver (rate limiter, diffs, group lights, takeover detection)
- `app/backends/haclient.py`: Home Assistant websocket client
- `app/backends/fakeha.py`: simulated Home Assistant for the dry run and tests
- `app/scheduler.py`: the engine that turns frames into light commands
- `app/api.py` + `app/web/`: REST/WebSocket API and the ingress UI
