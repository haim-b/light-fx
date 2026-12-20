"""The engine: owns running groups and turns effect frames into light commands.

Every tick, each running group is rendered and sent:
- Fast lights (Wi-Fi: Yeelight, WLED, ESPHome, ...) get a frame every
  `frame_interval`, with a matching smooth transition.
- Slow lights (Zigbee and other shared radios) get keyframes. The interval comes
  from the group's share of the slow-light rate limit, and the transition is set
  to the same length, so lights glide from one keyframe to the next. When every
  slow light in the group shows the same color and the group has a matching HA
  group light (for example a Zigbee2MQTT group), the frame goes to that group
  light: one multicast, and every member changes at the same moment.
- Frames are rendered slightly ahead (transition + latency), so the light
  arrives at a color at the moment the effect timeline says it should. This is
  what keeps Zigbee and Wi-Fi lights in step in mixed groups.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Callable

from .backends.base import Backend
from .color import Px
from .config import Settings
from .effects import Effect, Params, get_effect, render
from .groups import FxGroup, GroupStore
from .lights import LightRegistry
from .palettes import PaletteLibrary

log = logging.getLogger(__name__)

TICK = 0.03
PREVIEW_INTERVAL = 0.1
MIN_ZIGBEE_INTERVAL = 0.1


@dataclass
class Running:
    group: FxGroup
    params: Params
    effect: Effect
    start: float
    preview_only: bool = False
    paused: set[str] = field(default_factory=set)
    next_zig: float = 0.0
    zig_interval: float = 0.0
    next_light: dict[str, float] = field(default_factory=dict)
    next_preview: float = 0.0
    dirty: bool = True


class Engine:
    def __init__(
        self,
        settings: Settings,
        registry: LightRegistry,
        groups: GroupStore,
        palettes: PaletteLibrary,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.settings = settings
        self.registry = registry
        self.groups = groups
        self.palettes = palettes
        self.clock = clock
        self.running: dict[str, Running] = {}
        self.owner: dict[str, str] = {}
        self.snapshots: dict[str, dict] = {}
        self.master = 1.0
        self.preview: dict[str, list[str]] = {}
        self.listeners: list[Callable[[], None]] = []
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        for be in registry.backends.values():
            be.on_external_change = self._on_external_change

    # ------------------------------------------------------------ helpers

    def _slow(self, light_id: str) -> bool:
        be = self.registry.backend_for(light_id)
        return bool(be and be.is_slow(light_id))

    def sync_target(self, g: FxGroup) -> str | None:
        """The group light used for uniform frames, if any."""
        slow = [l for l in g.lights if self._slow(l)]
        if len(slow) < 2:
            return None
        if g.sync_entity:
            return None if g.sync_entity == "none" else g.sync_entity
        be = self.registry.backend_for(slow[0])
        return be.auto_group(slow) if be else None

    def _notify(self) -> None:
        for cb in list(self.listeners):
            try:
                cb()
            except Exception:  # noqa: BLE001
                log.exception("Listener failed")

    def _by_backend(self, light_ids: list[str]) -> dict[Backend, list[str]]:
        out: dict[Backend, list[str]] = {}
        for lid in light_ids:
            be = self.registry.backend_for(lid)
            if be is not None:
                out.setdefault(be, []).append(lid)
        return out

    # ------------------------------------------------------------ control

    async def play(self, gid: str, params: dict | None = None, preview_only: bool = False, force: bool = False) -> dict:
        async with self._lock:
            g = self.groups.get(gid)
            if g is None:
                return {"ok": False, "error": "unknown group"}
            g.params = Params.from_dict(params, g.params)
            self.groups.save()
            r = self.running.get(gid)
            if r is not None and r.preview_only == preview_only:
                self._apply_params(r, g.params)
                self._notify()
                return {"ok": True}
            if r is not None:
                await self._stop(gid, restore=True)
            if not preview_only:
                conflicts = sorted({self.owner[l] for l in g.lights if l in self.owner and self.owner[l] != gid})
                if conflicts and not (force or self.settings.auto_stop_overlapping):
                    names = [self.groups.get(c).name if self.groups.get(c) else c for c in conflicts]
                    return {"ok": False, "conflicts": conflicts, "conflict_names": names}
                for c in conflicts:
                    await self._stop(c, restore=True, keep=set(g.lights))
                await self._acquire(g)
            self.running[gid] = Running(g, g.params, get_effect(g.params.effect), self.clock(), preview_only)
            log.info("Playing %s on %s%s", g.params.effect, g.name, " (preview)" if preview_only else "")
        self._notify()
        return {"ok": True}

    async def _acquire(self, g: FxGroup) -> None:
        for be, ids in self._by_backend(g.lights).items():
            try:
                await be.prepare(ids)
            except Exception:  # noqa: BLE001
                log.exception("prepare failed on %s", be.kind)
            for lid in ids:
                if lid not in self.snapshots:
                    snap = be.snapshot(lid)
                    if snap:
                        self.snapshots[lid] = snap
                self.owner[lid] = g.id

    def _apply_params(self, r: Running, params: Params) -> None:
        if params.effect != r.params.effect:
            r.start = self.clock()  # effects like Sunrise count from their start
        r.params = params
        r.effect = get_effect(params.effect)
        r.dirty = True

    async def update_params(self, gid: str, params: dict) -> dict:
        g = self.groups.get(gid)
        if g is None:
            return {"ok": False, "error": "unknown group"}
        g.params = Params.from_dict(params, g.params)
        self.groups.save()
        r = self.running.get(gid)
        if r is not None:
            self._apply_params(r, g.params)
        self._notify()
        return {"ok": True}

    async def stop(self, gid: str, restore: bool = True) -> dict:
        async with self._lock:
            ok = await self._stop(gid, restore=restore)
        self._notify()
        return {"ok": ok}

    async def stop_all(self, restore: bool = True) -> None:
        async with self._lock:
            for gid in list(self.running):
                await self._stop(gid, restore=restore)
        self._notify()

    async def _stop(self, gid: str, restore: bool = True, keep: set[str] | None = None) -> bool:
        r = self.running.pop(gid, None)
        self.preview.pop(gid, None)
        if r is None:
            return False
        if r.preview_only:
            return True
        keep = keep or set()
        owned = [l for l in r.group.lights if self.owner.get(l) == gid]
        for be, ids in self._by_backend(owned).items():
            try:
                await be.release(ids)
            except Exception:  # noqa: BLE001
                log.exception("release failed on %s", be.kind)
            for lid in ids:
                self.owner.pop(lid, None)
                if lid in keep:
                    continue  # the next group inherits the original snapshot
                snap = self.snapshots.pop(lid, None)
                if restore and snap and lid not in r.paused:
                    try:
                        await be.restore(lid, snap)
                    except Exception:  # noqa: BLE001
                        log.exception("restore failed for %s", lid)
        log.info("Stopped %s", r.group.name)
        return True

    def _on_external_change(self, light_id: str) -> None:
        mode = self.settings.takeover_mode
        gid = self.owner.get(light_id)
        if mode == "ignore" or gid is None or gid not in self.running:
            return
        if mode == "stop_group":
            asyncio.get_running_loop().create_task(self.stop(gid, restore=False))
            return
        r = self.running[gid]
        r.paused.add(light_id)
        self.snapshots.pop(light_id, None)  # keep what the person just chose
        be = self.registry.backend_for(light_id)
        if be is not None:
            asyncio.get_running_loop().create_task(be.release([light_id]))
        self.owner.pop(light_id, None)
        self._notify()

    async def resume_light(self, gid: str, light_id: str) -> None:
        r = self.running.get(gid)
        if r is None or light_id not in r.paused:
            return
        r.paused.discard(light_id)
        be = self.registry.backend_for(light_id)
        if be is not None:
            await be.prepare([light_id])
            snap = be.snapshot(light_id)
            if snap:
                self.snapshots[light_id] = snap
        self.owner[light_id] = gid
        r.dirty = True
        self._notify()

    def set_master(self, value: float) -> None:
        self.master = max(0.0, min(1.0, value))
        for r in self.running.values():
            r.dirty = True
        self._notify()

    # ------------------------------------------------------------ frame loop

    async def run(self) -> None:
        while True:
            try:
                self.tick(self.clock())
            except Exception:  # noqa: BLE001
                log.exception("Tick failed")
            await asyncio.sleep(TICK)

    def start(self) -> None:
        self._task = asyncio.get_running_loop().create_task(self.run(), name="engine")

    def tick(self, now: float) -> None:
        if not self.running:
            return
        online = self.registry.online_ids()
        slow_groups = [
            r for r in self.running.values()
            if not r.preview_only and any(self._slow(l) and self.owner.get(l) == r.group.id for l in r.group.lights)
        ]
        share = self.settings.zigbee_rate_limit / max(1, len(slow_groups))
        zl = self.settings.zigbee_latency_ms / 1000
        yl = self.settings.wifi_latency_ms / 1000

        for gid, r in self.running.items():
            g = r.group
            n = len(g.lights)
            if n == 0:
                continue
            t = now - r.start
            cache: dict[float, list[Px]] = {}

            def frame_at(ts: float) -> list[Px]:
                key = round(ts, 3)
                if key not in cache:
                    cache[key] = render(r.effect, ts, n, r.params, self.palettes, self.master)
                return cache[key]

            if now >= r.next_preview or r.dirty:
                self.preview[gid] = [p.css() for p in frame_at(t)]
                r.next_preview = now + PREVIEW_INTERVAL
            if r.preview_only:
                r.dirty = False
                continue

            active = [
                (i, l) for i, l in enumerate(g.lights)
                if l not in r.paused and self.owner.get(l) == gid and l in online
            ]
            zig = [(i, l) for i, l in active if self._slow(l)]
            for i, l in active:
                if self._slow(l):
                    continue
                be = self.registry.backend_for(l)
                if be is None or not (r.dirty or now >= r.next_light.get(l, 0.0)):
                    continue
                iv = be.frame_interval(l)
                trans = 0.03 if r.effect.sharp else iv
                be.send(l, frame_at(t + trans + yl)[i], trans)
                r.next_light[l] = now + iv

            sbe = self.registry.backend_for(zig[0][1]) if zig else None
            if sbe is not None and (r.dirty or now >= r.next_zig):
                ids = [l for _, l in zig]
                all_slow = [l for l in g.lights if self._slow(l)]
                target = self.sync_target(g) if len(ids) > 1 and len(ids) == len(all_slow) else None
                cost = 1 if (r.effect.uniform and target) else len(ids)
                iv = max(MIN_ZIGBEE_INTERVAL, r.effect.min_interval, cost / share)
                trans = 0.0 if r.effect.sharp else iv
                frame = frame_at(t + trans + zl)
                pixels = [frame[i] for i, _ in zig]
                if not (target and all(p == pixels[0] for p in pixels) and sbe.send_group(target, ids, pixels[0], trans)):
                    for (_, l), px in zip(zig, pixels):
                        sbe.send(l, px, trans)
                r.next_zig = now + iv
                r.zig_interval = iv
            r.dirty = False

    # ------------------------------------------------------------ status

    def status(self) -> dict:
        running = {}
        for gid, r in self.running.items():
            running[gid] = {
                "effect": r.params.effect,
                "preview_only": r.preview_only,
                "paused": sorted(r.paused),
                "zigbee_interval_ms": round(r.zig_interval * 1000),
                "since": round(self.clock() - r.start, 1),
            }
        return {
            "running": running,
            "owner": dict(self.owner),
            "master": self.master,
            "backends": {kind: be.stats() for kind, be in self.registry.backends.items()},
        }
