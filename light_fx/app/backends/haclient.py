"""Minimal Home Assistant websocket client with automatic reconnect."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Awaitable, Callable

log = logging.getLogger(__name__)

EventCb = Callable[[dict], None]


class HAError(Exception):
    pass


class HAClient:
    def __init__(self, url: str, token: str):
        self.url = url
        self.token = token
        self._ws = None
        self._next = 1
        self._pending: dict[int, asyncio.Future] = {}
        self._callbacks: dict[int, Callable[[Any], None]] = {}
        self._subs: dict[int, EventCb] = {}

    @property
    def connected(self) -> bool:
        return self._ws is not None

    async def run(self, on_connect: Callable[[], Awaitable[None]]) -> None:
        import aiohttp

        while True:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.ws_connect(self.url, max_msg_size=0, heartbeat=30) as ws:
                        await ws.receive_json(timeout=10)  # auth_required
                        await ws.send_json({"type": "auth", "access_token": self.token})
                        msg = await ws.receive_json(timeout=10)
                        if msg.get("type") != "auth_ok":
                            raise HAError(f"authentication failed: {msg.get('message', msg.get('type'))}")
                        self._ws = ws
                        reader = asyncio.ensure_future(self._read(ws))
                        try:
                            await on_connect()
                            await reader
                        finally:
                            reader.cancel()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                log.warning("Home Assistant connection lost (%s), retrying in 5 s", exc)
            self._reset()
            await asyncio.sleep(5)

    def _reset(self) -> None:
        self._ws = None
        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(HAError("disconnected"))
        self._pending.clear()
        self._callbacks.clear()
        self._subs.clear()

    async def _read(self, ws) -> None:  # noqa: ANN001
        import aiohttp

        async for raw in ws:
            if raw.type != aiohttp.WSMsgType.TEXT:
                if raw.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                    break
                continue
            data = json.loads(raw.data)
            for msg in data if isinstance(data, list) else [data]:
                self._dispatch(msg)

    def _dispatch(self, msg: dict) -> None:
        mid = msg.get("id")
        if msg.get("type") == "event":
            cb = self._subs.get(mid)
            if cb:
                try:
                    cb(msg.get("event") or {})
                except Exception:  # noqa: BLE001
                    log.exception("Event handler failed")
            return
        if msg.get("type") != "result":
            return
        result = msg.get("result") if msg.get("success") else HAError(str(msg.get("error")))
        fut = self._pending.pop(mid, None)
        if fut is not None and not fut.done():
            if isinstance(result, HAError):
                fut.set_exception(result)
            else:
                fut.set_result(result)
        cb = self._callbacks.pop(mid, None)
        if cb is not None:
            try:
                cb(result)
            except Exception:  # noqa: BLE001
                log.exception("Result handler failed")

    def _send(self, payload: dict) -> int:
        if self._ws is None:
            raise HAError("not connected")
        mid = self._next
        self._next += 1
        asyncio.ensure_future(self._ws.send_str(json.dumps({**payload, "id": mid})))
        return mid

    async def command(self, payload: dict, timeout: float = 30) -> Any:
        fut = asyncio.get_running_loop().create_future()
        mid = self._send(payload)
        self._pending[mid] = fut
        return await asyncio.wait_for(fut, timeout)

    def send(self, payload: dict, on_result: Callable[[Any], None] | None = None) -> None:
        """Fire and forget; on_result gets the result (or an HAError)."""
        try:
            mid = self._send(payload)
        except HAError:
            return
        if on_result is not None:
            self._callbacks[mid] = on_result

    async def subscribe(self, payload: dict, cb: EventCb) -> None:
        fut = asyncio.get_running_loop().create_future()
        mid = self._send(payload)
        self._pending[mid] = fut
        self._subs[mid] = cb
        try:
            await asyncio.wait_for(fut, 30)
        except Exception:
            self._subs.pop(mid, None)
            raise
