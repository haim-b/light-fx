"""REST + WebSocket API and static web UI."""
from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
from pathlib import Path

from aiohttp import WSMsgType, web

from .effects import Params, list_effects
from .groups import GroupStore
from .lights import LightRegistry
from .palettes import PaletteLibrary
from .presets import PresetStore
from .scheduler import Engine

log = logging.getLogger(__name__)
WEB_DIR = Path(__file__).parent / "web"


class Api:
    def __init__(self, engine: Engine, registry: LightRegistry, groups: GroupStore, presets: PresetStore, palettes: PaletteLibrary, allowed: list[str]):
        self.engine = engine
        self.registry = registry
        self.groups = groups
        self.presets = presets
        self.palettes = palettes
        self.networks = [ipaddress.ip_network(n, strict=False) for n in allowed if n.strip()]
        self.sockets: set[web.WebSocketResponse] = set()
        self._state_pending = False
        engine.listeners.append(self._schedule_state)
        for be in registry.backends.values():
            prev = be.on_lights_changed

            def changed(prev=prev) -> None:
                if prev:
                    prev()
                self._schedule_state()

            be.on_lights_changed = changed

    # ------------------------------------------------------------ app

    def app(self) -> web.Application:
        app = web.Application(middlewares=[self._guard])
        r = app.router
        r.add_get("/", self.index)
        r.add_get("/app.js", self.static)
        r.add_get("/style.css", self.static)
        r.add_get("/ws", self.ws)
        r.add_get("/api/state", self.get_state)
        r.add_get("/api/effects", self._json(list_effects))
        r.add_get("/api/palettes", self._json(self.palettes.list))
        r.add_post("/api/palettes", self.save_palette)
        r.add_delete("/api/palettes/{pid}", self.delete_palette)
        r.add_get("/api/lights", self._json(self.registry.all))
        r.add_post("/api/lights/rename", self.rename_light)
        r.add_get("/api/external_groups", self._json(self.registry.external_groups))
        r.add_get("/api/groups", self._json(self._groups_json))
        r.add_post("/api/groups", self.create_group)
        r.add_put("/api/groups/{gid}", self.update_group)
        r.add_delete("/api/groups/{gid}", self.delete_group)
        r.add_post("/api/groups/{gid}/play", self.play_group)
        r.add_post("/api/groups/{gid}/stop", self.stop_group)
        r.add_patch("/api/groups/{gid}/params", self.patch_params)
        r.add_post("/api/groups/{gid}/resume", self.resume_light)
        r.add_post("/api/stop", self.stop_all)
        r.add_post("/api/master", self.set_master)
        r.add_get("/api/presets", self._json(self.presets.all))
        r.add_post("/api/presets", self.save_preset)
        r.add_post("/api/presets/{name}/play", self.play_preset)
        r.add_delete("/api/presets/{name}", self.delete_preset)
        app.on_startup.append(self._start_preview)
        return app

    def lights_changed(self) -> None:
        self._schedule_state()

    @staticmethod
    def _json(getter):
        async def handler(_request: web.Request) -> web.Response:
            return web.json_response(getter())

        return handler

    @web.middleware
    async def _guard(self, request: web.Request, handler):
        if self.networks:
            try:
                ip = ipaddress.ip_address(request.remote or "")
            except ValueError:
                raise web.HTTPForbidden()
            if not any(ip in n for n in self.networks):
                raise web.HTTPForbidden()
        return await handler(request)

    async def index(self, _request: web.Request) -> web.StreamResponse:
        return web.FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    async def static(self, request: web.Request) -> web.StreamResponse:
        return web.FileResponse(WEB_DIR / request.path.lstrip("/"), headers={"Cache-Control": "no-cache"})

    # ------------------------------------------------------------ state

    def _groups_json(self) -> list[dict]:
        out = []
        for g in self.groups.all():
            d = g.to_dict()
            d["running"] = g.id in self.engine.running
            d["sync_target"] = self.engine.sync_target(g) or ""
            out.append(d)
        return out

    def state(self) -> dict:
        return {
            "groups": self._groups_json(),
            "lights": self.registry.all(),
            "group_entities": self.registry.group_entities(),
            "engine": self.engine.status(),
            "presets": self.presets.all(),
        }

    async def get_state(self, _request: web.Request) -> web.Response:
        return web.json_response(self.state())

    def _schedule_state(self) -> None:
        if self._state_pending or not self.sockets:
            return
        self._state_pending = True
        try:
            asyncio.get_running_loop().call_later(0.15, self._push_state)
        except RuntimeError:
            self._state_pending = False

    def _push_state(self) -> None:
        self._state_pending = False
        msg = json.dumps({"type": "state", "data": self.state()})
        for ws in list(self.sockets):
            asyncio.ensure_future(self._send(ws, msg))

    async def _send(self, ws: web.WebSocketResponse, msg: str) -> None:
        try:
            await ws.send_str(msg)
        except Exception:  # noqa: BLE001
            self.sockets.discard(ws)

    async def _start_preview(self, app: web.Application) -> None:
        app["preview_task"] = asyncio.ensure_future(self._preview_loop())

    async def _preview_loop(self) -> None:
        last = ""
        tick = 0
        while True:
            await asyncio.sleep(0.1)
            tick += 1
            if not self.sockets:
                continue
            msg = json.dumps({"type": "preview", "data": self.engine.preview})
            if msg != last:
                last = msg
                for ws in list(self.sockets):
                    await self._send(ws, msg)
            if tick % 20 == 0:  # refresh counters every 2 s
                stats = json.dumps({"type": "stats", "data": self.engine.status()})
                for ws in list(self.sockets):
                    await self._send(ws, stats)

    async def ws(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=30)
        await ws.prepare(request)
        self.sockets.add(ws)
        await self._send(ws, json.dumps({"type": "state", "data": self.state()}))
        try:
            async for msg in ws:
                if msg.type == WSMsgType.ERROR:
                    break
        finally:
            self.sockets.discard(ws)
        return ws

    # ------------------------------------------------------------ handlers

    @staticmethod
    async def _body(request: web.Request) -> dict:
        if not request.can_read_body:
            return {}
        try:
            data = await request.json()
        except (ValueError, json.JSONDecodeError):
            raise web.HTTPBadRequest(text="Invalid JSON")
        return data if isinstance(data, dict) else {}

    def _group_or_404(self, request: web.Request):
        g = self.groups.get(request.match_info["gid"])
        if g is None:
            raise web.HTTPNotFound(text="Unknown group")
        return g

    async def rename_light(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        self.registry.rename(str(body.get("id", "")), str(body.get("name", "")))
        self._schedule_state()
        return web.json_response({"ok": True})

    async def create_group(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        g = self.groups.create(str(body.get("name", "")), list(body.get("lights", [])), body.get("params"))
        self._schedule_state()
        return web.json_response(g.to_dict())

    async def update_group(self, request: web.Request) -> web.Response:
        g = self._group_or_404(request)
        body = await self._body(request)
        old_lights = list(g.lights)
        self.groups.update(g.id, body.get("name"), body.get("lights"), body.get("sync_entity"))
        r = self.engine.running.get(g.id)
        if r is not None and g.lights != old_lights:
            preview = r.preview_only
            await self.engine.stop(g.id)
            await self.engine.play(g.id, preview_only=preview, force=True)
        self._schedule_state()
        return web.json_response(g.to_dict())

    async def delete_group(self, request: web.Request) -> web.Response:
        g = self._group_or_404(request)
        await self.engine.stop(g.id)
        self.groups.delete(g.id)
        self._schedule_state()
        return web.json_response({"ok": True})

    async def play_group(self, request: web.Request) -> web.Response:
        g = self._group_or_404(request)
        body = await self._body(request)
        res = await self.engine.play(g.id, body.get("params"), bool(body.get("preview", False)), bool(body.get("force", False)))
        return web.json_response(res, status=200 if res.get("ok") else 409)

    async def stop_group(self, request: web.Request) -> web.Response:
        g = self._group_or_404(request)
        body = await self._body(request)
        return web.json_response(await self.engine.stop(g.id, restore=bool(body.get("restore", True))))

    async def patch_params(self, request: web.Request) -> web.Response:
        g = self._group_or_404(request)
        return web.json_response(await self.engine.update_params(g.id, await self._body(request)))

    async def resume_light(self, request: web.Request) -> web.Response:
        g = self._group_or_404(request)
        body = await self._body(request)
        await self.engine.resume_light(g.id, str(body.get("light", "")))
        return web.json_response({"ok": True})

    async def stop_all(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        await self.engine.stop_all(restore=bool(body.get("restore", True)))
        return web.json_response({"ok": True})

    async def set_master(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        try:
            self.engine.set_master(float(body.get("value", 255)) / 255)
        except (TypeError, ValueError):
            raise web.HTTPBadRequest(text="value must be 0-255")
        return web.json_response({"ok": True})

    async def save_preset(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        gids = [gid for gid in body.get("groups", []) if self.groups.get(gid)]
        try:
            self.presets.save(str(body.get("name", "")), {gid: self.groups.get(gid).params.to_dict() for gid in gids})
        except ValueError as exc:
            raise web.HTTPBadRequest(text=str(exc))
        self._schedule_state()
        return web.json_response({"ok": True})

    async def play_preset(self, request: web.Request) -> web.Response:
        p = self.presets.get(request.match_info["name"])
        if p is None:
            raise web.HTTPNotFound(text="Unknown preset")
        results = {}
        for gid, params in p.get("groups", {}).items():
            if self.groups.get(gid):
                results[gid] = await self.engine.play(gid, Params.from_dict(params).to_dict(), force=True)
        return web.json_response({"ok": True, "results": results})

    async def delete_preset(self, request: web.Request) -> web.Response:
        ok = self.presets.delete(request.match_info["name"])
        self._schedule_state()
        return web.json_response({"ok": ok})

    async def save_palette(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        try:
            pid = self.palettes.save_custom(str(body.get("name", "")), list(body.get("stops", [])))
        except (ValueError, TypeError) as exc:
            raise web.HTTPBadRequest(text=str(exc))
        return web.json_response({"ok": True, "id": pid})

    async def delete_palette(self, request: web.Request) -> web.Response:
        return web.json_response({"ok": self.palettes.delete_custom(request.match_info["pid"])})
