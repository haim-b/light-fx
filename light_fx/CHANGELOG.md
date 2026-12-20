# Changelog

## 0.4.1
- The effect and palette lists scroll inside their own box, with the category name
  pinned at the top, instead of scrolling the whole page. Switching groups scrolls
  the list to the selected entry.

## 0.4.0
- 24 new effects (92 in all): Palette drift, Faulty bulb, Color steps, Bouncing
  balls, Ping-pong, Fill & drain, Two-color wave, Wanderer, Strobe chase, Breathing
  wave, Sun through leaves, Waterfall, Frost, Jellyfish, Tide, Color bomb,
  Equalizer, Kaleidoscope, Flag wave, Hearts, Christmas chase, White chase, Old bulb
  and White breathing wave.
- 40 new palettes (121 in all), including VU meter, Pastel rainbow, Rainforest,
  Northern sky, Fire & ice, Jewels, Diwali, Mardi Gras, Pride, Independence Day,
  Black & white and Warm & cool white.

## 0.3.1
- When a light rejects a command (for example a Yeelight that fails to enter music
  mode), the next frame now resends its full state. Before, it could keep the wrong
  color for up to 10 seconds.

## 0.3.0
- 40 new effects (68 in all), in new Party and Holiday categories as well as
  Basic, Motion, Nature and White: Palette breathe, Random fade, Palette jump, Blink,
  Three-color pulse, Glow, Running lights, Dual scanner, Juggle, Sinelon,
  Three-color chase, Color waves, Pride, Lighthouse, Plasma, Ripple, Palette rotate,
  Alternate, Fireflies, Lava lamp, Pacifica, Rain, Breeze, Thunderstorm,
  Starry night, Embers, Disco, Beat pulse, Fireworks, Confetti, Rave, Color wheel,
  Candy cane, Holiday lights, Hanukkah candles, Spooky, Warm ↔ cool drift,
  White wave, White twinkle, Fireplace glow.
- 47 new palettes (81 in all), grouped into Your colors, Classic, Nature, Mood,
  Holiday and Two-tone, with a search box on the Palettes tab.

## 0.2.1
- Fix "Invalid access" / "Not authorized": the app now receives the Supervisor token
  (it was dropped by the base image's s6 init).

## 0.2.0
- Lights are driven through Home Assistant's light services instead of MQTT and the
  Yeelight LAN protocol, so any color light in HA works. Fixes the MQTT "Not authorized" error.
- Light names and areas are the ones set in Home Assistant.
- Synced Zigbee frames go to an HA group light (for example a Zigbee2MQTT group) chosen in the
  Group tab. Import lights from an HA area or light group.
- Groups from 0.1 are migrated by light name.
- No host networking or MQTT service needed any more.

## 0.1.1
- Light names, areas and disabled flags come from Home Assistant's device registry.

## 0.1.0
- First version: effect engine, palette library, FX groups, presets.
- Zigbee2MQTT backend with group multicast and a rate limiter.
- Yeelight LAN backend with music mode.
- Ingress web UI with live preview.
