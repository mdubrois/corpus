"""Investigations: a discussion with the health agent about a symptom, a condition or an
appointment, kept as a graph in which each question is a turn. A turn followed by
several others is where branches start."""

# system imports
from dataclasses import dataclass, field, replace
from typing import Literal

FIRST_TURN = "turn_1"
"""The root of every branch."""
MAX_TURNS = 100
MAX_QUESTION = 2000


@dataclass(frozen=True)
class Source:
    """What a step read: an entry (with its id), a web page (with its address) or a
    metric (its code as the name)."""

    name: str
    id: str | None = None
    url: str | None = None


@dataclass(frozen=True)
class Step:
    """One step of the reasoning: a thought, a reading of the journal, or web pages."""

    kind: Literal["thought", "read", "search"]
    text: str = ""
    """The thought, as the model sums it up."""
    tool: str = ""
    """The tool that read the journal."""
    sources: list[Source] = field(default_factory=list)


@dataclass(frozen=True)
class Option:
    """What could be looked into: a possible cause of a symptom, or a lead about a
    condition. Something to discuss with a doctor, never a diagnosis."""

    name: str
    explanation: str
    supporting: list[str]
    """What in the journal goes in this direction."""
    against: list[str]
    """What in the journal does not fit."""
    uncertainty: str
    evidence: list[str]
    """Ids of the records this option relies on."""
    questions: list[str]
    """What to ask the doctor."""


@dataclass(frozen=True)
class Summary:
    """What a discussion comes to, to be kept as a note."""

    name: str
    text: str


@dataclass(frozen=True)
class Turn:
    """A question, the reasoning and the answer. Two turns with the same parent are two
    branches."""

    id: str
    parent_id: str | None
    """None for the first one only."""
    question: str
    """Empty when the turn looks into an option, or merges a branch."""
    option: str | None = None
    """Name of the option of its parent that this turn looks into."""
    answer: str | None = None
    """None: not answered yet, or the agent failed. It can be asked again."""
    steps: list[Step] = field(default_factory=list)
    options: list[Option] = field(default_factory=list)
    urgent: bool = False
    urgent_reason: str = ""
    merged_id: str | None = None
    """First turn of a branch that the user set aside, when this turn tells another
    branch about it."""


def branch_from(turns: list[Turn], turn_id: str) -> set[str]:
    """Ids of a turn and of all that follows it."""
    found = {turn_id}
    for turn in turns:  # a turn always comes after its parent
        if turn.parent_id in found:
            found.add(turn.id)
    return found


def set_aside(turns: list[Turn]) -> set[str]:
    """Ids of the turns in the branches that were merged into others: they stay
    readable, but nothing can follow them any more."""
    merged = {turn.merged_id for turn in turns if turn.merged_id}
    return {turn_id for start in merged for turn_id in branch_from(turns, start)}


def with_answers(turns: list[Turn], answered: list[Turn]) -> list[Turn]:
    """The turns, with the answers found for those that had none. An answer never
    changes."""
    found = {turn.id: turn for turn in answered if turn.answer is not None}
    return [
        replace(found[turn.id], parent_id=turn.parent_id)
        if turn.answer is None and turn.id in found
        else turn
        for turn in turns
    ]


def path_to(turns: list[Turn], turn_id: str) -> list[Turn]:
    """The turns from the first one down to this one."""
    by_id = {turn.id: turn for turn in turns}
    path: list[Turn] = []
    step: str | None = turn_id
    while step in by_id:
        path.insert(0, by_id[step])
        step = by_id[step].parent_id
    return path


def branch_of(turns: list[Turn], turn_id: str) -> set[str]:
    """Ids of the turns of one branch: those around a turn, between two forks."""
    parents = {turn.id: turn.parent_id for turn in turns}
    children: dict[str, list[str]] = {}
    for turn in turns:
        if turn.parent_id:
            children.setdefault(turn.parent_id, []).append(turn.id)
    found, step = {turn_id}, turn_id
    while (parent := parents.get(step)) and len(children[parent]) == 1:
        found.add(parent)
        step = parent
    step = turn_id
    while len(following := children.get(step, [])) == 1:
        step = following[0]
        found.add(step)
    return found


# -------------------------------------------------------- while it is being answered


@dataclass(frozen=True)
class ThoughtWritten:
    """The next piece of a thought."""

    turn_id: str
    text: str


@dataclass(frozen=True)
class StepDone:
    """The journal or web pages were read."""

    turn_id: str
    step: Step


@dataclass(frozen=True)
class AnswerWritten:
    """The next piece of an answer."""

    turn_id: str
    text: str


@dataclass(frozen=True)
class Answered:
    """The end: every turn, with the answers there are."""

    turns: list[Turn]


Progress = ThoughtWritten | StepDone | AnswerWritten
