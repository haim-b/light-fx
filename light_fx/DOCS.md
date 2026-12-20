# Light FX

WLED-style effects, palettes and presets for any color light in Home Assistant:
Zigbee (Zigbee2MQTT, ZHA), Yeelight, Hue, WLED, ESPHome and more. Effects run in
sync across **FX groups** that you define, and a group can mix kinds of light.

Open it from the **Light FX** entry in the sidebar.

Light FX drives lights through Home Assistant's own `light.turn_on` and
`light.turn_off` services, so it needs no MQTT login and no network access to
the lights. Light names and areas are the ones you set in Home Assistant.

## Effects and palettes

Effects are grouped into Basic, Motion, Nature, Party, Holiday and White. Effects
tagged **synced** show one color on every light, so a Zigbee group gets a single
group command and all lights change together. White effects use the lights'
white (CCT) channels. Palettes are grouped into Your colors (built from the
group's three colors), Classic, Nature, Mood, Holiday and Two-tone. Both tabs
have a search box.

## FX groups

An FX group is an ordered list of lights. The order is the "pixel" order used
by moving effects such as Chase or Rainbow spread. Each group runs its own
effect, so several groups can play at the same time. A light can be in several
groups, but only one *running* group drives it. Starting an overlapping group
asks before it stops the other one.

**Synced Zigbee frames:** when every Zigbee light in a group shows the same
color, the frame can go to one HA group light instead (for example the light
Zigbee2MQTT makes for a Z2M group). Zigbee then sends one multicast command, and
every light changes in the same radio frame. Pick that group light in the
**Group** tab. HA light groups whose members match exactly are found
automatically.

## How the timing works

Lights are split by integration:

- **Slow** (Zigbee and other shared radios): Zigbee carries only around 10-20
  commands per second for the whole network, so these lights get keyframes with a
  `transition` of the same length and glide between them. All slow lights share
  `zigbee_rate_limit`.
- **Fast** (the integrations in `fast_platforms`, such as Yeelight, WLED and
  ESPHome): a frame every `fast_interval_ms`.

For Yeelight bulbs, turn on **music mode** in the Yeelight integration's options
for each bulb. Without it a bulb accepts only about one command per second.

Frames are rendered slightly ahead of time to make up for transitions and
latency, which keeps Zigbee and Wi-Fi lights in step.

When an effect stops, every light goes back to the state it had before. If
someone changes a light while an effect drives it (a dashboard, an automation,
a voice assistant), that light is paused (see `takeover_mode`).

## History database

Effects change lights several times a second, and Home Assistant records every
change. Exclude the lights you use with effects from the recorder in
`configuration.yaml`:

```yaml
recorder:
  exclude:
    entities:
      - light.garden_flood_light_east_1
```

## Options

| Option | Meaning |
| --- | --- |
| `zigbee_rate_limit` | Max light calls per second for slow (Zigbee) lights, across all groups. Lower it if Zigbee logs timeouts. |
| `zigbee_latency_ms` | How far ahead slow-light frames are rendered, to line up with Wi-Fi lights. |
| `fast_platforms` | Integrations whose lights get frequent frames. |
| `fast_interval_ms` | Time between frames for fast lights. |
| `wifi_latency_ms` | How far ahead fast-light frames are rendered. |
| `takeover_mode` | What happens when someone changes a light that an effect is driving: `pause_light` (that light stops following the effect), `stop_group`, or `ignore`. |
| `auto_stop_overlapping` | Stop an overlapping group without asking. |
| `api_allowed_networks` | Who may call the HTTP API. The defaults allow ingress and Home Assistant itself. |

## Automations (REST API)

Home Assistant can call the API on `http://local-light-fx:8742`:

```yaml
rest_command:
  light_fx_preset:
    url: "http://local-light-fx:8742/api/presets/{{ name }}/play"
    method: post
  light_fx_play:
    url: "http://local-light-fx:8742/api/groups/{{ group }}/play"
    method: post
    content_type: application/json
    payload: '{"params": {"effect": "{{ effect }}"}, "force": true}'
  light_fx_stop:
    url: "http://local-light-fx:8742/api/stop"
    method: post
```

Endpoints: `GET /api/state`, `/api/effects`, `/api/palettes`, `/api/lights`,
`/api/groups`; `POST /api/groups` (create), `PUT|DELETE /api/groups/<id>`;
`POST /api/groups/<id>/play` with `{params, preview, force}`;
`POST /api/groups/<id>/stop`; `PATCH /api/groups/<id>/params`;
`POST /api/presets/<name>/play`; `POST /api/stop`; `POST /api/master` with `{value: 0-255}`.
