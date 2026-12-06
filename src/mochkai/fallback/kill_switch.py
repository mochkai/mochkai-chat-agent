"""The kill switch: when it is on, only the Fallback Responder answers.

The graph depends on the ``KillSwitch`` protocol, so production can read the flag
from DynamoDB (a later milestone) while local runs and tests use ``StaticKillSwitch``.
"""

from dataclasses import dataclass
from typing import Protocol


class KillSwitch(Protocol):
    """Reads whether the kill switch is on. Called once per Visitor turn."""

    def is_on(self) -> bool:
        """Report whether the kill switch is on.

        Returns:
            ``True`` if every turn must go to the Fallback Responder.
        """
        ...


@dataclass
class StaticKillSwitch:
    """A kill switch held in memory, for local runs and tests.

    Set ``on`` at any time to flip it; the next turn sees the new value.

    Attributes:
        on: Whether the kill switch is on.
    """

    on: bool = False

    def is_on(self) -> bool:
        """Report whether the kill switch is on.

        Returns:
            The current value of ``on``.
        """
        return self.on
