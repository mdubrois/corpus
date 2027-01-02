"""Constants of the outbound adapters: service addresses, timeouts, limits, and the
names that stored data depends on. None of them is a secret.

Prompts, keyword tables and field ranges stay with the code that uses them.
"""

# system imports
from datetime import timedelta

# Purposes are bound into the wrapped keys: changing one makes stored keys unreadable.
TWIN_KEY_PURPOSE = "twin-key"
ACCOUNT_PURPOSE = "account"
EVENT_PURPOSE = "security-event"

# Encryption (AES-256-GCM)
ENCRYPTION_KEY_BYTES = 32
ENCRYPTION_NONCE_BYTES = 12

# PostgreSQL
POSTGRES_CONNECT_TIMEOUT_SECONDS = 10
# libpq options asyncpg does not understand; it would send them as server settings.
POSTGRES_UNSUPPORTED_PARAMS = {"channel_binding"}
# Advisory lock that serialises concurrent migrations (two deploys at once).
POSTGRES_MIGRATION_LOCK_ID = 727274

# File storage
FILE_PARALLEL_CHECKS = 8
# Not a secret, a prefix.
VERCEL_BLOB_TOKEN_PREFIX = "vercel_blob_rw_"  # noqa: S105  # nosec B105
VERCEL_BLOB_TIMEOUT_SECONDS = 30
VERCEL_BLOB_MAX_DELETED_AT_ONCE = 1000

# Google, shared by sign-in and the calendar
# A URL, not a secret.
GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105  # nosec B105
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"

# Google sign-in
GOOGLE_SIGN_IN_SCOPE = "openid email profile"
GOOGLE_SIGN_IN_TIMEOUT_SECONDS = 10
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_JWKS_TTL_SECONDS = 3600
GOOGLE_JWKS_TIMEOUT_SECONDS = 5
GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")
# Only Google's image hosts are fetched, and only up to these limits.
GOOGLE_PICTURE_DOMAIN = ".googleusercontent.com"
GOOGLE_PICTURE_MAX_BYTES = 512 * 1024
GOOGLE_PICTURE_TIMEOUT_SECONDS = 5
GOOGLE_PICTURE_URL_MAX_LENGTH = 2000

# Google Calendar, read-only
GOOGLE_CALENDAR_ID = "google_calendar"
# The narrowest scope that reads titles: events of the user's own calendars.
GOOGLE_CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events.owned.readonly"
GOOGLE_CALENDAR_EVENTS_URL = (
    "https://www.googleapis.com/calendar/v3/calendars/primary/events"
)
GOOGLE_CALENDAR_EVENT_PAGE_URL = "https://www.google.com/calendar/event?eid="
GOOGLE_CALENDAR_FIELDS = (
    "nextPageToken,items(id,status,summary,location,htmlLink,start(date,dateTime),"
    "attendees(self,responseStatus))"
)
GOOGLE_CALENDAR_PAGE_SIZE = 2500
GOOGLE_CALENDAR_MAX_PAGES = 10
GOOGLE_CALENDAR_TIMEOUT_SECONDS = 10

# Medications (France: Médicaments API, built on the BDPM database)
# Hard-coded, and redirects are not followed: no other host can be reached.
FRANCE_MEDICATIONS_API_URL = "https://medicaments-api.giygas.dev"
FRANCE_MEDICATIONS_SOURCE_ID = "fr-bdpm"
FRANCE_MEDICATIONS_CACHE_SECONDS = 3600
FRANCE_MEDICATIONS_CACHE_ENTRIES = 500
FRANCE_MEDICATIONS_ATTEMPTS = 2
FRANCE_MEDICATIONS_RETRY_DELAY_SECONDS = 0.3
FRANCE_MEDICATIONS_TIMEOUT_SECONDS = 6
FRANCE_MEDICATIONS_MAX_RESULTS = 40
FRANCE_MEDICATIONS_MIN_QUERY_LENGTH = 3
FRANCE_MEDICATIONS_MAX_QUERY_WORDS = 6

# Food supplements (France: declarations of Compl'Alim, tabular API of data.gouv.fr)
# Hard-coded too, and redirects are not followed.
FRANCE_SUPPLEMENTS_API_URL = "https://tabular-api.data.gouv.fr"
FRANCE_SUPPLEMENTS_PATH = "/api/resources/f14dbbfa-e8fa-4037-b9af-81b9bf14caf5/data/"
FRANCE_SUPPLEMENTS_PAGE = (
    "https://www.data.gouv.fr/datasets/declarations-de-complements-alimentaires"
)
FRANCE_SUPPLEMENTS_SOURCE_ID = "fr-complalim"
FRANCE_SUPPLEMENTS_CACHE_SECONDS = 3600
FRANCE_SUPPLEMENTS_CACHE_ENTRIES = 200
# It is sometimes down for a few seconds.
FRANCE_SUPPLEMENTS_ATTEMPTS = 3
FRANCE_SUPPLEMENTS_RETRY_DELAY_SECONDS = 0.3
FRANCE_SUPPLEMENTS_TIMEOUT_SECONDS = 8
FRANCE_SUPPLEMENTS_MAX_RESULTS = 50
FRANCE_SUPPLEMENTS_MIN_QUERY_LENGTH = 3
FRANCE_SUPPLEMENTS_MAX_QUERY_WORDS = 6

# Garmin Connect
GARMIN_SOURCE_ID = "garmin"
GARMIN_ACTIVITY_URL = "https://connect.garmin.com/app/activity"
# Garmin answers a request for a whole year with an error 500.
GARMIN_DAYS_PER_REQUEST = 90
# Sleep has much more detail per day: smaller answers.
GARMIN_NIGHTS_PER_REQUEST = 28
GARMIN_ACTIVITIES_PER_REQUEST = 100
# Per request, and for a whole sync: it must end well before the 300 s of the Vercel
# function. A first sync makes about thirty requests.
GARMIN_TIMEOUT_SECONDS = 15
GARMIN_SYNC_SECONDS = 200

# Withings
WITHINGS_SOURCE_ID = "withings"
WITHINGS_AUTHORIZE_URL = "https://account.withings.com/oauth2_user/authorize2"
WITHINGS_API_URL = "https://wbsapi.withings.net"
# The narrowest scope that reads measurements: no activity, no sleep, no profile.
WITHINGS_SCOPE = "user.metrics"
WITHINGS_TIMEOUT_SECONDS = 15
WITHINGS_MAX_PAGES = 100
# For a whole sync: well before the 300 s of the Vercel function.
WITHINGS_SYNC_SECONDS = 200

# Oura
OURA_SOURCE_ID = "oura"
OURA_AUTHORIZE_URL = "https://cloud.ouraring.com/oauth/authorize"
OURA_API_URL = "https://api.ouraring.com"
OURA_DATA_PATH = "/v2/usercollection"
# Never the email address.
OURA_SCOPE = "personal daily heartrate workout tag session spo2 stress heart_health"
# Oura refuses requests without one. Says nothing about the user.
OURA_USER_AGENT = "Corpus/1.0"
OURA_TIMEOUT_SECONDS = 15
OURA_MAX_PAGES = 200
# The most that Oura accepts for the heart rate.
OURA_HEART_RATE_DAYS = 30
# For a whole sync: well before the 300 s of the Vercel function.
OURA_SYNC_SECONDS = 200

# OpenRouter: every request to a model goes through it
OPENROUTER_API_URL = "https://openrouter.ai/api"
OPENROUTER_CHAT_URL = f"{OPENROUTER_API_URL}/v1"
OPENROUTER_CONNECT_TIMEOUT_SECONDS = 30
OPENROUTER_ACCOUNT_TIMEOUT_SECONDS = 10
OPENROUTER_READ_TIMEOUT_SECONDS = 240
OPENROUTER_EMBEDDING_TIMEOUT_SECONDS = 60
OPENROUTER_RETRY_DELAY_SECONDS = 1.0
# That of the smallest Claude models. Dotty sums up longer conversations.
OPENROUTER_CONTEXT_WINDOW = 200_000
EMBEDDING_BATCH_SIZE = 32
# Only providers that do not keep the data to train on it.
NO_COLLECTION = {"provider": {"data_collection": "deny"}}
# And that do not keep it at all. Not every model has such a provider.
ZERO_RETENTION = {"provider": {"data_collection": "deny", "zdr": True}}
# Our own type of reasoning detail: kept with the message, never sent back.
WEB_PAGE = "corpus.web_page"

# Exchange rates of the European Central Bank, published once a day
ECB_RATES_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
ECB_TIMEOUT_SECONDS = 5
ECB_TTL = timedelta(hours=12)

# Claude calls (the SDK, through OpenRouter)
AI_MAX_RETRIES = 1
DOCUMENT_MAX_RETRIES = 2
APPOINTMENT_TIMEOUT_SECONDS = 35
APPOINTMENT_MAX_TOKENS = 16000
APPOINTMENT_TITLES_PER_REQUEST = 200
APPOINTMENT_PARALLEL_REQUESTS = 4
ANSWER_TIMEOUT_SECONDS = 90
ANSWER_MAX_TOKENS = 8000
HEALTH_AGENT_TIMEOUT_SECONDS = 90
HEALTH_AGENT_MAX_TOKENS = 16000
SEARCH_TIMEOUT_SECONDS = 15
SEARCH_MAX_TOKENS = 2000
SEARCH_MAX_TERMS = 40
# Below the 300 s the Vercel function may run.
DOCUMENT_READ_TIMEOUT_SECONDS = 240
# Label of a food supplement: one photo.
LABEL_TIMEOUT_SECONDS = 60
LABEL_MAX_TOKENS = 8000
DOCUMENT_MAX_TOKENS = 32000
# Pages or images in one request: the answer must fit.
DOCUMENT_ITEMS_PER_REQUEST = 5
DOCUMENT_PARALLEL_REQUESTS = 4
# Before base64, which adds a third: the API takes 32 MB.
DOCUMENT_MAX_REQUEST_BYTES = 20 * 1024 * 1024
# Before base64: the API takes 10 MB for an image.
DOCUMENT_MAX_IMAGE_BYTES = 7 * 1024 * 1024
# Images that the health agent looks at. Claude refuses larger ones when a request has
# many, and the whole request must stay small: every step sends them again.
VIEW_MAX_IMAGES_PER_REQUEST = 24
VIEW_MAX_IMAGE_SIDE = 1568
VIEW_MAX_IMAGE_BYTES = 1024 * 1024
VIEW_JPEG_QUALITY = 90
# Leaves time to save within the 300 s that the Vercel function may run.
INVESTIGATION_TIMEOUT_SECONDS = 240
