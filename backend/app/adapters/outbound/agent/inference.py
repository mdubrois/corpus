"""The model of the investigations, asked through OpenRouter.

Dotty has its own provider, but it neither asks for the thinking of the model nor keeps
the web pages it cites, and the user must see both."""

# system imports
import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Any, Literal

# third-party imports
import httpx
from dotty import InferenceReply, InferenceRequest, ModelRef, ToolCall
from dotty.adapters.outbound.openrouter import parse_usage, request_body
from dotty.domain.errors import ProviderError
from dotty.domain.usage import TokenUsage

# local imports
from app.adapters.outbound.agent.images import DocumentImages
from app.adapters.outbound.agent.openrouter import REFUSALS
from app.adapters.outbound.constants import (
    OPENROUTER_CHAT_URL,
    OPENROUTER_CONNECT_TIMEOUT_SECONDS,
    OPENROUTER_CONTEXT_WINDOW,
    OPENROUTER_READ_TIMEOUT_SECONDS,
    OPENROUTER_RETRY_DELAY_SECONDS,
    WEB_PAGE,
)
from app.application.ai import AiAccess
from app.domain.ai import Tokens
from app.domain.errors import NotAllowed

_TIMEOUT = httpx.Timeout(
    OPENROUTER_CONNECT_TIMEOUT_SECONDS, read=OPENROUTER_READ_TIMEOUT_SECONDS
)

Kind = Literal["thought", "text", "page"]


def progress(kind: Kind, **values: str) -> str:
    """A piece of progress as a line. Dotty relays the text that a model writes: this
    goes the same way, so that thoughts and pages are seen as they come too."""
    return json.dumps({"kind": kind, **values}, ensure_ascii=False) + "\n"


class ThinkingModel:
    """An ``InferenceProvider`` of Dotty."""

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        images: DocumentImages | None = None,
        access: AiAccess | None = None,
    ) -> None:
        """``access`` counts what is used, and stops at the limit of the user."""
        self._transport = transport
        self._images = images
        self._access = access

    async def complete(
        self, request: InferenceRequest, on_text: Callable[[str], None]
    ) -> InferenceReply:
        for attempt in range(request.max_retries + 1):
            reply = _Reply(on_text)
            try:
                if self._access:
                    self._access.check()
                try:
                    await self._stream(request, reply)
                finally:
                    await self._record(reply, request.model)
                return reply.whole(request.model)
            except NotAllowed as error:
                raise ProviderError(error.code) from None
            except (_Busy, httpx.TransportError):
                # Once something was written, trying again would write it twice.
                if reply.started or attempt == request.max_retries:
                    break
                await asyncio.sleep(OPENROUTER_RETRY_DELAY_SECONDS * 2**attempt)
        raise ProviderError("the model did not answer")

    async def context_window(self, request: ModelRef) -> int | None:
        return OPENROUTER_CONTEXT_WINDOW

    async def _stream(self, request: InferenceRequest, reply: "_Reply") -> None:
        body = _body(request)
        if self._images:
            await self._images.attach(body["messages"])
        async with (
            httpx.AsyncClient(
                base_url=OPENROUTER_CHAT_URL,
                headers={"Authorization": f"Bearer {request.api_key}"},
                timeout=_TIMEOUT,
                transport=self._transport,
            ) as client,
            client.stream("POST", "/chat/completions", json=body) as response,
        ):
            self._check(response.status_code)
            async for chunk in _chunks(response):
                if error := chunk.get("error"):
                    code = error.get("code") if isinstance(error, dict) else None
                    self._check(code if isinstance(code, int) else 400)
                reply.add(chunk)

    def _check(self, status: int) -> None:
        """Status only: the text of the error could quote the conversation."""
        if status == 429 or status >= 500:
            raise _Busy
        if self._access and (code := REFUSALS.get(status)):
            raise self._access.refuse(code)
        if status >= 400:
            raise ProviderError(f"OpenRouter answered {status}")

    async def _record(self, reply: "_Reply", model: str) -> None:
        usage = parse_usage(reply.usage, model)
        if self._access and usage:
            tokens = Tokens(usage.input_tokens, usage.output_tokens)
            await self._access.record(tokens, usage.cost)


class _Busy(Exception):
    """The same request may succeed later."""


async def _chunks(response: httpx.Response) -> AsyncIterator[dict[str, Any]]:
    async for line in response.aiter_lines():
        data = line.removeprefix("data:").strip()
        if not line.startswith("data:") or data == "[DONE]":
            continue
        try:
            yield json.loads(data)
        except ValueError:
            raise ProviderError("OpenRouter sent something unreadable") from None


def _body(request: InferenceRequest) -> dict[str, Any]:
    body = request_body(request)
    for message in body["messages"]:
        if details := message.pop("reasoning_details", None):
            theirs = [item for item in details if item["type"] != WEB_PAGE]
            if theirs:
                message["reasoning_details"] = theirs
    return {**body, "reasoning": {"enabled": True}}


class _Reply:
    """Puts the parts of a streamed reply together."""

    def __init__(self, on_text: Callable[[str], None]) -> None:
        self._tell = on_text
        self._text = ""
        self._details: list[dict[str, Any]] = []
        self._pages: dict[str, dict[str, Any]] = {}
        self._calls: dict[int, dict[str, str]] = {}
        self._finish_reason: str | None = None
        self.usage: dict[str, Any] | None = None
        self.started = False

    def add(self, chunk: dict[str, Any]) -> None:
        self.usage = chunk.get("usage") or self.usage
        for choice in (chunk.get("choices") or [])[:1]:
            delta = choice.get("delta") or choice.get("message") or {}
            self._finish_reason = choice.get("finish_reason") or self._finish_reason
            for detail in delta.get("reasoning_details") or []:
                self._add_detail(detail)
            for part in delta.get("tool_calls") or []:
                self._add_call(part)
            for note in delta.get("annotations") or []:
                self._add_page(note.get("url_citation") or {})
            if text := delta.get("content"):
                self.started = True
                self._text += text
                self._tell(progress("text", text=text))

    def _add_detail(self, part: dict[str, Any]) -> None:
        """The pieces of one detail make one again: it must be sent back as it was."""
        self.started = True
        last = self._details[-1] if self._details else None
        same = ("type", "index")
        if last and all(last.get(key) == part.get(key) for key in same):
            for key, value in part.items():
                if key in {"text", "summary", "data"} and value:
                    last[key] = (last.get(key) or "") + value
                elif value is not None:
                    last[key] = value
        else:
            self._details.append(dict(part))
        if text := thought(part):
            self._tell(progress("thought", text=text))

    def _add_call(self, part: dict[str, Any]) -> None:
        self.started = True
        number, function = part.get("index", 0), part.get("function") or {}
        call = self._calls.setdefault(number, {"id": "", "name": "", "arguments": ""})
        call["id"] = part.get("id") or call["id"]
        call["name"] = function.get("name") or call["name"]
        call["arguments"] += function.get("arguments") or ""

    def _add_page(self, citation: dict[str, Any]) -> None:
        url = str(citation.get("url") or "")
        if not url.startswith(("https://", "http://")) or url in self._pages:
            return
        page = {"url": url, "title": str(citation.get("title") or url)}
        self._pages[url] = {"type": WEB_PAGE, **page}
        self._tell(progress("page", **page))

    def whole(self, model: str) -> InferenceReply:
        if self._finish_reason is None:
            raise _Busy  # cut before the end
        return InferenceReply(
            text=self._text,
            tool_calls=tuple(
                ToolCall(
                    id=call["id"] or f"call_{number}",
                    name=call["name"],
                    arguments=call["arguments"] or "{}",
                )
                for number, call in sorted(self._calls.items())
            ),
            reasoning_details=[*self._details, *self._pages.values()] or None,
            finish_reason=self._finish_reason,
            usage=parse_usage(self.usage, model)
            or TokenUsage(input_tokens=0, output_tokens=0, model=model, estimated=True),
        )


def thought(detail: dict[str, Any]) -> str:
    """The readable part of a reasoning detail. Encrypted ones have none."""
    return str(detail.get("text") or detail.get("summary") or "")
