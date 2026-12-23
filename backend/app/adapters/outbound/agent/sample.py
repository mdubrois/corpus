"""Fixed answer for local development: nothing leaves the machine, nothing is read."""

# local imports
from app.application.ports.health import AgentRequest
from app.domain.records import Analysis


class SampleHealthAgent:
    """The frontend shows its own translated text for samples, so texts stay empty."""

    async def analyze(self, request: AgentRequest) -> Analysis:
        return Analysis(
            name="",
            date_time=request.now,
            description="",
            findings=[],
            questions=[],
            urgent=False,
            urgent_reason="",
            model="sample",
            is_sample=True,
        )
