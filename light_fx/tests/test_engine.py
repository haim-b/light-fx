"""Engine tests. Run from light_fx/:  python -m pytest -q"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.backends.fakeha import CORNICE, FLOOD_GROUP, FLOODS, FakeHA  # noqa: E402
from app.backends.hass import HABackend, diff_fields, restore_call, target_fields  # noqa: E402
from app.color import Px  # noqa: E402
from app.config import Settings  # noqa: E402
from app.effects import REGISTRY, Params, render  # noqa: E402
from app.groups import GroupStore  # noqa: E402
from app.lights import LightRegistry  # noqa: E402
from app.palettes import PaletteLibrary, sample_stops  # noqa: E402
from app.ratelimit import TokenBucket  # noqa: E402
from app.scheduler import Engine  # noqa: E402

FLOOD_IDS = [f"ha:{e}" for e, _ in FLOODS]
CORNICE_IDS = [f"ha:{e}" for e, _ in CORNICE]


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- effects & palettes


def test_every_effect_renders_valid_frames():
    pals = PaletteLibrary()
    for eid, eff in REGISTRY.items():
        for n in range(1, 11):
            for mirror in (False, True):
                params = Params(effect=eid, mirror=mirror, reverse=n % 2 == 0)
                for t in (0.0, 0.37, 5.1, 123.4, 4000.0):
                    frame = render(eff, t, n, params, pals)
                    assert len(frame) == n, eid
                    for px in frame:
                        assert isinstance(px, Px)
                        assert 0 <= px.level <= 255
                        if px.is_white:
                            assert 1700 <= px.ct <= 6500


def test_effects_are_deterministic():
    pals = PaletteLibrary()
    for eid, eff in REGISTRY.items():
        p = Params(effect=eid)
        assert render(eff, 12.34, 7, p, pals) == render(eff, 12.34, 7, p, pals), eid


def test_uniform_effects_are_uniform():
    pals = PaletteLibrary()
    for eid, eff in REGISTRY.items():
        if not eff.uniform:
            continue
        for t in (0.1, 3.3, 77.7):
            frame = render(eff, t, 6, Params(effect=eid), pals)
            assert all(px == frame[0] for px in frame), eid


def test_library_size():
    assert len(REGISTRY) >= 90
    assert len(PaletteLibrary().list()) >= 120


def test_builtin_palette_ids_are_categorised_once():
    from app import palettes as P

    sets = [P._NATURE, P._MOOD, P._HOLIDAY, P._TWO_TONE]
    for s in sets:
        assert s <= set(P._BUILTIN), s - set(P._BUILTIN)  # no typos
    for a in range(len(sets)):
        for b in range(a + 1, len(sets)):
            assert not sets[a] & sets[b]


def test_effect_defaults_name_real_palettes():
    lib = PaletteLibrary()
    for eid, eff in REGISTRY.items():
        pal = eff.defaults.get("palette")
        if pal:
            assert lib.exists(pal), (eid, pal)


def test_every_palette_has_a_category_and_renders():
    lib = PaletteLibrary()
    for p in lib.list():
        assert p.get("category"), p["id"]
        sample = lib.sampler(p["id"], [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
        for x in (0.0, 0.3, 0.99):
            assert all(0 <= ch <= 255 for ch in sample(x)), p["id"]


def test_spatial_effects_actually_vary():
    """A non-uniform, non-static effect should not show one color everywhere forever."""
    pals = PaletteLibrary()
    for eid, eff in REGISTRY.items():
        if eff.uniform or eff.static or eff.category == "White":
            continue
        frames = set()
        for t in [i * 0.731 for i in range(60)]:
            frames.add(tuple(render(eff, t, 6, Params(effect=eid, **eff.defaults), pals)))
        assert len(frames) > 1, eid  # it moves
        assert any(len(set(f)) > 1 for f in frames), eid  # lights differ from each other


def test_palette_sampling_wraps_and_interpolates():
    stops = [(0.0, (0, 0, 0)), (0.5, (200, 100, 0))]
    assert sample_stops(stops, 0.25) == (100, 50, 0)
    assert sample_stops(stops, 0.75) == (100, 50, 0)  # wraps back to black
    assert sample_stops(stops, 1.25) == sample_stops(stops, 0.25)


def test_custom_palette_roundtrip(tmp_path):
    lib = PaletteLibrary(tmp_path)
    pid = lib.save_custom("My Sea", [[0, "#000044"], [255, "#00ffff"]])
    again = PaletteLibrary(tmp_path)
    assert again.exists(pid)
    assert again.delete_custom(pid)


# ---------------------------------------------------------------- rate limiting & diffs


def test_token_bucket_never_exceeds_rate():
    t = [0.0]
    b = TokenBucket(10, burst=3, clock=lambda: t[0])
    taken = 0
    for _ in range(1000):  # 10 s in 10 ms steps
        t[0] += 0.01
        while b.try_take():
            taken += 1
    assert taken <= 10 * 10 + 3


def test_diff_skips_unchanged_fields():
    fields = target_fields(Px(255, 0, 0), None)
    assert diff_fields(fields, [{}], 0.0) == fields  # first send is full
    last = dict(fields, _full=0.0)
    assert diff_fields(fields, [last], 1.0) == {}
    dimmer = target_fields(Px(128, 0, 0), None)
    assert set(diff_fields(dimmer, [last], 1.0)) == {"brightness"}
    off = target_fields(Px(), None)
    assert diff_fields(off, [last], 1.0) == {"state": "off"}


def test_restore_call_uses_color_mode():
    snap = {"state": "on", "attributes": {"brightness": 80, "color_mode": "color_temp", "color_temp_kelvin": 3000, "hs_color": [30, 50]}}
    assert restore_call(snap) == ("turn_on", {"transition": 1, "brightness": 80, "color_temp_kelvin": 3000})
    assert restore_call({"state": "off", "attributes": {}}) == ("turn_off", {"transition": 1})
    assert restore_call({"state": "unavailable", "attributes": {}}) is None


# ---------------------------------------------------------------- Home Assistant backend with a fake HA


async def _setup(tmp_path, rate=10.0):
    fake = FakeHA()
    ha = HABackend(fake, slow_rate=rate, fast_interval=0.1)
    await ha.start()
    await asyncio.wait_for(ha.ready.wait(), 2)
    settings = Settings(data_dir=tmp_path, zigbee_rate_limit=rate)
    registry = LightRegistry({"ha": ha}, tmp_path)
    groups = GroupStore(tmp_path)
    engine = Engine(settings, registry, groups, PaletteLibrary(tmp_path))
    return fake, ha, registry, groups, engine


def _targets(calls):
    return [d.get("entity_id") for _s, d in calls]


def test_lights_come_from_ha_with_names_and_areas(tmp_path):
    async def go():
        fake, ha, registry, _g, _e = await _setup(tmp_path)
        rows = {d["id"]: d for d in registry.all()}
        await ha.stop()
        return rows

    rows = run(go())
    assert rows["ha:light.cornice_light_1"]["display_name"] == "Cornice light 1"
    assert rows["ha:light.cornice_light_1"]["area"] == "Entrance"
    assert rows["ha:light.cornice_light_1"]["extra"]["speed"] == "fast"
    assert rows["ha:light.garden_flood_light_east_1"]["area"] == "Garden"
    assert rows["ha:light.garden_flood_light_east_1"]["extra"]["speed"] == "slow"
    assert rows[f"ha:{FLOOD_GROUP[0]}"]["extra"]["group"] is True
    assert "ha:light.old_cornice_1" not in rows  # disabled in HA
    assert "ha:light.porch_switch" not in rows  # on/off only


def test_spatial_effect_respects_zigbee_rate_limit(tmp_path):
    async def go():
        fake, ha, _r, groups, engine = await _setup(tmp_path, rate=10)
        g = groups.create("Floods", FLOOD_IDS)
        assert (await engine.play(g.id, {"effect": "rainbow_spread", "speed": 255}))["ok"]
        engine.start()
        start = len(fake.calls)
        await asyncio.sleep(3.0)
        calls = fake.calls[start:]
        await engine.stop_all()
        await ha.stop()
        return calls

    calls = run(go())
    assert calls, "nothing was sent"
    assert len(calls) <= 10 * 3 + 5  # 10/s plus the initial burst
    assert set(_targets(calls)) <= {e for e, _ in FLOODS}  # spatial: per-light calls
    assert all("transition" in d for _s, d in calls)


def test_uniform_effect_uses_group_light(tmp_path):
    async def go():
        fake, ha, _r, groups, engine = await _setup(tmp_path)
        g = groups.create("Floods", FLOOD_IDS)
        assert engine.sync_target(g) is None  # Z2M group lights don't list members, so no automatic match
        groups.update(g.id, sync_entity=FLOOD_GROUP[0])
        assert engine.sync_target(g) == FLOOD_GROUP[0]
        await engine.play(g.id, {"effect": "rainbow"})
        engine.start()
        start = len(fake.calls)
        await asyncio.sleep(1.5)
        calls = fake.calls[start:]
        await engine.stop_all()
        await ha.stop()
        return calls

    calls = run(go())
    assert calls
    assert set(_targets(calls)) == {FLOOD_GROUP[0]}


def test_failed_call_is_resent(tmp_path):
    """A light that rejects a command (e.g. a Yeelight music-mode error) catches up on the next frame."""
    eid = CORNICE[0][0]

    async def go():
        fake, ha, _r, groups, engine = await _setup(tmp_path)
        fake.fail_next = {eid}
        g = groups.create("Cornice", CORNICE_IDS)
        await engine.play(g.id, {"effect": "solid", "colors": ["#00ff00", "#000000", "#000000"]})
        engine.start()
        await asyncio.sleep(1.5)
        state = dict(fake.states[eid])
        sent = [d for _s, d in fake.calls if d.get("entity_id") == eid]
        await engine.stop_all()
        await ha.stop()
        return state, sent

    state, sent = run(go())
    assert len(sent) >= 2, "the failed command was never sent again"
    assert state["state"] == "on"
    assert state["attributes"].get("brightness")


def test_fast_lights_get_frequent_frames(tmp_path):
    async def go():
        fake, ha, _r, groups, engine = await _setup(tmp_path, rate=5)
        g = groups.create("Cornice", CORNICE_IDS)
        await engine.play(g.id, {"effect": "rainbow_spread", "speed": 255})
        engine.start()
        start = len(fake.calls)
        await asyncio.sleep(1.5)
        calls = fake.calls[start:]
        await engine.stop_all()
        await ha.stop()
        return calls

    calls = run(go())
    per_light = {e: _targets(calls).count(e) for e, _ in CORNICE}
    # 100 ms frames: far more than the 5/s Zigbee budget would allow for 5 lights.
    assert all(n >= 8 for n in per_light.values()), per_light


def test_overlapping_groups_and_restore(tmp_path):
    async def go():
        fake, ha, _r, groups, engine = await _setup(tmp_path)
        a = groups.create("A", FLOOD_IDS[:2])
        b = groups.create("B", FLOOD_IDS[1:3])
        assert (await engine.play(a.id, {"effect": "chase"}))["ok"]
        res = await engine.play(b.id, {"effect": "fire"})
        assert not res["ok"] and res["conflicts"] == [a.id]
        assert (await engine.play(b.id, {"effect": "fire"}, force=True))["ok"]
        assert a.id not in engine.running
        assert engine.owner == {FLOOD_IDS[1]: b.id, FLOOD_IDS[2]: b.id}
        assert FLOOD_IDS[1] in engine.snapshots  # keeps its original snapshot
        await engine.stop(b.id)
        await asyncio.sleep(0.6)
        restored = [d["entity_id"] for _s, d in fake.calls if d.get("transition") == 1]
        states = {e: fake.states[e]["state"] for e, _ in FLOODS}
        await ha.stop()
        return restored, states

    restored, states = run(go())
    # A's own light is restored when A stops; the shared one only once, when B stops.
    assert sorted(restored) == sorted([FLOODS[0][0], FLOODS[1][0], FLOODS[2][0]])
    assert set(states.values()) == {"off"}  # all floods started off


def test_external_change_pauses_light(tmp_path):
    async def go():
        fake, ha, _r, groups, engine = await _setup(tmp_path)
        g = groups.create("Floods", FLOOD_IDS)
        await engine.play(g.id, {"effect": "chase"})
        engine.start()
        await asyncio.sleep(0.5)
        own_paused = set(engine.running[g.id].paused)
        await fake.external_call("turn_off", {"entity_id": FLOODS[2][0]})  # e.g. an HA dashboard
        await asyncio.sleep(0.2)
        paused = set(engine.running[g.id].paused)
        start = len(fake.calls)
        await asyncio.sleep(1.0)
        later = set(_targets(fake.calls[start:]))
        await engine.stop_all()
        await ha.stop()
        return own_paused, paused, later

    own_paused, paused, later = run(go())
    assert own_paused == set()  # our own calls never count as someone else's
    assert paused == {FLOOD_IDS[2]}
    assert FLOODS[2][0] not in later


def test_old_light_ids_migrate_by_name(tmp_path):
    async def go():
        _f, ha, registry, _g, _e = await _setup(tmp_path)
        out = registry.migrate_ids(["z2m:Garden flood light north 1", "yl:0x000000001e36a97a", "ha:light.cornice_light_2"])
        await ha.stop()
        return out

    assert run(go()) == ["ha:light.garden_flood_light_north_1", "ha:light.cornice_light_2"]
