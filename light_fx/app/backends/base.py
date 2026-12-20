"""Backend interface (the Home Assistant backend implements it)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Callable

from ..color import Px


@dataclass
class LightInfo:
    id: str  # globally unique, prefixed with the backend kind ("ha:light.kitchen")
    name: str
    backend: str
    model: str = ""
    address: str = ""  # HA entity id
    online: bool = True
    supports_ct: bool = True
    ct_min: int = 2000  # kelvin
    ct_max: int = 6500
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


class Backend:
    kind: str = ""
    #: True when one command can drive several lights in the same radio frame.
    multicast: bool = False

    def __init__(self) -> None:
        #: Called with a light id when someone else changed a light we are driving.
        self.on_external_change: Callable[[str], None] | None = None
        #: Called when the set of known lights or groups changes.
        self.on_lights_changed: Callable[[], None] | None = None

    async def start(self) -> None:
        raise NotImplementedError

    async def stop(self) -> None:
        raise NotImplementedError

    def lights(self) -> list[LightInfo]:
        raise NotImplementedError

    def light(self, light_id: str) -> LightInfo | None:
        for li in self.lights():
            if li.id == light_id:
                return li
        return None

    def frame_interval(self, light_id: str) -> float:
        """Shortest useful time between two commands to one light, in seconds."""
        return 0.1

    async def prepare(self, light_ids: list[str]) -> None:
        """Called before an effect starts driving these lights."""

    async def release(self, light_ids: list[str]) -> None:
        """Called after an effect stops driving these lights (before restore)."""

    def snapshot(self, light_id: str) -> dict | None:
        """Current state of a light, so it can be restored later."""
        return None

    async def restore(self, light_id: str, snap: dict) -> None:
        raise NotImplementedError

    def send(self, light_id: str, px: Px, transition: float) -> None:
        """Queue a target for one light. Never blocks."""
        raise NotImplementedError

    def send_group(self, group_key: str, light_ids: list[str], px: Px, transition: float) -> bool:
        """Send one command to several lights at once. Returns False when not possible."""
        return False

    def is_slow(self, light_id: str) -> bool:
        """True for lights on a shared, low-bandwidth radio (Zigbee and similar)."""
        return False

    def auto_group(self, light_ids: list[str]) -> str | None:
        """A group target whose members are exactly these lights, if one exists."""
        return None

    def group_entities(self) -> list[dict]:
        return []

    def stats(self) -> dict:
        return {}

    def external_groups(self) -> list[dict]:
        """Existing groups (and areas) whose lights can be imported into an FX group."""
        return []
