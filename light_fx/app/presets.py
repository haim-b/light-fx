"""Presets: a named set of groups, each with its effect parameters."""
from __future__ import annotations

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)


class PresetStore:
    def __init__(self, data_dir: Path | None = None):
        self._file = data_dir / "presets.json" if data_dir else None
        self._presets: dict[str, dict] = {}
        if self._file and self._file.exists():
            try:
                self._presets = json.loads(self._file.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                log.error("Could not load presets: %s", exc)

    def _save(self) -> None:
        if self._file:
            self._file.write_text(json.dumps(self._presets, indent=2, ensure_ascii=False), encoding="utf-8")

    def all(self) -> list[dict]:
        return [{"name": name, **body} for name, body in sorted(self._presets.items(), key=lambda kv: kv[0].lower())]

    def get(self, name: str) -> dict | None:
        return self._presets.get(name)

    def save(self, name: str, groups: dict[str, dict]) -> None:
        name = name.strip()
        if not name:
            raise ValueError("Preset name is required")
        if not groups:
            raise ValueError("A preset needs at least one group")
        self._presets[name] = {"groups": groups}
        self._save()

    def delete(self, name: str) -> bool:
        if self._presets.pop(name, None) is None:
            return False
        self._save()
        return True
