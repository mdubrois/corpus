# Google Calendar

Imports the health appointments and trips of the user's main Google calendar as [appointments](database.md#appointment). Connected in **Settings → Connectors**, with an access separate from the sign-in.

## What is imported

- **When.** Each time the app is opened, if a calendar is connected; right after connecting; and on demand in the settings.
- **What.** Events of the last 365 days and the next 183. Only the calendar called "primary" is read. Events that are cancelled, declined or untitled are skipped, and so are birthdays, focus time, out of office and working locations. A recurring event gives one appointment per occurrence.
- **Stored.** Title, date, location, category, Google event id, and `hidden`. Descriptions and the names of guests are not even asked for. Links (video calls, which can hold a password), email addresses and the user's full name are removed from the location. Events that are neither about health nor a trip are not stored.
- **Kept in step.** An event moved or renamed in Google is updated; one that is deleted or declined goes away, with the links to it. Appointments older than the window stay.
- **Read-only.** An imported appointment cannot be edited or deleted in corpus, because the next import would undo it. It can be hidden, linked to conditions and given another category, and imports keep these choices. A corrected category also goes for the appointments with the same title, at the next import.
- **All or nothing.** The appointments and the state of the connection are saved in one transaction, only if the connection has not changed since it was read.

## Categories

Claude Haiku (`AI_CALENDAR_MODEL`, through [OpenRouter](health-agent.md#openrouter)) sorts the titles into `AppointmentCategory`, or leaves them out. To keep the bill low:

- up to 200 titles share a request, and only the relevant ones are in the answer;
- a title is sent once: identical titles count as one, those of known appointments keep their category, and irrelevant ones are remembered as keyed hashes in the encrypted connection.

The Message Batches API is not used: it costs half as much, but an answer can take up to 24 hours while the user waits.

Locations are never sent. Titles are sent without the user's name and without email addresses. Other names, such as the doctor's, are sent. This needs the AI consent; without it, a connected calendar can only be disconnected. Locally without an [API key](health-agent.md#the-key-of-each-user), keywords replace Claude.

## The link to the event

Google's links contain the address of the calendar, which is an email address. It must not be next to health data, so the link is not stored: the event id is in `health.records`, the address is encrypted in `identity.accounts`, and the link is built when an appointment is shown. The export has the id only.

## The link to the map

The timeline opens the location in Google Maps. The address of the map contains the location, and nothing else about the appointment. It is opened only when the user clicks, without a referrer, and only for imported appointments, whose location Google already has.

## Access

- Scope `calendar.events.owned.readonly`, with PKCE. The `state` and the verifier are in an `HttpOnly`, `SameSite=Strict` cookie bound to the account.
- Google sends the browser back to the page `/google-calendar`, not to the API: the session cookie is `Strict`, so only a page of the app can send it, with the CSRF token.
- The refresh token is encrypted in [`health.calendars`](database.md#healthcalendars) and never returned. Disconnecting or deleting the account erases it and revokes it at Google. Appointments already imported stay after a disconnection, without their link.
- Failures: `calendar_access_expired`, `calendar_access_refused`, `calendar_connection_failed`, `calendar_busy`, `calendar_unavailable`.

Setup in Google Cloud: see [Deployment](deployment.md#google-calendar).

To add another calendar, implement `CalendarSource` in `adapters/outbound/calendars/`.
