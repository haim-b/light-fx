"""Home Assistant backend: drives any light HA knows through HA's own light services.

Design notes
- Lights, their names (the HA friendly name), areas and hidden flags come from
  HA's state machine and entity/device/area registries.
- Lights are split by integration into "slow" (Zigbee, Z-Wave, Hue, ... : shared
  radio, so a global rate limit and keyframes with transitions) and "fast" (Wi-Fi
  lights such as Yeelight in music mode, WLED, ESPHome: per-light frames).
- Every command goes into a "latest wins" mailbox keyed by target entity, and
  each entity has at most one call in flight. If HA or the radio is slow, old
  frames are merged away instead of piling up.
- Only fields that changed are sent, so color-only or brightness-only changes
  cost one radio command instead of two.
- Takeover detection: we listen to HA's call_service events. A light call that
  targets a light we drive and is not one of our own came from someone else
  (a dashboard, an automation, a voice assistant).
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..color import Px
from ..ratelimit import TokenBucket
from .base import Backend, LightInfo

log = logging.getLogger(__name__)

FULL_REFRESH_S = 10.0  # resend every field at least this often, in case a frame was lost
OWN_ECHO_S = 10.0
INFLIGHT_TIMEOUT_S = 5.0
REGISTRY_REFRESH_S = 600.0

COLOR_MODES = {"hs", "xy", "rgb", "rgbw", "rgbww"}
DEFAULT_FAST_PLATFORMS = ["yeelight", "wled", "esphome", "tasmota", "lifx", "govee_light_local", "nanoleaf", "magichome", "flux_led"]


class HAConnection(Protocol):
    connected: bool

    async def run(self, on_connect) -> None: ...

    async def command(self, payload: dict, timeout: float = 30) -> Any: ...

    def send(self, payload: dict, on_result=None) -> None: ...

    async def subscribe(self, payload: dict, cb) -> None: ...


@dataclass
class HaLight:
    entity_id: str
    name: str
    platform: str = ""
    area: str = ""
    model: str = ""
    online: bool = True
    color: bool = True
    ct: bool = True
    ct_min: int = 2000
    ct_max: int = 6500
    hidden: bool = False
    is_group: bool = False
    members: list[str] = field(default_factory=list)
    state: dict = field(default_factory=dict)


def parse_light(st: dict, ent: dict | None, dev: dict | None, areas: dict[str, str]) -> HaLight | None:
    """Build a light from an HA state plus its registry entries, or None if it can't show colors."""
    eid = st.get("entity_id", "")
    if not eid.startswith("light."):
        return None
    attrs = st.get("attributes") or {}
    modes = set(attrs.get("supported_color_modes") or [])
    color = bool(modes & COLOR_MODES)
    ct = "color_temp" in modes
    if not (color or ct):
        return None
    ent = ent or {}
    dev = dev or {}
    area_id = ent.get("area_id") or dev.get("area_id")
    model = " ".join(x for x in (dev.get("manufacturer") or "", dev.get("model") or "") if x).strip()
    members = attrs.get("entity_id")
    is_group = isinstance(members, list) or ent.get("platform") == "group" or (dev.get("model") or "").lower() == "group"
    return HaLight(
        entity_id=eid,
        name=attrs.get("friendly_name") or ent.get("name") or ent.get("original_name") or eid,
        platform=ent.get("platform", ""),
        area=areas.get(area_id, "") if area_id else "",
        model=model,
        online=st.get("state") not in ("unavailable", "unknown"),
        color=color,
        ct=ct,
        ct_min=int(attrs.get("min_color_temp_kelvin") or 2000),
        ct_max=int(attrs.get("max_color_temp_kelvin") or 6500),
        hidden=ent.get("hidden_by") is not None,
        is_group=is_group,
        members=[m for m in members if isinstance(m, str)] if isinstance(members, list) else [],
        state={"state": st.get("state"), "attributes": attrs},
    )


def target_fields(px: Px, light: HaLight | None) -> dict:
    """Canonical description of what a light should show."""
    if px.level < 2:
        return {"state": "off"}
    color = light.color if light else True
    ct = light.ct if light else True
    if px.is_white and ct:
        lo, hi = (light.ct_min, light.ct_max) if light else (2000, 6500)
        return {"state": "on", "mode": "ct", "brightness": px.w, "kelvin": max(lo, min(hi, px.ct))}
    if color:
        return {"state": "on", "mode": "rgb", "brightness": px.level, "rgb": list(px.full_rgb())}
    return {"state": "on", "mode": "dim", "brightness": px.level}


def diff_fields(fields: dict, lasts: list[dict], now: float) -> dict:
    """Fields that need sending, given what each target last received."""
    stale = any(not last or now - last.get("_full", 0) > FULL_REFRESH_S for last in lasts)
    if fields["state"] == "off":
        if not stale and all(last.get("state") == "off" for last in lasts):
            return {}
        return dict(fields)
    if stale or any(last.get("state") != "on" or last.get("mode") != fields.get("mode") for last in lasts):
        return dict(fields)
    return {k: v for k, v in fields.items() if any(last.get(k) != v for last in lasts)}


def to_call(diff: dict, transition: float) -> tuple[str, dict] | None:
    if not diff:
        return None
    t = round(max(0.0, transition), 2)
    if diff.get("state") == "off":
        return "turn_off", {"transition": t}
    data: dict = {}
    if "brightness" in diff:
        data["brightness"] = diff["brightness"]
    if "rgb" in diff:
        data["rgb_color"] = list(diff["rgb"])
    if "kelvin" in diff:
        data["color_temp_kelvin"] = diff["kelvin"]
    if not data:
        return None
    data["transition"] = t
    return "turn_on", data


def restore_call(snap: dict) -> tuple[str, dict] | None:
    state = snap.get("state")
    if state not in ("on", "off"):
        return None
    if state == "off":
        return "turn_off", {"transition": 1}
    a = snap.get("attributes") or {}
    data: dict = {"transition": 1}
    if a.get("brightness") is not None:
        data["brightness"] = a["brightness"]
    mode = a.get("color_mode")
    if mode == "color_temp" and a.get("color_temp_kelvin"):
        data["color_temp_kelvin"] = a["color_temp_kelvin"]
    elif a.get("hs_color"):
        data["hs_color"] = list(a["hs_color"])
    elif a.get("rgb_color"):
        data["rgb_color"] = list(a["rgb_color"])
    return "turn_on", data


def _canon(service: str, data: dict) -> str:
    return service + json.dumps(data, sort_keys=True, separators=(",", ":"))


@dataclass
class Pending:
    service: str
    data: dict
    slow: bool
    queued: float


class HABackend(Backend):
    kind = "ha"
    multicast = True

    def __init__(
        self,
        conn: HAConnection,
        slow_rate: float = 12.0,
        fast_interval: float = 0.15,
        fast_platforms: list[str] | None = None,
    ):
        super().__init__()
        self._conn = conn
        self.rate = slow_rate
        self.fast_interval = max(0.05, fast_interval)
        self.fast_platforms = set(fast_platforms if fast_platforms is not None else DEFAULT_FAST_PLATFORMS)
        self._bucket = TokenBucket(slow_rate, burst=max(2.0, slow_rate / 3))
        self._lights: dict[str, HaLight] = {}
        self._ents: dict[str, dict] = {}
        self._devs: dict[str, dict] = {}
        self._areas: dict[str, str] = {}
        self._states: dict[str, dict] = {}
        self._mailbox: OrderedDict[str, Pending] = OrderedDict()
        self._inflight: dict[str, float] = {}
        self._last: dict[str, dict] = {}
        self._own: deque = deque()
        self._driven: set[str] = set()
        self._wake = asyncio.Event()
        self._tasks: list[asyncio.Task] = []
        self._sent: deque = deque()
        self._lat: deque = deque(maxlen=50)
        self._errors = 0
        self._merged = 0
        #: Lights covered by each call target (a group light covers its members).
        self._covers: dict[str, list[str]] = {}
        self._refresh_task: asyncio.Task | None = None
        self.ready = asyncio.Event()

    # ------------------------------------------------------------ lifecycle

    async def start(self) -> None:
        self._tasks = [
            asyncio.create_task(self._conn.run(self._on_connect), name="ha-ws"),
            asyncio.create_task(self._pump(), name="ha-pump"),
            asyncio.create_task(self._periodic(), name="ha-refresh"),
        ]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        for t in self._tasks:
            try:
                await t
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass

    async def _on_connect(self) -> None:
        self._inflight.clear()
        await self._conn.subscribe({"type": "subscribe_events", "event_type": "state_changed"}, self._on_state_event)
        await self._conn.subscribe({"type": "subscribe_events", "event_type": "call_service"}, self._on_call_event)
        for ev in ("entity_registry_updated", "device_registry_updated", "area_registry_updated"):
            await self._conn.subscribe({"type": "subscribe_events", "event_type": ev}, lambda _e: self._schedule_refresh())
        await self.refresh()
        log.info("Connected to Home Assistant: %d color lights", len(self._lights))
        self.ready.set()
        self._wake.set()

    async def _periodic(self) -> None:
        while True:
            await asyncio.sleep(REGISTRY_REFRESH_S)
            if self._conn.connected:
                try:
                    await self.refresh()
                except Exception as exc:  # noqa: BLE001
                    log.warning("Registry refresh failed: %s", exc)

    def _schedule_refresh(self) -> None:
        if self._refresh_task and not self._refresh_task.done():
            return

        async def later() -> None:
            await asyncio.sleep(2)
            try:
                await self.refresh()
            except Exception as exc:  # noqa: BLE001
                log.warning("Registry refresh failed: %s", exc)

        self._refresh_task = asyncio.ensure_future(later())

    async def refresh(self) -> None:
        ents, devs, areas, states = await asyncio.gather(
            self._conn.command({"type": "config/entity_registry/list"}),
            self._conn.command({"type": "config/device_registry/list"}),
            self._conn.command({"type": "config/area_registry/list"}),
            self._conn.command({"type": "get_states"}),
        )
        self._ents = {e["entity_id"]: e for e in ents or [] if e.get("entity_id", "").startswith("light.")}
        self._devs = {d["id"]: d for d in devs or []}
        self._areas = {a["area_id"]: a.get("name", "") for a in areas or []}
        self._states = {s["entity_id"]: s for s in states or [] if s.get("entity_id", "").startswith("light.")}
        self._rebuild()

    def _rebuild(self) -> None:
        lights: dict[str, HaLight] = {}
        for eid, st in self._states.items():
            ent = self._ents.get(eid)
            if ent and ent.get("disabled_by"):
                continue
            dev = self._devs.get(ent.get("device_id")) if ent and ent.get("device_id") else None
            li = parse_light(st, ent, dev, self._areas)
            if li:
                lights[eid] = li
        self._lights = lights
        self._changed()

    def _changed(self) -> None:
        if self.on_lights_changed:
            self.on_lights_changed()

    # ------------------------------------------------------------ incoming

    def _on_state_event(self, event: dict) -> None:
        data = event.get("data") or {}
        eid = data.get("entity_id", "")
        if not eid.startswith("light."):
            return
        new = data.get("new_state")
        if new is None:
            self._states.pop(eid, None)
            if self._lights.pop(eid, None):
                self._changed()
            return
        self._states[eid] = new
        li = self._lights.get(eid)
        if li is None:
            if eid not in self._ents or not self._ents[eid].get("disabled_by"):
                self._schedule_refresh()  # a light we have not seen yet
            return
        li.state = {"state": new.get("state"), "attributes": new.get("attributes") or {}}
        online = new.get("state") not in ("unavailable", "unknown")
        name = (new.get("attributes") or {}).get("friendly_name") or li.name
        if online != li.online or name != li.name:
            li.online, li.name = online, name
            self._changed()

    def _is_own(self, service: str, data: dict) -> bool:
        key = _canon(service, data)
        now = time.monotonic()
        while self._own and now - self._own[0][0] > OWN_ECHO_S:
            self._own.popleft()
        for i, (_t, k) in enumerate(self._own):
            if k == key:
                del self._own[i]
                return True
        return False

    def _on_call_event(self, event: dict) -> None:
        d = event.get("data") or {}
        if d.get("domain") not in ("light", "homeassistant"):
            return
        sd = d.get("service_data") or {}
        if d.get("domain") == "light" and self._is_own(d.get("service", ""), sd):
            return
        if self.on_external_change is None or not self._driven:
            return
        eids = sd.get("entity_id")
        if isinstance(eids, str):
            eids = [e.strip() for e in eids.split(",")]
        if not isinstance(eids, list):
            return
        affected: set[str] = set()
        for e in eids:
            if e in self._driven:
                affected.add(e)
            li = self._lights.get(e)
            if li and li.members:
                affected |= set(li.members) & self._driven
        for e in sorted(affected):
            log.info("External change on %s (%s.%s)", e, d.get("domain"), d.get("service"))
            self._last.pop(e, None)
            self.on_external_change(f"ha:{e}")

    # ------------------------------------------------------------ outgoing

    def _queue(self, eid: str, service: str, data: dict, slow: bool) -> None:
        old = self._mailbox.get(eid)
        if old is not None and old.service == service == "turn_on":
            old.data.update(data)
            old.slow = old.slow or slow
            self._merged += 1
        elif old is not None:
            self._mailbox[eid] = Pending(service, data, slow, old.queued)  # keeps its place in line
            self._merged += 1
        else:
            self._mailbox[eid] = Pending(service, data, slow, time.monotonic())
        self._wake.set()

    async def _pump(self) -> None:
        while True:
            now = time.monotonic()
            for eid, t0 in list(self._inflight.items()):
                if now - t0 > INFLIGHT_TIMEOUT_S:
                    del self._inflight[eid]
            if self._conn.connected:
                for eid in list(self._mailbox):
                    if eid in self._inflight:
                        continue
                    p = self._mailbox[eid]
                    if p.slow and not self._bucket.try_take():
                        continue
                    del self._mailbox[eid]
                    self._call(eid, p)
            self._wake.clear()
            if self._mailbox:
                try:
                    await asyncio.wait_for(self._wake.wait(), 0.02)
                except asyncio.TimeoutError:
                    pass
            else:
                await self._wake.wait()

    def _call(self, eid: str, p: Pending) -> None:
        data = {"entity_id": eid, **p.data}
        now = time.monotonic()
        self._own.append((now, _canon(p.service, data)))
        self._inflight[eid] = now
        self._sent.append(now)

        def done(result: Any, eid: str = eid, t0: float = now) -> None:
            self._inflight.pop(eid, None)
            self._lat.append(time.monotonic() - t0)
            if isinstance(result, Exception):
                # The light may not have changed: forget what we think it shows,
                # so the next frame sends every field again instead of a diff.
                for m in self._covers.get(eid, [eid]):
                    self._last.pop(m, None)
                self._errors += 1
                if self._errors <= 5 or self._errors % 100 == 0:
                    log.warning("light.%s on %s failed: %s", p.service, eid, result)
            self._wake.set()

        self._conn.send(
            {"type": "call_service", "domain": "light", "service": p.service, "service_data": data},
            done,
        )

    def _send_fields(self, target: str, members: list[str], fields: dict, transition: float, slow: bool) -> None:
        now = time.monotonic()
        lasts = [self._last.get(m, {}) for m in members]
        diff = diff_fields(fields, lasts, now)
        call = to_call(diff, transition)
        if call is None:
            return
        full = len(diff) == len(fields)
        for m in members:
            last = self._last.setdefault(m, {})
            last.update(fields)
            if fields["state"] == "off":
                last.pop("mode", None)
            if full:
                last["_full"] = now
        self._covers[target] = members
        self._queue(target, call[0], call[1], slow)

    def send(self, light_id: str, px: Px, transition: float) -> None:
        eid = light_id.split(":", 1)[1]
        li = self._lights.get(eid)
        self._send_fields(eid, [eid], target_fields(px, li), transition, self.is_slow(light_id))

    def auto_group(self, light_ids: list[str]) -> str | None:
        """A group light in HA whose members are exactly these lights."""
        wanted = {lid.split(":", 1)[1] for lid in light_ids}
        for li in self._lights.values():
            if li.members and set(li.members) == wanted:
                return li.entity_id
        return None

    def send_group(self, group_key: str, light_ids: list[str], px: Px, transition: float) -> bool:
        members = [lid.split(":", 1)[1] for lid in light_ids]
        lights = [self._lights[m] for m in members if m in self._lights]
        if not lights:
            return False
        ref = HaLight(
            entity_id=group_key,
            name=group_key,
            color=all(li.color for li in lights),
            ct=all(li.ct for li in lights),
            ct_min=max(li.ct_min for li in lights),
            ct_max=min(li.ct_max for li in lights),
        )
        self._send_fields(group_key, members, target_fields(px, ref), transition, True)
        return True

    # ------------------------------------------------------------ queries

    def is_slow(self, light_id: str) -> bool:
        li = self._lights.get(light_id.split(":", 1)[1])
        if li is None:
            return True
        if li.members:
            return any(self.is_slow(f"ha:{m}") for m in li.members)
        return li.platform not in self.fast_platforms

    def frame_interval(self, light_id: str) -> float:
        return 1.0 / self.rate if self.is_slow(light_id) else self.fast_interval

    def lights(self) -> list[LightInfo]:
        out = []
        for li in self._lights.values():
            lid = f"ha:{li.entity_id}"
            out.append(
                LightInfo(
                    id=lid,
                    name=li.name,
                    backend=self.kind,
                    model=li.model,
                    address=li.entity_id,
                    online=li.online,
                    supports_ct=li.ct,
                    ct_min=li.ct_min,
                    ct_max=li.ct_max,
                    extra={
                        "platform": li.platform,
                        "area": li.area,
                        "hidden": li.hidden,
                        "group": li.is_group,
                        "members": [f"ha:{m}" for m in li.members],
                        "speed": "slow" if self.is_slow(lid) else "fast",
                    },
                )
            )
        return out

    def group_entities(self) -> list[dict]:
        return [
            {"entity_id": li.entity_id, "name": li.name, "members": [f"ha:{m}" for m in li.members]}
            for li in sorted(self._lights.values(), key=lambda x: x.name.lower())
            if li.is_group
        ]

    def external_groups(self) -> list[dict]:
        out = []
        for li in sorted(self._lights.values(), key=lambda x: x.name.lower()):
            members = [m for m in li.members if m in self._lights]
            if members:
                out.append({"id": f"ha-group:{li.entity_id}", "name": f"Group: {li.name}", "lights": [f"ha:{m}" for m in members]})
        areas: dict[str, list[str]] = {}
        for li in self._lights.values():
            if li.area and not li.is_group and not li.hidden:
                areas.setdefault(li.area, []).append(f"ha:{li.entity_id}")
        for area, ids in sorted(areas.items()):
            out.append({"id": f"ha-area:{area}", "name": f"Area: {area}", "lights": sorted(ids)})
        return out

    # ------------------------------------------------------------ effect lifecycle

    async def prepare(self, light_ids: list[str]) -> None:
        if not self.ready.is_set():
            try:
                await asyncio.wait_for(self.ready.wait(), 5)
            except asyncio.TimeoutError:
                pass
        for lid in light_ids:
            eid = lid.split(":", 1)[1]
            self._driven.add(eid)
            self._last.pop(eid, None)

    async def release(self, light_ids: list[str]) -> None:
        for lid in light_ids:
            eid = lid.split(":", 1)[1]
            self._driven.discard(eid)
            self._mailbox.pop(eid, None)  # drop frames not sent yet

    def snapshot(self, light_id: str) -> dict | None:
        li = self._lights.get(light_id.split(":", 1)[1])
        if li is None or li.state.get("state") not in ("on", "off"):
            return None
        return {"state": li.state["state"], "attributes": dict(li.state.get("attributes") or {})}

    async def restore(self, light_id: str, snap: dict) -> None:
        eid = light_id.split(":", 1)[1]
        call = restore_call(snap)
        if call is None:
            return
        self._last.pop(eid, None)
        self._mailbox.pop(eid, None)
        self._queue(eid, call[0], call[1], self.is_slow(light_id))

    def stats(self) -> dict:
        now = time.monotonic()
        while self._sent and now - self._sent[0] > 5:
            self._sent.popleft()
        lat = sorted(self._lat)
        return {
            "connected": bool(self._conn.connected),
            "lights": len(self._lights),
            "calls_per_s": round(len(self._sent) / 5, 1),
            "limit": self.rate,
            "queued": len(self._mailbox),
            "in_flight": len(self._inflight),
            "merged": self._merged,
            "errors": self._errors,
            "latency_ms": round(lat[len(lat) // 2] * 1000) if lat else 0,
        }
