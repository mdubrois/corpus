"""Port of the investigations: the health agent as a discussion with branches."""

# system imports
from collections.abc import AsyncIterator
from typing import Protocol

# local imports
from app.domain.account import Language
from app.domain.investigation import Answered, Progress, Summary, Turn


class Investigator(Protocol):
    """Keeps what the agent needs to go on, and asks it.

    ``answer`` sends health data to an AI: the caller checks the consent first. All
    raise ``Unavailable`` if nothing could be asked, and ``NotFound`` for an
    investigation that does not exist or is another twin's."""

    @property
    def model(self) -> str: ...

    async def create(
        self, twin_id: str, entry_id: str, question: str, language: Language
    ) -> str:
        """Prepare an investigation without asking anything yet. Returns its id."""
        ...

    async def delete(self, twin_id: str, investigation_id: str) -> None:
        """Only for one that has no record: otherwise it goes with its record."""
        ...

    async def summarize(
        self, twin_id: str, investigation_id: str, turns: list[Turn], turn_id: str
    ) -> Summary:
        """Sum up the branch that ends at an answered turn. Sends health data to an
        AI. The same branch gives the same summary, without asking again."""
        ...

    def answer(
        self, twin_id: str, investigation_id: str, turns: list[Turn]
    ) -> AsyncIterator[Progress | Answered]:
        """Answer the turns that have no answer, those of several branches at the same
        time. Tells what is going on, then ends with ``Answered``. A turn that the agent
        could not answer, or not in time, still has no answer then. Closing the iterator
        stops the agent."""
        ...
