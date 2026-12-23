# Tracker Data (Garmin and other wearables)

Trackers and smartwatches feed the digital twin with continuous data. Garmin is the first supported source.

- Activities (type of sport, times, and summary metrics; never GPS tracks or place names)
- Heart rate (resting, continuous), HRV
- Sleep data
- Body Battery and stress level
- Steps and calories burned
- VO2 Max and training load
- SpO2 and respiration
- Weight and body composition
- Menstrual cycle data (temperature and other fertility indicators)

Each source is a pluggable connector with its own encrypted credentials and sync status. Imported data is normalized into a common schema so charts and the health agent work the same regardless of the source.

Only the Garmin daily summaries are implemented. Sleep, HRV, activities, VO2 max, weight and menstrual cycle are not.

## Garmin connector

Uses the [Garmin Connect Personal API client](https://github.com/garmin/connect-personal-api-python) (`garmin-connect-personal-api-python`) with the user's own Personal API key, created in [Garmin Connect](https://connect.garmin.com/app/settings/personalApiToken) and entered in **Settings → Connectors**.

- **Key.** Checked with Garmin, then stored encrypted in [`health.trackers`](database.md#healthtrackers). The API only ever returns its last three characters. Disconnecting deletes it and keeps the imported days.
- **When.** Each time the app is opened, if Garmin is connected; when a key is saved; and on demand in the settings.
- **What.** `get_daily_summaries`, converted to a [daily summary](database.md#daily-summary). The first sync covers the last 365 days. The next ones start 7 days before the last sync, because a watch can send its data late, and update the days already known. After a long absence, at most a year is asked.
- **In parts.** Garmin answers a request for a whole year with an error 500, so days are asked 90 at a time.
- **All or nothing.** The days and the date of the sync are saved in one transaction, only if the connection has not changed since it was read. A failed sync changes nothing, and two at once cannot import a day twice.
- **Failures.** The app stays usable and a pop-up explains the problem: `garmin_key_refused`, `garmin_busy` or `garmin_unavailable`.
- **Token.** The client saves its access token in clear in a file. The connector points it at the null device and asks for a new token at each sync.
- **Charts.** Steps, active calories and intensity minutes of the current day are left out until it is over. The timeline shows imported days with the "Daily summary" filter only.
- **Health agent.** Imported days are not sent to it.

To add a source, implement `TrackerSource` in `adapters/outbound/trackers/`, add it to the list in `dependencies.py` and to `TrackerSourceId` in `schemas.py`.
