"""Table definitions for queries. The schema itself comes from ``migrations/``."""

# third-party imports
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Integer,
    LargeBinary,
    MetaData,
    Table,
    Text,
    Uuid,
)

metadata = MetaData()
_timestamp = DateTime(timezone=True)
_uuid: Uuid[str] = Uuid(as_uuid=False)

accounts = Table(
    "accounts",
    metadata,
    Column("id", _uuid, primary_key=True),
    Column("subject_hash", LargeBinary),
    Column("key_version", Integer),
    Column("sealed", LargeBinary),
    schema="identity",
)
sessions = Table(
    "sessions",
    metadata,
    Column("token_hash", LargeBinary, primary_key=True),
    Column("account_id", _uuid),
    Column("signed_in_at", _timestamp),
    Column("last_seen_at", _timestamp),
    Column("expires_at", _timestamp),
    schema="identity",
)
consents = Table(
    "consents",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("account_id", _uuid),
    Column("purpose", Text),
    Column("granted", Boolean),
    Column("text_version", Text),
    Column("recorded_at", _timestamp),
    schema="identity",
)
export_tickets = Table(
    "export_tickets",
    metadata,
    Column("ticket_hash", LargeBinary, primary_key=True),
    Column("account_id", _uuid),
    Column("expires_at", _timestamp),
    schema="identity",
)
ai_usage = Table(
    "ai_usage",
    metadata,
    Column("account_id", _uuid, primary_key=True),
    Column("month", Date, primary_key=True),
    Column("input_tokens", BigInteger),
    Column("output_tokens", BigInteger),
    schema="identity",
)
security_events = Table(
    "security_events",
    metadata,
    Column("id", _uuid, primary_key=True),
    Column("position", BigInteger),
    Column("account_id", _uuid),
    Column("month", Date),
    Column("once", LargeBinary),
    Column("key_version", Integer),
    Column("sealed", LargeBinary),
    schema="identity",
)
twins = Table(
    "twins",
    metadata,
    Column("id", _uuid, primary_key=True),
    Column("key_version", Integer),
    Column("wrapped_key", LargeBinary),
    schema="health",
)
records = Table(
    "records",
    metadata,
    Column("id", _uuid, primary_key=True),
    Column("twin_id", _uuid),
    Column("blob", LargeBinary),
    schema="health",
)
document_chunks = Table(
    "document_chunks",
    metadata,
    Column("id", _uuid, primary_key=True),
    Column("twin_id", _uuid),
    Column("document_id", _uuid),
    Column("blob", LargeBinary),
    schema="health",
)
trackers = Table(
    "trackers",
    metadata,
    Column("twin_id", _uuid, primary_key=True),
    Column("blob", LargeBinary),
    schema="health",
)
calendars = Table(
    "calendars",
    metadata,
    Column("twin_id", _uuid, primary_key=True),
    Column("blob", LargeBinary),
    schema="health",
)
cooks = Table(  # of Dotty: this code only erases and measures them
    "cooks",
    metadata,
    Column("id", _uuid, primary_key=True),
    Column("owner", Text),
    Column("graph", LargeBinary),
    schema="dotty",
)
cook_contents = [  # what goes with a cook, to measure it
    Table(
        name,
        metadata,
        Column("cook", _uuid),
        Column("data", LargeBinary),
        schema="dotty",
    )
    for name in (
        "records",
        "insertions",
        "logs",
        "messages",
        "large_values",
        "runs",
        "events",
    )
]
rate_limits = Table(
    "rate_limits",
    metadata,
    Column("key", LargeBinary, primary_key=True),
    Column("window_seconds", Integer, primary_key=True),
    Column("window_start", _timestamp, primary_key=True),
    Column("hits", Integer),
    schema="ops",
)
