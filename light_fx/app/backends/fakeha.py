"""An in-memory stand-in for Home Assistant's websocket API, for the dry run and tests."""
from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any, Callable

log = logging.getLogger(__name__)

FLOODS = [
    ("light.garden_flood_light_east_1", "Garden flood light east 1"),
    ("light.garden_flood_light_east_2", "Garden flood light east 2"),
    ("light.garden_flood_light_north_1", "Garden flood light north 1"),
    ("light.garden_flood_light_north_2", "Garden flood light north 2"),
]
CORNICE = [(f"light.cornice_light_{i}", f"Cornice light {i}") for i in range(1, 6)]
FLOOD_GROUP = ("light.garden_flood_lights", "Garden flood lights")


class FakeHA:
    """Implements the subset of HAClient that HABackend uses."""

    def __init__(self, latency: float = 0.01, verbose: bool = False):
        self.latency = latency
        self.verbose = verbose
        self.connected = False
        self.calls: list[tuple[str, dict]] = []
        self._subs: list[tuple[str, Callable[[dict], None]]] = []
        self.states: dict[str, dict] = {}
        self.entities: list[dict] = []
        self.devices: list[dict] = []
        self.areas = [{"area_id": "garden", "name": "Garden"}, {"area_id": "knysh", "name": "Entrance"}]
        self.groups: dict[str, list[str]] = {}
        for eid, name in FLOODS:
            self._add(eid, name, "mqtt", "garden", "Gledopto", "GL-FL-005P", 2000, 6535)
        for eid, name in CORNICE:
            self._add(eid, name, "yeelight", "knysh", "Yeelight", "colorc", 2700, 6500)
        geid, gname = FLOOD_GROUP
        self._add(geid, gname, "mqtt", "garden", "Zigbee2MQTT", "Group", 2000, 6535)
        self.groups[geid] = [eid for eid, _ in FLOODS]
        # A disabled leftover and a plain on/off light, which must both be ignored.
        self.entities.append({"entity_id": "light.old_cornice_1", "platform": "mqtt", "disabled_by": "user", "device_id": None})
        self.states["light.porch_switch"] = {"entity_id": "light.porch_switch", "state": "off",
                                             "attributes": {"friendly_name": "Porch", "supported_color_modes": ["onoff"]}}

    def _add(self, eid, name, platform, area, manufacturer, model, kmin, kmax) -> None:
        dev_id = uuid.uuid4().hex
        self.devices.append({"id": dev_id, "name": name, "name_by_user": None, "area_id": area,
                             "manufacturer": manufacturer, "model": model})
        self.entities.append({"entity_id": eid, "platform": platform, "device_id": dev_id, "area_id": None,
                              "hidden_by": None, "disabled_by": None})
        self.states[eid] = {
            "entity_id": eid,
            "state": "off",
            "attributes": {"friendly_name": name, "supported_color_modes": ["color_temp", "xy"],
                           "min_color_temp_kelvin": kmin, "max_color_temp_kelvin": kmax},
        }

    # ------------------------------------------------------------ HAClient interface

    async def run(self, on_connect) -> None:
        self.connected = True
        await on_connect()
        await asyncio.Event().wait()

    async def command(self, payload: dict, timeout: float = 30) -> Any:
        t = payload.get("type")
        if t == "config/entity_registry/list":
            return [dict(e) for e in self.entities]
        if t == "config/device_registry/list":
            return [dict(d) for d in self.devices]
        if t == "config/area_registry/list":
            return [dict(a) for a in self.areas]
        if t == "get_states":
            return [dict(s) for s in self.states.values()]
        if t == "call_service":
            return await self._call(payload, user_id="addon")
        raise ValueError(f"unsupported command {t}")

    def send(self, payload: dict, on_result=None) -> None:
        async def go() -> None:
            try:
                res: Any = await self.command(payload)
            except Exception as exc:  # noqa: BLE001
                res = exc
            if on_result:
                on_result(res)

        asyncio.ensure_future(go())

    async def subscribe(self, payload: dict, cb) -> None:
        self._subs.append((payload.get("event_type", ""), cb))

    # ------------------------------------------------------------ simulation

    def _fire(self, event_type: str, data: dict, context: dict) -> None:
        for et, cb in list(self._subs):
            if et == event_type:
                cb({"event_type": event_type, "data": data, "context": context})

    async def _call(self, payload: dict, user_id: str | None) -> dict:
        domain, service = payload.get("domain"), payload.get("service")
        data = dict(payload.get("service_data") or {})
        ctx = {"id": uuid.uuid4().hex, "user_id": user_id, "parent_id": None}
        self._fire("call_service", {"domain": domain, "service": service, "service_data": data}, ctx)
        self.calls.append((service, data))
        eid0 = data.get("entity_id")
        if isinstance(eid0, str) and getattr(self, "fail_next", set()) and eid0 in self.fail_next:
            self.fail_next.discard(eid0)
            raise RuntimeError(f"simulated failure for {eid0}")
        if self.verbose:
            log.info("HA call light.%s %s", service, data)
        await asyncio.sleep(self.latency)
        eids = data.get("entity_id")
        eids = [eids] if isinstance(eids, str) else list(eids or [])
        for eid in eids:
            for target in self.groups.get(eid, []) + [eid]:
                self._apply(target, service, data, ctx)
        return {"context": ctx}

    def _apply(self, eid: str, service: str, data: dict, ctx: dict) -> None:
        old = self.states.get(eid)
        if old is None:
            return
        attrs = dict(old["attributes"])
        state = "off" if service == "turn_off" else "on"
        if state == "on":
            if "brightness" in data:
                attrs["brightness"] = data["brightness"]
            if "rgb_color" in data:
                attrs["rgb_color"], attrs["color_mode"] = data["rgb_color"], "xy"
            if "hs_color" in data:
                attrs["hs_color"], attrs["color_mode"] = data["hs_color"], "xy"
            if "color_temp_kelvin" in data:
                attrs["color_temp_kelvin"], attrs["color_mode"] = data["color_temp_kelvin"], "color_temp"
        new = {"entity_id": eid, "state": state, "attributes": attrs}
        self.states[eid] = new
        self._fire("state_changed", {"entity_id": eid, "old_state": old, "new_state": new}, ctx)

    async def external_call(self, service: str, data: dict) -> None:
        """Simulate someone else (a dashboard, an automation) calling a light service."""
        await self._call({"domain": "light", "service": service, "service_data": data}, user_id="someone")
