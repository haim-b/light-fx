"""All known lights, with their Home Assistant names and optional local display names."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from .backends.base import Backend, LightInfo

log = logging.getLogger(__name__)


class LightRegistry:
    def __init__(self, backends: dict[str, Backend], data_dir: Path | None = None):
        self.backends = backends  # keyed by backend kind, which is also the light id prefix
        self._file = data_dir / "lights.json" if data_dir else None
        self.aliases: dict[str, str] = {}
        if self._file and self._file.exists():
            try:
                self.aliases = json.loads(self._file.read_text(encoding="utf-8")).get("aliases", {})
            except (OSError, ValueError) as exc:
                log.error("Could not read %s: %s", self._file, exc)

    def backend_for(self, light_id: str) -> Backend | None:
        return self.backends.get(light_id.split(":", 1)[0])

    def get(self, light_id: str) -> LightInfo | None:
        be = self.backend_for(light_id)
        return be.light(light_id) if be else None

    def online_ids(self) -> set[str]:
        return {li.id for be in self.backends.values() for li in be.lights() if li.online}

    def all(self) -> list[dict]:
        out = []
        for be in self.backends.values():
            for li in be.lights():
                d = li.to_dict()
                d["ha_name"] = li.name
                d["area"] = li.extra.get("area", "")
                d["hidden"] = bool(li.extra.get("hidden"))
                d["display_name"] = self.aliases.get(li.id) or li.name
                out.append(d)
        out.sort(key=lambda d: (d["hidden"], d["area"] == "", d["area"].lower(), d["display_name"].lower()))
        return out

    def name(self, light_id: str) -> str:
        if light_id in self.aliases:
            return self.aliases[light_id]
        li = self.get(light_id)
        return li.name if li else light_id

    def rename(self, light_id: str, alias: str) -> None:
        alias = alias.strip()
        if alias:
            self.aliases[light_id] = alias
        else:
            self.aliases.pop(light_id, None)
        if self._file:
            self._file.write_text(json.dumps({"aliases": self.aliases}, indent=2, ensure_ascii=False), encoding="utf-8")

    def external_groups(self) -> list[dict]:
        out = []
        for be in self.backends.values():
            out.extend(be.external_groups())
        return out

    def group_entities(self) -> list[dict]:
        out = []
        for be in self.backends.values():
            out.extend(be.group_entities())
        return out

    def migrate_ids(self, light_ids: list[str]) -> list[str]:
        """Map light ids from version 0.1 (z2m:/yl:) to HA lights with the same name; drop the rest."""
        by_name = {}
        for be in self.backends.values():
            for li in be.lights():
                by_name.setdefault(li.name.lower(), li.id)
        out = []
        for lid in light_ids:
            if self.backend_for(lid) is not None:
                out.append(lid)
                continue
            old = lid.split(":", 1)[-1]
            new = by_name.get(self.aliases.get(lid, old).lower())
            if new and new not in out:
                out.append(new)
        return out
