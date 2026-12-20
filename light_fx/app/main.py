"""Entry point: python -m app.main [--dry-run] [--data DIR]"""
from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys

from aiohttp import web

from .api import Api
from .backends.base import Backend
from .backends.fakeha import CORNICE, FLOODS, FakeHA
from .backends.haclient import HAClient
from .backends.hass import HABackend
from .config import Settings, load_settings
from .groups import GroupStore
from .lights import LightRegistry
from .palettes import PaletteLibrary
from .presets import PresetStore
from .scheduler import Engine

log = logging.getLogger("light_fx")


async def build(settings: Settings):
    if settings.dry_run:
        conn = FakeHA(verbose=settings.log_level == "debug")
    else:
        if not settings.ha_token:
            log.error("No Home Assistant token: SUPERVISOR_TOKEN is missing (is homeassistant_api enabled?)")
        conn = HAClient(settings.ha_url, settings.ha_token)
    ha = HABackend(conn, settings.zigbee_rate_limit, settings.fast_interval_ms / 1000, settings.fast_platforms)
    backends: dict[str, Backend] = {"ha": ha}
    registry = LightRegistry(backends, settings.data_dir)
    groups = GroupStore(settings.data_dir)
    presets = PresetStore(settings.data_dir)
    palettes = PaletteLibrary(settings.data_dir)
    engine = Engine(settings, registry, groups, palettes)
    api = Api(engine, registry, groups, presets, palettes, settings.api_allowed_networks)
    return ha, backends, registry, groups, engine, api


async def amain(args: argparse.Namespace) -> None:
    settings = load_settings(args.data, dry_run=args.dry_run)
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    ha, backends, registry, groups, engine, api = await build(settings)
    for be in backends.values():
        await be.start()

    async def after_connect() -> None:
        try:
            await asyncio.wait_for(ha.ready.wait(), 60)
        except asyncio.TimeoutError:
            log.warning("Still waiting for Home Assistant; groups from version 0.1 are not migrated yet")
            await ha.ready.wait()
        for g in groups.all():
            new = registry.migrate_ids(g.lights)
            if new != g.lights:
                log.info("Group %s: light ids updated for Home Assistant (%d -> %d lights)", g.name, len(g.lights), len(new))
                groups.update(g.id, lights=new)
        if settings.dry_run and not groups.all():
            groups.create("Garden floods", [f"ha:{e}" for e, _ in FLOODS], {"effect": "rainbow_spread"})
            groups.create("Cornice", [f"ha:{e}" for e, _ in CORNICE], {"effect": "chase"})
        api.lights_changed()

    asyncio.ensure_future(after_connect())

    engine.start()
    runner = web.AppRunner(api.app())
    await runner.setup()
    site = web.TCPSite(runner, settings.http_host, settings.http_port)
    await site.start()
    log.info("Light FX listening on http://%s:%s%s", settings.http_host, settings.http_port, " (dry run)" if settings.dry_run else "")

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError):
            pass  # Windows
    try:
        await stop.wait()
    finally:
        log.info("Shutting down, restoring lights")
        try:
            await asyncio.wait_for(engine.stop_all(restore=True), 5)
            await asyncio.sleep(1.5)  # let queued restore commands go out
        except Exception:  # noqa: BLE001
            pass
        await runner.cleanup()
        for be in backends.values():
            await be.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description="Light FX")
    parser.add_argument("--dry-run", action="store_true", help="simulate Home Assistant and its lights")
    parser.add_argument("--data", help="data directory (default /data)")
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())  # type: ignore[attr-defined]
    try:
        asyncio.run(amain(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
