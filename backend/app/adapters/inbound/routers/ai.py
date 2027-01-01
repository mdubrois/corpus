"""The AI of the signed-in user: their OpenRouter key, its cost and its limit. The key
never goes out. Nothing here is health data, so no consent is needed."""

# third-party imports
from fastapi import APIRouter, Depends, Request, status

# local imports
from app.adapters.inbound.dependencies import (
    SYNC_LIMITS,
    WRITE_LIMITS,
    CallerDep,
    ContainerDep,
    limit_by_account,
    record_event,
)
from app.adapters.inbound.schemas import (
    AiKeyRequest,
    AiLimitRequest,
    AiSettingsResponse,
    AiUsageResponse,
)
from app.domain.security import SecurityEventKind

router = APIRouter(prefix="/ai", tags=["ai"])
_write = Depends(limit_by_account("write", WRITE_LIMITS))


@router.get("", response_model=AiSettingsResponse, status_code=status.HTTP_200_OK)
async def ai_settings(caller: CallerDep) -> object:
    account = caller.account
    return {
        "key_ending": account.ai_key and account.ai_key[-3:],
        "limit": account.ai_limit,
    }


@router.put(
    "/key",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(limit_by_account("ai-key", SYNC_LIMITS))],
)
async def save_ai_key(
    body: AiKeyRequest, request: Request, caller: CallerDep, container: ContainerDep
) -> None:
    """Check a key with OpenRouter, then keep it encrypted."""
    await container.ai.save_key(caller.account, body.api_key.get_secret_value())
    await record_event(
        request, container, SecurityEventKind.AI_KEY_SAVED, caller.account.id
    )


@router.delete("/key", status_code=status.HTTP_204_NO_CONTENT, dependencies=[_write])
async def delete_ai_key(
    request: Request, caller: CallerDep, container: ContainerDep
) -> None:
    """Forget the key. It still works at OpenRouter, until it is deleted there."""
    await container.ai.delete_key(caller.account)
    await record_event(
        request, container, SecurityEventKind.AI_KEY_DELETED, caller.account.id
    )


@router.put("/limit", status_code=status.HTTP_204_NO_CONTENT, dependencies=[_write])
async def save_ai_limit(
    body: AiLimitRequest, caller: CallerDep, container: ContainerDep
) -> None:
    """The most to spend in a month, in the currency of the caller."""
    await container.ai.set_limit(caller.account, body.amount)


@router.get(
    "/usage",
    response_model=AiUsageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_by_account("ai-usage", WRITE_LIMITS))],
)
async def ai_usage(caller: CallerDep, container: ContainerDep) -> object:
    """What the AI used this month."""
    usage = await container.ai.usage(caller.account)
    return {
        "month": usage.month,
        "currency": usage.spent.currency,
        "spent": usage.spent.amount,
        "limit": usage.limit and usage.limit.amount,
        "input_tokens": usage.tokens.input,
        "output_tokens": usage.tokens.output,
    }
