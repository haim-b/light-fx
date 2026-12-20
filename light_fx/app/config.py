"""Add-on options and runtime settings."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from .backends.hass import DEFAULT_FAST_PLATFORMS

log = logging.getLogger(__name__)

DEFAULTS = {
    "zigbee_rate_limit": 12.0,
    "zigbee_latency_ms": 150,
    "fast_platforms": list(DEFAULT_FAST_PLATFORMS),
    "fast_interval_ms": 150,
    "wifi_latency_ms": 50,
    "takeover_mode": "pause_light",
    "auto_stop_overlapping": False,
    "api_allowed_networks": ["127.0.0.1/32", "172.30.32.0/23"],
    "log_level": "info",
}

HA_WS_URL = "ws://supervisor/core/websocket"


@dataclass
class Settings:
    data_dir: Path
    zigbee_rate_limit: float = 12.0
    zigbee_latency_ms: int = 150
    fast_platforms: list[str] = field(default_factory=lambda: list(DEFAULT_FAST_PLATFORMS))
    fast_interval_ms: int = 150
    wifi_latency_ms: int = 50
    takeover_mode: str = "pause_light"
    auto_stop_overlapping: bool = False
    api_allowed_networks: list[str] = field(default_factory=list)
    log_level: str = "info"
    http_host: str = "0.0.0.0"
    http_port: int = 8742
    dry_run: bool = False
    ha_url: str = HA_WS_URL
    ha_token: str = ""


S6_ENV_DIR = Path("/run/s6/container_environment")


def _s6_env(name: str) -> str:
    """The HA base image's s6 init keeps the container's environment here, even when the process doesn't get it."""
    try:
        return (S6_ENV_DIR / name).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def load_settings(data_dir: str | None = None, dry_run: bool = False) -> Settings:
    ddir = Path(data_dir or os.environ.get("LIGHT_FX_DATA", "/data"))
    ddir.mkdir(parents=True, exist_ok=True)
    opts = dict(DEFAULTS)
    opt_file = ddir / "options.json"
    if opt_file.exists():
        try:
            opts.update(json.loads(opt_file.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            log.error("Could not read %s: %s", opt_file, exc)
    s = Settings(data_dir=ddir, dry_run=dry_run, **{k: opts[k] for k in DEFAULTS})
    s.fast_platforms = [p.strip().lower() for p in s.fast_platforms if str(p).strip()]
    s.http_port = int(os.environ.get("LIGHT_FX_PORT", s.http_port))
    # Outside the add-on (development), point these at a real HA with a long-lived token.
    s.ha_url = os.environ.get("HA_URL", HA_WS_URL)
    s.ha_token = os.environ.get("HA_TOKEN") or os.environ.get("SUPERVISOR_TOKEN") or _s6_env("SUPERVISOR_TOKEN")
    if dry_run:
        s.api_allowed_networks = []  # local testing: no network restriction
    return s
