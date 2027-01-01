"""Names of devices, and how long security events are kept."""

# system imports
from datetime import UTC, date, datetime

# third-party imports
import pytest

# local imports
from app.domain.security import describe_device, expired_month

_MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"


@pytest.mark.parametrize(
    ("user_agent", "device"),
    [
        (f"{_MAC} Chrome/140.0 Safari/537.36", "Chrome, macOS"),
        (f"{_MAC} Chrome/140.0 Safari/537.36 Edg/140.0", "Edge, macOS"),
        (f"{_MAC} Version/19.0 Safari/605.1", "Safari, macOS"),
        (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) Safari/604.1",
            "Safari, iPhone",
        ),
        ("Mozilla/5.0 (Linux; Android 16) Chrome/140.0 Mobile", "Chrome, Android"),
        ("curl/8.0 <script>", None),
        ("", None),
    ],
)
def test_devices_are_named(user_agent: str, device: str | None) -> None:
    assert describe_device(user_agent) == device


def test_nothing_is_kept_for_more_than_12_months() -> None:
    assert expired_month(datetime(2028, 2, 29, tzinfo=UTC)) == date(2027, 2, 1)
