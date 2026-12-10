# src/v2v_sim/attacks/base.py
from abc import ABC, abstractmethod
from typing import Any


class AttackStrategy(ABC):
    name: str

    def reset(self) -> None:
        """Reset any stateful attack accumulators or buffers."""

    @abstractmethod
    def apply(self, context: dict[str, Any], bsms: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Return updated BSM list after injecting, altering, or dropping messages."""