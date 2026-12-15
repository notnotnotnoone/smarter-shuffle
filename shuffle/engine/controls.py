"""Live knobs (reach, blend, pause) shared by the engine, the UI and the remote."""

import threading

from shuffle import store


class Controls:
    def __init__(self, db_path: str, defaults):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._vetoes: set[str] = set()
        store.init_db(db_path)
        self._reach = self._load("reach", defaults.reach)
        self._blend = self._load("blend", defaults.blend)
        self._paused = store.get_setting(db_path, "paused") == "1"

    def _load(self, name: str, default: float) -> float:
        try:
            return min(1.0, max(0.0, float(store.get_setting(self.db_path, name))))
        except (TypeError, ValueError):
            return float(default)

    @property
    def reach(self) -> float:
        return self._reach

    @property
    def blend(self) -> float:
        return self._blend

    @property
    def paused(self) -> bool:
        return self._paused

    def nudge(self, name: str, delta: float) -> float:
        if name not in ("reach", "blend"):
            raise ValueError(name)
        with self._lock:
            value = round(min(1.0, max(0.0, getattr(self, "_" + name) + delta)), 2)
            setattr(self, "_" + name, value)
            store.set_setting(self.db_path, name, str(value))
            return value

    def set_paused(self, v: bool) -> None:
        with self._lock:
            self._paused = bool(v)
            store.set_setting(self.db_path, "paused", "1" if v else "0")

    def veto(self, track_id: str) -> None:
        with self._lock:
            self._vetoes.add(track_id)

    def is_vetoed(self, track_id: str) -> bool:
        return track_id in self._vetoes

    def clear_veto(self, track_id: str) -> None:
        with self._lock:
            self._vetoes.discard(track_id)
