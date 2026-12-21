"""Reactive state store for OpenUI Lang 1.0."""

from typing import Any, Callable, Dict, Set


class StateStore:
    def __init__(self) -> None:
        self._state: Dict[str, Any] = {}
        self._pristine: Set[str] = set()
        self._listeners: list[Callable[[], None]] = []

    def get(self, name: str) -> Any:
        return self._state.get(name)

    def has(self, name: str) -> bool:
        return name in self._state

    def set(self, name: str, value: Any, pristine: bool = False) -> None:
        if pristine:
            self._pristine.add(name)
        else:
            self._pristine.discard(name)

        if name in self._state:
            existing = self._state[name]
            if type(existing) is type(value) and existing == value:
                return

        self._state[name] = value
        self._notify()

    def subscribe(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def _unsub() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _unsub

    def get_snapshot(self) -> Dict[str, Any]:
        return dict(self._state)

    def initialize(self, defaults: Dict[str, Any], persisted: Dict[str, Any]) -> None:
        changed = False
        for key, val in persisted.items():
            self._pristine.discard(key)
            if key not in self._state or type(self._state[key]) is not type(val) or self._state[key] != val:
                self._state[key] = val
                changed = True
        for key, val in defaults.items():
            if key not in self._state:
                self._state[key] = val
                self._pristine.add(key)
                changed = True
            elif key in self._pristine and (
                type(self._state[key]) is not type(val) or self._state[key] != val
            ):
                self._state[key] = val
                changed = True
        if changed:
            self._notify()

    def dispose(self) -> None:
        self._state.clear()
        self._pristine.clear()
        self._listeners.clear()

    def _notify(self) -> None:
        for fn in list(self._listeners):
            fn()
