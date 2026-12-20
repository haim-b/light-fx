"""FX groups: named, ordered sets of lights that one effect runs on."""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from .effects import Params

log = logging.getLogger(__name__)


@dataclass
class FxGroup:
    id: str
    name: str
    lights: list[str] = field(default_factory=list)
    params: Params = field(default_factory=Params)
    #: HA group light used for uniform frames: "" = find one automatically, "none" = never.
    sync_entity: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "lights": list(self.lights), "params": self.params.to_dict(),
                "sync_entity": self.sync_entity}


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "group"


class GroupStore:
    def __init__(self, data_dir: Path | None = None):
        self._file = data_dir / "groups.json" if data_dir else None
        self._groups: dict[str, FxGroup] = {}
        self._load()

    def _load(self) -> None:
        if not self._file or not self._file.exists():
            return
        try:
            for item in json.loads(self._file.read_text(encoding="utf-8")):
                g = FxGroup(item["id"], item["name"], list(item.get("lights", [])), Params.from_dict(item.get("params")),
                            str(item.get("sync_entity", "")))
                self._groups[g.id] = g
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.error("Could not load groups: %s", exc)

    def save(self) -> None:
        if self._file:
            data = [g.to_dict() for g in self._groups.values()]
            self._file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def all(self) -> list[FxGroup]:
        return list(self._groups.values())

    def get(self, gid: str) -> FxGroup | None:
        return self._groups.get(gid)

    def create(self, name: str, lights: list[str], params: dict | None = None) -> FxGroup:
        name = name.strip() or "Group"
        base = slugify(name)
        gid, i = base, 2
        while gid in self._groups:
            gid, i = f"{base}_{i}", i + 1
        g = FxGroup(gid, name, _dedupe(lights), Params.from_dict(params))
        self._groups[gid] = g
        self.save()
        return g

    def update(self, gid: str, name: str | None = None, lights: list[str] | None = None,
               sync_entity: str | None = None) -> FxGroup | None:
        g = self._groups.get(gid)
        if g is None:
            return None
        if name is not None and name.strip():
            g.name = name.strip()
        if lights is not None:
            g.lights = _dedupe(lights)
        if sync_entity is not None:
            g.sync_entity = str(sync_entity).strip()
        self.save()
        return g

    def delete(self, gid: str) -> FxGroup | None:
        g = self._groups.pop(gid, None)
        if g:
            self.save()
        return g


def _dedupe(items: list[str]) -> list[str]:
    seen, out = set(), []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(str(x))
    return out
