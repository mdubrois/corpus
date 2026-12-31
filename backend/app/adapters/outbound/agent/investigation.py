"""Investigations cooked by Dotty: one cook graph each, that grows with the discussion.

The first answer comes from ``app/graph/investigation.json``. Each other turn is one
more ``agent-loop``, that takes the ``messages`` of the turn it follows. Only what has
no answer cooks: the answers already given come from the cache of the cook graph, and
never change. Everything Dotty writes is in Postgres (schema ``dotty``), encrypted with
the data key of the twin.
"""

# system imports
import asyncio
import base64
import json
import logging
import os
import re
import sys
from collections.abc import AsyncIterator, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import UUID

# third-party imports
from dotty import (
    AesGcmCipher,
    CookChangedError,
    CookGraph,
    CookLockedError,
    DottyError,
    Engine,
    InferenceProvider,
    Message,
    NotFoundError,
    load_graph,
)
from dotty.application.graph import NodeHandle
from dotty.postgres import PostgresStore
from pydantic import BaseModel, ValidationError

from app.adapters.outbound.agent.images import DocumentImages
from app.adapters.outbound.agent.inference import ThinkingModel, thought
from app.adapters.outbound.agent.openrouter import CurrentAccess

# local imports
from app.adapters.outbound.constants import (
    INVESTIGATION_TIMEOUT_SECONDS,
    WEB_PAGE,
)
from app.adapters.outbound.encryption import MasterKeys
from app.adapters.outbound.health_repository import RecordStore, open_twin_key
from app.application.ai import AiAccess
from app.application.ports.files import DocumentPictures
from app.domain.account import Language
from app.domain.errors import NotFound, Unavailable
from app.domain.investigation import (
    FIRST_TURN,
    Answered,
    AnswerWritten,
    Option,
    Progress,
    Source,
    Step,
    StepDone,
    Summary,
    ThoughtWritten,
    Turn,
)

logger = logging.getLogger(__name__)

_BACKEND = Path(__file__).parents[4]
_GRAPH = _BACKEND / "app" / "graph" / "investigation.json"
_NOTE_GRAPH = _BACKEND / "app" / "graph" / "note.json"
_NOTE = "note_"
"""Start of the name of the nodes that sum up a branch."""
_EXPLORE = """\
Look into this option: {name}

Go further than your first answer: read what else in the journal could support it or \
rule it out. Then say what it is, what goes for and against it, what a doctor could \
check, and which questions to ask at the appointment."""
_MERGE = """\
The person set aside another branch of this discussion, about: {name}

They no longer find it relevant. Do not rely on it, and do not bring it up again \
unless signs need prompt medical attention. In a few sentences, say what this changes \
for what you discuss here, and what is still worth looking into."""


class _FirstAnswer(BaseModel):
    """``response_schema`` of the first turn."""

    summary: str
    options: list[Option]
    urgent: bool
    urgent_reason: str


class _NoteAnswer(BaseModel):
    """``response_schema`` of the note graph."""

    title: str
    note: str


class _Environment:
    """The only variables that a cook can read, for one twin. The process has others,
    which neither the graph nor the MCP server may see."""

    def __init__(self, values: Mapping[str, str]) -> None:
        self._values = values

    def get(self, name: str) -> str | None:
        return self._values.get(name)


class DottyInvestigator:
    def __init__(
        self,
        *,
        access: CurrentAccess,
        model: str,
        database_url: str,
        store: RecordStore,
        master_keys: MasterKeys,
        pictures: DocumentPictures,
        timeout_seconds: float = INVESTIGATION_TIMEOUT_SECONDS,
        inference: InferenceProvider | None = None,
    ) -> None:
        """Cook graphs and records are in the same database, which the MCP server also
        reads by itself: records in memory cannot be investigated.

        ``timeout_seconds`` leaves time to save within the 300 s that the Vercel
        function may run. ``inference`` replaces the model in tests."""
        self._access = access
        self._model = model
        self._database_url = database_url
        self._store = store
        self._master_keys = master_keys
        self._timeout = timeout_seconds
        self._pictures = pictures
        self._inference = inference
        self._cooks = PostgresStore(database_url)

    @property
    def model(self) -> str:
        return self._model

    async def create(
        self, twin_id: str, entry_id: str, question: str, language: Language
    ) -> str:
        key = await self._key(twin_id)
        with _dotty_errors():
            cook_graph = await asyncio.to_thread(
                self._engine(twin_id, key, self._access()).prepare,
                _GRAPH,
                inputs={
                    "entry_id": entry_id,
                    "question": question,
                    "language": language.value,
                },
                context_options={"model": self._model},
                data_collection="deny",
                cipher=AesGcmCipher(key),
                owner=twin_id,
            )
        return cook_graph.uid

    async def delete(self, twin_id: str, investigation_id: str) -> None:
        engine = Engine(store=self._cooks)
        with _dotty_errors():
            await asyncio.to_thread(engine.delete_cook, investigation_id, owner=twin_id)

    async def answer(
        self, twin_id: str, investigation_id: str, turns: list[Turn]
    ) -> AsyncIterator[Progress | Answered]:
        engine, cook_graph, access = await self._open(twin_id, investigation_id)
        prompts = _add_missing(cook_graph, turns)
        deadline = asyncio.get_running_loop().time() + self._timeout
        outputs: dict[str, Any] = {}
        async for event in self._cook(
            engine, cook_graph, prompts, (), deadline, outputs
        ):
            yield event
        if FIRST_TURN in outputs and _read_first(outputs[FIRST_TURN]) is None:
            # An answer that cannot be read would come back from the cache for ever.
            again = (FIRST_TURN,)
            async for event in self._cook(
                engine, cook_graph, prompts, again, deadline, outputs
            ):
                yield event
        yield Answered([_with_answer(turn, outputs) for turn in turns])
        if access.refusal:  # Dotty kept it: only the user can solve it
            raise access.refusal

    async def summarize(
        self, twin_id: str, investigation_id: str, turns: list[Turn], turn_id: str
    ) -> Summary:
        engine, cook_graph, access = await self._open(twin_id, investigation_id)
        prompts = _add_missing(cook_graph, turns)
        name = _add_note(cook_graph, turn_id)
        deadline = asyncio.get_running_loop().time() + self._timeout
        outputs: dict[str, Any] = {}
        # An answer that cannot be read would come back from the cache for ever.
        for recook in ((), (name,)):
            async for _ in self._cook(
                engine, cook_graph, prompts, recook, deadline, outputs, name
            ):
                pass
            if found := _read_note(outputs.get(name)):
                return found
            if access.refusal:
                raise access.refusal
            if name not in outputs:
                break
        raise Unavailable("agent_unavailable")

    # ------------------------------------------------------------ cooking

    async def _key(self, twin_id: str) -> bytes:
        key = await open_twin_key(self._store, self._master_keys, twin_id)
        if key is None:
            raise NotFound("not_found")
        return key

    def _engine(self, twin_id: str, key: bytes, access: AiAccess) -> Engine:
        """An engine for one twin: its MCP server can only read this one."""
        # Next to this interpreter, so that "python" in the graph is this one: its full
        # path would change the cache keys when the app moves.
        path = [str(Path(sys.executable).parent), os.environ.get("PATH", "")]
        values = {
            name: os.environ[name]
            for name in ("HOME", "LANG", "TMPDIR")
            if name in os.environ
        }
        values |= {
            "PATH": os.pathsep.join(path),
            "PYTHONPATH": os.pathsep.join([str(_BACKEND), *filter(None, sys.path)]),
            "OPENROUTER_API_KEY": access.key,
            "CORPUS_TWIN_ID": twin_id,
            "CORPUS_TWIN_KEY": base64.b64encode(key).decode(),
            "CORPUS_DATABASE_URL": self._database_url,
        }
        images = DocumentImages(self._pictures, twin_id)
        model = self._inference or ThinkingModel(images=images, access=access)
        return Engine(
            store=self._cooks,
            environment=_Environment(values),
            inference={"openrouter": model},
        )

    async def _open(
        self, twin_id: str, investigation_id: str
    ) -> tuple[Engine, CookGraph, AiAccess]:
        access, key = self._access(), await self._key(twin_id)
        engine = self._engine(twin_id, key, access)
        try:
            cook = UUID(investigation_id)  # a text could also be the path of a file
        except ValueError:
            raise NotFound("not_found") from None
        with _dotty_errors():
            cook_graph = await asyncio.to_thread(
                engine.open, cook, cipher=AesGcmCipher(key), owner=twin_id
            )
        return engine, cook_graph, access

    async def _cook(
        self,
        engine: Engine,
        cook_graph: CookGraph,
        prompts: Mapping[str, str],
        recook: Iterable[str],
        deadline: float,
        outputs: dict[str, Any],
        target: str | None = None,
    ) -> AsyncIterator[Progress]:
        """Cook what is not cooked yet, and put every answer there is in ``outputs``,
        even when ``deadline`` stops the others. With a ``target``, only that node and
        what it needs."""
        with _dotty_errors():
            run = await engine.start(
                cook_graph, inputs=prompts, recook=recook, target=target
            )
        loop, stops = asyncio.get_running_loop(), set[asyncio.Task[None]]()

        def stop() -> None:
            stops.add(loop.create_task(run.cancel()))

        def too_long() -> None:
            logger.warning("investigation stopped: too long")
            stop()

        timer, reader = loop.call_at(deadline, too_long), _ProgressReader()
        try:
            async for event in run.events():
                if event.type == "node_chunk" and hasattr(event, "value"):
                    for found in reader.read(event.node_path, event.value):
                        yield found
            result = await run.result()
        finally:
            timer.cancel()
            if not run.done:  # nobody listens any more: do not pay for the rest
                stop()
                await asyncio.shield(asyncio.gather(*stops))
        if result.errors:
            # Names of nodes only: an error could quote the journal.
            logger.error("investigation failed at %s", ", ".join(result.errors))
        outputs.update(result.outputs)


@contextmanager
def _dotty_errors() -> Iterator[None]:
    """Turn the errors of Dotty into ours, without their text: it may quote data."""
    try:
        yield
    except NotFoundError:
        raise NotFound("not_found") from None
    except (CookLockedError, CookChangedError):
        raise Unavailable("agent_busy") from None
    except DottyError as error:
        logger.error("investigation failed: %s", type(error).__name__)
        raise Unavailable("agent_unavailable") from None


# ---------------------------------------------------------------- progress


class _ProgressReader:
    """Turns what ``ThinkingModel`` tells into progress of the turns."""

    def __init__(self) -> None:
        self._pending: dict[str, str] = {}

    def read(self, node_path: str, text: str) -> Iterator[Progress]:
        turn_id = re.split(r"\W", node_path, maxsplit=1)[0]
        if turn_id.startswith(_NOTE):  # a note is shown once it is whole
            return
        *lines, rest = (self._pending.get(node_path, "") + text).split("\n")
        self._pending[node_path] = rest  # not whole yet
        for line in lines:
            match json.loads(line):
                case {"kind": "thought", "text": str(written)}:
                    yield ThoughtWritten(turn_id, written)
                # The first answer is JSON: it is shown once it is whole.
                case {"kind": "text", "text": str(written)} if turn_id != FIRST_TURN:
                    yield AnswerWritten(turn_id, written)
                case {"kind": "page", "url": str(url), "title": str(title)}:
                    page = Source(name=title, url=url)
                    yield StepDone(turn_id, Step("search", sources=[page]))


# ---------------------------------------------------------------- turns


def _add_missing(cook_graph: CookGraph, turns: list[Turn]) -> dict[str, str]:
    """Add the turns that are not in the graph yet. Returns the questions of all.

    A question goes through an input of the graph: written in the node, a "${...}" in it
    would be replaced by a variable."""
    graph = cook_graph.graph
    known = {node.name for node in cook_graph.spec.nodes}
    if any(turn.parent_id and turn.id not in known for turn in turns):
        tools = _up_to_date(cook_graph, "journal_tools")
        instructions = _up_to_date(cook_graph, "instructions")
    prompts = {}
    for turn in turns:
        if turn.parent_id is None:
            continue
        prompts[f"{turn.id}_prompt"] = _prompt(turn, turns)
        if turn.id in known:
            continue
        graph.add(
            "builtin:agent-loop",
            name=turn.id,
            inputs={
                "model": "${CONTEXT_OPTIONS.model}",
                "data_collection": "deny",
                "max_steps": 20,
            },
        )
        node = graph.node(turn.id)
        parent = graph.node(turn.parent_id)
        graph.connect(parent.outputs.messages, node.inputs.messages)
        graph.connect(tools.outputs.tools, node.inputs.tools)
        # They replace those that the messages start with.
        graph.connect(instructions.outputs.text, node.inputs.system)
        graph.connect(graph.inputs.web_search, node.inputs.web_search)
        graph.connect(graph.add_input(f"{turn.id}_prompt", str), node.inputs.prompt)
        graph.connect(node.outputs.text, graph.add_output(turn.id, str))
        graph.connect(
            node.outputs.messages,
            graph.add_output(f"{turn.id}_messages", "list[message]"),
        )
    return prompts


def _up_to_date(cook_graph: CookGraph, name: str) -> NodeHandle:
    """The node of the design as it is today, for new turns.

    A cook graph keeps the design it started with. If that node changed since, today's
    is added next to it: changing the old one would cook every answer again."""
    design = load_graph(_GRAPH)[0].node(name).spec
    graph = cook_graph.graph
    versions = [
        node for node in graph.nodes if re.fullmatch(rf"{name}(_\d+)?", node.name)
    ]
    for node in versions:
        if node.spec.inputs == design.inputs:
            return node
    return graph.add(
        design.type,
        name=f"{name}_{len(versions) + 1}",
        inputs=design.inputs,
        description=design.description,
        type_version=design.type_version,
    )


def _add_note(cook_graph: CookGraph, turn_id: str) -> str:
    """Nest the note graph after a turn, if it is not there yet. Returns the node."""
    name = f"{_NOTE}{turn_id}"
    if name in {node.name for node in cook_graph.spec.nodes}:
        return name
    graph = cook_graph.graph
    graph.add(load_graph(_NOTE_GRAPH)[0], name=name)
    node = graph.node(name)
    graph.connect(graph.node(turn_id).outputs.messages, node.inputs.messages)
    # Those of the turn: its messages may call tools that older ones did not have.
    [tools] = [
        edge.source.split(".")[0]
        for edge in cook_graph.spec.edges
        if edge.target == f"{turn_id}.inputs.tools"
    ]
    graph.connect(graph.node(tools).outputs.tools, node.inputs.tools)
    graph.connect(node.outputs.note, graph.add_output(name, str))
    return name


def _read_note(text: str | None) -> Summary | None:
    """None if there is no note of the form that was asked."""
    if text is None:
        return None
    try:
        found = _NoteAnswer.model_validate_json(text)
    except ValidationError:
        logger.error("investigation gave an invalid note")
        return None
    return Summary(found.title, found.note)


def _prompt(turn: Turn, turns: list[Turn]) -> str:
    """What the model is asked. It must stay the same for a turn: it is part of its
    cache key."""
    if turn.option:
        return _EXPLORE.format(name=turn.option)
    for merged in turns:
        if merged.id == turn.merged_id:
            return _MERGE.format(name=merged.option or merged.question)
    return turn.question


def _with_answer(turn: Turn, outputs: Mapping[str, Any]) -> Turn:
    text, messages = outputs.get(turn.id), outputs.get(f"{turn.id}_messages")
    if not text or messages is None:
        return turn
    steps = read_steps(messages)
    if turn.id != FIRST_TURN:
        return replace(turn, answer=text, steps=steps)
    first = _read_first(text)
    if first is None:
        return turn
    # Evidence: only the ids that the tools really gave.
    known = {source.id for step in steps for source in step.sources if source.id}
    options = [
        replace(option, evidence=[i for i in option.evidence if i in known])
        for option in first.options
    ]
    return replace(
        turn,
        answer=first.summary,
        steps=steps,
        options=options,
        urgent=first.urgent,
        urgent_reason=first.urgent_reason,
    )


def _read_first(text: str) -> _FirstAnswer | None:
    """None if the answer does not have the form that was asked."""
    try:
        return _FirstAnswer.model_validate_json(text)
    except ValidationError:
        logger.error("investigation gave an invalid answer")
        return None


# ---------------------------------------------------------------- reasoning


def read_steps(messages: Iterable[Message]) -> list[Step]:
    """The reasoning of the last turn of a conversation, in order."""
    turn = list(messages)
    asked = [n for n, message in enumerate(turn) if message.role == "user"]
    turn = turn[asked[-1] + 1 :] if asked else turn
    results = {m.tool_call_id: m.content for m in turn if m.role == "tool"}
    steps: list[Step] = []
    for message in turn:
        if message.role != "assistant":
            continue
        details = message.reasoning_details or []
        written = [thought(detail) for detail in details]
        if message.tool_calls:  # said on the way, before the answer
            written.append(message.content)
        if text := "\n\n".join(part.strip() for part in written if part.strip()):
            steps.append(Step("thought", text))
        pages = [
            Source(name=detail["title"], url=detail["url"])
            for detail in details
            if detail["type"] == WEB_PAGE
        ]
        if pages:
            steps.append(Step("search", sources=pages))
        for call in message.tool_calls:
            sources = _sources(call.arguments, results.get(call.id, ""))
            steps.append(Step("read", tool=call.name, sources=sources))
    return steps


def _sources(arguments: str, result: str) -> list[Source]:
    """What a tool of the MCP server gave. Nothing if it failed."""
    try:
        asked, given = json.loads(arguments), json.loads(result)
    except ValueError:
        return []
    if isinstance(given, dict):
        given = given.get("items", given.get("result", [given]))
    found = []
    for item in given if isinstance(given, list) else []:
        if not isinstance(item, dict):
            continue
        # A document that is read comes without its id: it is in what was asked.
        record_id = item.get("id") or asked.get("document_id")
        name = item.get("name") or item.get("metric")
        if name:
            found.append(Source(name=str(name), id=record_id))
    return found
