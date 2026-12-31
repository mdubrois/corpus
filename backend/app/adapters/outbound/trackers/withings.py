"""Withings, read with an access that the user gives there.

An account can hold several people, and the access is for the one chosen when giving it.
Measurements that Withings cannot tell whose they are never leave this module: only how
many there were. Neither do the ids of the devices, nor the raw answers.
"""

# system imports
import hashlib
import hmac
import logging
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from time import monotonic
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# third-party imports
import httpx

# local imports
from app.adapters.outbound.constants import (
    WITHINGS_API_URL,
    WITHINGS_AUTHORIZE_URL,
    WITHINGS_MAX_PAGES,
    WITHINGS_SCOPE,
    WITHINGS_SOURCE_ID,
    WITHINGS_SYNC_SECONDS,
    WITHINGS_TIMEOUT_SECONDS,
)
from app.application.ports.trackers import TrackerAccess, TrackerAttempt
from app.domain.errors import InvalidState, Unavailable
from app.domain.records import METRIC_BOUNDS, Metric, Reading
from app.domain.tracker import TrackerData, Weighing

logger = logging.getLogger(__name__)

_METRICS = {
    1: Metric.WEIGHT,
    5: Metric.FAT_FREE_MASS,
    6: Metric.FAT_RATIO,
    8: Metric.FAT_MASS,
    9: Metric.DIASTOLIC_PRESSURE,
    10: Metric.SYSTOLIC_PRESSURE,
    11: Metric.PULSE,
    12: Metric.BODY_TEMPERATURE,  # a room, in some scales: the bounds leave it out
    71: Metric.BODY_TEMPERATURE,
    73: Metric.SKIN_TEMPERATURE,
    76: Metric.MUSCLE_MASS,
    77: Metric.BODY_WATER,
    88: Metric.BONE_MASS,
    91: Metric.PULSE_WAVE_VELOCITY,
    155: Metric.VASCULAR_AGE,
    167: Metric.NERVE_HEALTH_SCORE,  # devices sold in Europe
    168: Metric.EXTRACELLULAR_WATER,
    169: Metric.INTRACELLULAR_WATER,
    170: Metric.VISCERAL_FAT,
    196: Metric.NERVE_RESPONSE_SCORE,  # devices sold in the USA
    226: Metric.BASAL_METABOLIC_RATE,
    227: Metric.METABOLIC_AGE,
    229: Metric.SKIN_CONDUCTANCE,
}
"""Types of measure, from the reference of Withings."""
_WEIGHT_TYPE = 1
_AMBIGUOUS = 1
"""Value of ``attrib``: "may belong to other users as well as this one"."""
_REAL = 1
"""Value of ``category``: measured, and not an objective."""
_OK = 0
_REFUSED = {100, 101, 102, 200, 214, 401}
_INVALID = 503
"""What the token endpoint answers to a code or a token that no longer works."""
_BUSY = 601


class _Refused(Exception):
    """Withings does not accept the code or the token."""


class WithingsTracker:
    id = WITHINGS_SOURCE_ID
    is_shared = True

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._transport = transport

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=WITHINGS_API_URL,
            timeout=WITHINGS_TIMEOUT_SECONDS,
            transport=self._transport,
        )

    # ------------------------------------------------------------ access

    def authorization_url(self, attempt: TrackerAttempt) -> str:
        query = {
            "response_type": "code",
            "client_id": self._client_id,
            "scope": WITHINGS_SCOPE,
            "redirect_uri": self._redirect_uri,
            "state": attempt.state,
        }
        return f"{WITHINGS_AUTHORIZE_URL}?{urlencode(query)}"

    async def exchange(self, code: str, code_verifier: str) -> TrackerAccess:
        """Withings has no PKCE: the verifier is not used."""
        try:
            return await self._token(
                grant_type="authorization_code",
                code=code,
                redirect_uri=self._redirect_uri,
            )
        except _Refused:
            raise InvalidState("withings_connection_failed") from None

    async def renew(self, refresh_token: str) -> TrackerAccess:
        try:
            return await self._token(
                grant_type="refresh_token", refresh_token=refresh_token
            )
        except _Refused:
            raise InvalidState("withings_access_expired") from None

    async def _token(self, **grant: str) -> TrackerAccess:
        async with self._http() as client:
            body = await _call(
                client,
                "/v2/oauth2",
                {
                    "action": "requesttoken",
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    **grant,
                },
                refusals=_REFUSED | {_INVALID},
            )
        try:
            return TrackerAccess(
                user_id=str(body["userid"]),
                access_token=str(body["access_token"]),
                refresh_token=str(body["refresh_token"]),
            )
        except KeyError:
            raise Unavailable("withings_unavailable") from None

    async def revoke(self, user_id: str, refresh_token: str) -> None:
        """Signed with a single-use number, as Withings requires for this request."""
        try:
            async with self._http() as client:
                now = int(datetime.now(UTC).timestamp())
                answer = await _call(
                    client,
                    "/v2/signature",
                    self._signed("getnonce", "timestamp", str(now)),
                )
                signed = self._signed("revoke", "nonce", str(answer["nonce"]))
                await _call(client, "/v2/oauth2", {**signed, "userid": user_id})
        except (KeyError, Unavailable, _Refused):
            logger.warning("withings revocation failed")

    def _signed(self, action: str, name: str, value: str) -> dict[str, str]:
        text = ",".join((action, self._client_id, value))
        signature = hmac.new(
            self._client_secret.encode(), text.encode(), hashlib.sha256
        ).hexdigest()
        return {
            "action": action,
            "client_id": self._client_id,
            name: value,
            "signature": signature,
        }

    # ------------------------------------------------------------ measurements

    async def last_weighing(self, access_token: str, oldest: date) -> Weighing | None:
        found = await self._readings(access_token, oldest, None, [_WEIGHT_TYPE])
        weighings = [
            Weighing(reading.date_time, reading.values[Metric.WEIGHT])
            for reading in found.readings
        ]
        return max(weighings, key=lambda item: item.date_time, default=None)

    async def read(
        self, access_token: str, oldest: date, updated_since: datetime | None
    ) -> TrackerData:
        return await self._readings(access_token, oldest, updated_since, list(_METRICS))

    async def _readings(
        self,
        access_token: str,
        oldest: date,
        updated_since: datetime | None,
        types: list[int],
    ) -> TrackerData:
        start = datetime.combine(oldest, time.min, UTC)
        period = (
            {"lastupdate": _seconds(updated_since)}
            if updated_since
            else {
                "startdate": _seconds(start),
                "enddate": _seconds(datetime.now(UTC) + timedelta(days=1)),
            }
        )
        form = {
            "action": "getmeas",
            "meastypes": ",".join(map(str, types)),
            "category": str(_REAL),
            **period,
        }
        deadline = monotonic() + WITHINGS_SYNC_SECONDS
        groups: list[tuple[dict[str, Any], str]] = []
        async with self._http() as client:
            client.headers["Authorization"] = f"Bearer {access_token}"
            for _ in range(WITHINGS_MAX_PAGES):
                if monotonic() > deadline:
                    raise Unavailable("withings_unavailable")
                try:
                    body = await _call(client, "/measure", form)
                except _Refused:
                    raise InvalidState("withings_access_expired") from None
                zone = str(body.get("timezone") or "")
                groups += [(group, zone) for group in body.get("measuregrps") or []]
                if not body.get("more"):
                    break
                form["offset"] = str(body.get("offset"))
            else:
                logger.error("withings has too many measurements")
                raise Unavailable("withings_unavailable")
        try:
            return _to_data(groups, start)
        except (ArithmeticError, KeyError, TypeError, ValueError):
            logger.error("withings sent an unexpected measurement")
            raise Unavailable("withings_unavailable") from None


def _seconds(moment: datetime) -> str:
    return str(int(moment.timestamp()))


def _to_data(groups: list[tuple[dict[str, Any], str]], start: datetime) -> TrackerData:
    """Readings since ``start``. Asking for changes can also give older ones."""
    readings = []
    skipped = 0
    for group, zone in groups:
        moment = datetime.fromtimestamp(int(group["date"]), UTC)
        if moment < start or group.get("category", _REAL) != _REAL:
            continue
        if group.get("attrib") == _AMBIGUOUS:
            skipped += 1
            continue
        values = _values(group["measures"])
        if values:
            readings.append(
                Reading(
                    source=WITHINGS_SOURCE_ID,
                    source_ref=str(group["grpid"]),
                    person_ref="",
                    date_time=moment,
                    day=moment.astimezone(_zone(zone)).date(),
                    values=values,
                )
            )
    return TrackerData(readings=readings, skipped=skipped)


def _values(measures: list[dict[str, Any]]) -> dict[Metric, float]:
    """The plausible values of the metrics that we know, the first one of each type."""
    found: dict[Metric, dict[int, float]] = defaultdict(dict)
    for measure in measures:
        kind = int(measure["type"])
        metric = _METRICS.get(kind)
        if metric is None:
            continue
        value = float(round(Decimal(measure["value"]).scaleb(measure["unit"]), 3))
        low, high = METRIC_BOUNDS[metric]
        if low <= value <= high:
            found[metric].setdefault(kind, value)
    # Two types can give the same metric: the highest one is the most precise.
    return {metric: values[max(values)] for metric, values in found.items()}


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


async def _call(
    client: httpx.AsyncClient,
    path: str,
    form: dict[str, str],
    *,
    refusals: set[int] = _REFUSED,
) -> dict[str, Any]:
    """The body of an answer. Withings answers errors with an HTTP status 200 and a
    status of its own. Only these numbers are logged: the rest could be personal."""
    try:
        response = await client.post(path, data=form)
        answer = response.json() if response.is_success else {}
    except (httpx.HTTPError, ValueError):
        logger.error("withings unreachable")
        raise Unavailable("withings_unavailable") from None
    status = answer.get("status") if isinstance(answer, dict) else None
    body = answer.get("body") if isinstance(answer, dict) else None
    if status == _OK and isinstance(body, dict):
        return body
    if status in refusals or response.status_code == httpx.codes.UNAUTHORIZED:
        raise _Refused
    if status == _BUSY or response.status_code == httpx.codes.TOO_MANY_REQUESTS:
        raise Unavailable("withings_busy")
    logger.error("withings failed with %s, status %s", response.status_code, status)
    raise Unavailable("withings_unavailable")
