"""What is sent to the model, and how its references are mapped back."""

# system imports
from datetime import timedelta

# local imports
from app.adapters.outbound.agent.claude import build_prompt
from app.adapters.outbound.encryption import MasterKeys
from app.adapters.outbound.health_repository import EncryptedHealthRepository
from app.adapters.outbound.memory.stores import InMemoryRecordStore
from app.adapters.outbound.system import SystemSecrets
from app.application.ports.health import AgentRequest
from app.application.twin import TwinService
from app.domain.records import (
    Analysis,
    Appointment,
    BodyPin,
    BodyZone,
    Condition,
    Finding,
    Note,
    Symptom,
    UserEntry,
)
from tests.support import T0, FakeClock


class RecordingAgent:
    def __init__(self) -> None:
        self.prompt = ""

    async def analyze(self, request: AgentRequest) -> Analysis:
        self.prompt = build_prompt(request)
        finding = Finding("Titre", "Texte", "Incertain", evidence=["e1", "e2", "e99"])
        return Analysis(
            name="Titre",
            date_time=request.now,
            description="Résumé",
            findings=[finding],
            questions=[],
            urgent=False,
            urgent_reason="",
            model="m",
            is_sample=False,
        )


async def test_agent_gets_no_identifier_and_evidence_maps_to_records() -> None:
    agent = RecordingAgent()
    health = EncryptedHealthRepository(
        InMemoryRecordStore(), MasterKeys({1: b"a" * 32})
    )
    secrets = SystemSecrets(session_secret="s", identity_index_key="i")
    service = TwinService(
        health=health,
        medications=[],
        agent=lambda: agent,
        clock=FakeClock(),
        secrets=secrets,
    )
    await health.create_twin("twin-id")

    async def add(data: UserEntry) -> str:
        return (await service.add_record("twin-id", data)).id

    long_ago = (T0 - timedelta(days=400)).date()
    ongoing = await add(Condition(name="Tendinite", start_date=long_ago))
    await add(Condition(name="Grippe", start_date=long_ago, end_date=long_ago))
    await add(Appointment(name="Dr Martin", date_time=T0))
    pin = BodyPin((0.123456, 0.5, 0.06), (0.0, 0.0, 1.0))
    symptom = await add(
        Symptom(
            name="Gêne",
            date_time=T0,
            zone=BodyZone.LEFT_KNEE,
            severity=3,
            pin=pin,
            condition_ids=[ongoing],
        )
    )
    earlier = T0 - timedelta(days=1)
    await add(Note(name="Fatigue", date_time=earlier, zone=BodyZone.FRONTAL, pin=pin))
    result = await service.analyze("twin-id", "fr")

    assert "Fatigue" in agent.prompt
    assert "Tendinite" in agent.prompt  # old, but still going on
    assert "Grippe" not in agent.prompt
    assert "Dr Martin" not in agent.prompt  # appointments are not sent
    assert "twin-id" not in agent.prompt
    assert ongoing not in agent.prompt
    assert symptom not in agent.prompt
    assert '"condition_ids": ["e1"]' in agent.prompt  # links use the short references
    assert "left_knee" in agent.prompt
    assert '"zone": "frontal"' in agent.prompt
    assert "0.123456" not in agent.prompt  # 3D coordinates stay out
    assert T0.isoformat() not in agent.prompt  # dates without the time
    analysis = result.data
    assert isinstance(analysis, Analysis)
    assert result.created_by == "agent"
    assert analysis.findings[0].evidence == [ongoing, symptom]  # "e99" is dropped
    assert (analysis.condition_id, analysis.symptom_ids) == (ongoing, [symptom])
