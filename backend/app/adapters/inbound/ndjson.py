"""Answers sent as they are written: one JSON object per line."""

# system imports
from collections.abc import AsyncIterator

# third-party imports
from fastapi import Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

# local imports
from app.adapters.inbound.schemas import AnswerErrorEvent
from app.adapters.inbound.security import log_exception
from app.domain.errors import DomainError


class NdjsonResponse(StreamingResponse):
    media_type = "application/x-ndjson"


async def lines(
    request: Request, events: AsyncIterator[BaseModel]
) -> AsyncIterator[str]:
    """The status is already sent when a failure happens here: it is told in a line."""
    try:
        async for event in events:
            yield event.model_dump_json() + "\n"
    except DomainError as error:
        yield AnswerErrorEvent(code=error.code).model_dump_json() + "\n"
    except Exception as error:
        log_exception(request, error)
        yield AnswerErrorEvent(code="internal_error").model_dump_json() + "\n"
