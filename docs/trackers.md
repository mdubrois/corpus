# Tracker Data (Garmin and other wearables)

Trackers and smartwatches feed the digital twin with continuous data. Garmin, Oura and Withings are supported.

- Activities (type of sport, times, and summary metrics; never GPS tracks)
- Heart rate (resting, continuous), HRV
- Sleep data
- Body Battery and stress level
- Steps and calories burned
- VO2 Max and training load
- SpO2 and respiration
- Weight and body composition
- Menstrual cycle data (temperature and other fertility indicators)

Each source is a pluggable connector with its own encrypted credentials and sync status. Imported data is normalized into a common schema so charts and the health agent work the same regardless of the source.

The Garmin daily summaries, sleep, weight and activities are implemented. Menstrual cycle is not. HRV comes from Oura only, with readiness, resilience, tags and sessions. Body composition comes from Withings, with blood pressure, cardiovascular health, nerve health and temperature.

## Which source wins

Garmin, Oura and Withings can measure the same thing or copy each other's data, so the same weighing or night can come twice. Everything is stored as each source gave it, and the choice is made when the metrics are read, in `domain/sources.py`. The charts and the health agent get the same result.

| Metrics | Order |
| --- | --- |
| Weight and body composition, blood pressure, pulse wave velocity and vascular age, nerve health, temperature | Withings, then Garmin, then Oura |
| Everything else: steps, calories, sleep, heart rate, stress, Body Battery, respiration, blood oxygen, readiness, HRV, VO2 max | Garmin, then Oura, then Withings |

- **By metric and day.** The best source that has a value for the day wins, with all its values of that day. Another source fills the days that it misses.
- **Never mixed.** The values of one night come from one source, and so do the two blood pressures and the pulse.
- **Typed values** are always kept.
- The order is the same for everyone. Changing it needs no new import. The timeline shows the days and readings of each source, without choosing.
- **Activities are listed once.** When two sources have an activity at the same time (more than half of the shorter one in common), the lists and the health agent only show the one of the best source, in the second order above. The other one stays stored and in the export. It is always shown if the user wrote on it or linked it.

## Garmin connector

Uses the [Garmin Connect Personal API client](https://github.com/garmin/connect-personal-api-python) (`garmin-connect-personal-api-python`) with the user's own Personal API key, created in [Garmin Connect](https://connect.garmin.com/app/settings/personalApiToken) and entered in **Settings → Connectors**.

- **Key.** Checked with Garmin, then stored encrypted in [`health.trackers`](database.md#healthtrackers). The API only ever returns its last three characters. Disconnecting deletes it and keeps what was imported.
- **When.** Each time the app is opened, if Garmin is connected; when a key is saved; and on demand in the settings.
- **What.**
    - `get_daily_summaries`, `get_daily_sleep_summaries` and `get_weight_measurements`, converted to one [daily summary](database.md#daily-summary) per date. A night belongs to the day it ended on.
    - `search_activities`, converted to one [activity](database.md#activity) each, whatever the sport. A sport that is not in our list is kept as `other`. Its title is kept without the words of the user's name, with the address of its page on Garmin. Never its places or its owner.
- **Which days.** The first sync covers the last 365 days. The next ones start 7 days before the last sync, because a watch can send its data late, and update the days already known. After a long absence, at most a year is asked. When a new version of the app imports more kinds of data, raise `IMPORT_VERSION` in `domain/tracker.py`: the next sync asks for the whole year again.
- **In parts.** Garmin answers a request for a whole year with an error 500, so days are asked 90 at a time, and nights 28 at a time because they have more detail. Activities are read page by page. A sync stops after 200 seconds, as a failure.
- **All or nothing.** The days and the date of the sync are saved in one transaction, only if the connection has not changed since it was read. A failed sync changes nothing, and two at once cannot import a day twice.
- **Failures.** The app stays usable and a pop-up explains the problem: `garmin_key_refused`, `garmin_busy` or `garmin_unavailable`.
- **Token.** The client saves its access token in clear in a file. The connector points it at the null device and asks for a new token at each sync.
- **Charts.** Steps, active calories and intensity minutes of the current day are left out until it is over. The timeline shows imported days with the "Daily summary" filter only, and imported activities with the other entries.
- **Health agent.** In an [investigation](investigations.md), it reads the sleep, the weight and the other daily values as metrics (`read_metrics`), and the activities with their measurements as entries (`list_entries`), without their Garmin title, which often names a place, nor the address of their page. Nothing imported is sent for a one-off analysis (`POST /analyses`).

## Oura connector

Uses the [Oura API V2](https://cloud.ouraring.com/v2/docs) with OAuth and PKCE, connected in **Settings → Connectors**. Setup: see [Deployment](deployment.md#oura).

- **What.** One [daily summary](database.md#daily-summary) per date, and one [activity](database.md#activity) per workout and per session:

    | Group | Asked | Kept |
    | --- | --- | --- |
    | Sleep | `daily_sleep`, `sleep`, `sleep_time` | The longest sleep of the day is the night; the others are naps. Advised bedtime |
    | Recovery | `daily_readiness`, `daily_resilience`, `daily_stress` | Scores, levels, temperature deviation, time in high stress and in high recovery. Not the contributors of the scores |
    | Activity | `daily_activity`, `workout` | Score, steps, calories, active and sitting time. Not the distance: it is an equivalent, not the one walked |
    | Cardio | `heartrate`, `vO2_max`, `daily_cardiovascular_age` | Lowest and highest heart rate per local day, not the samples |
    | Health | `daily_spo2` | Average, breathing disturbance index |
    | Others | `personal_info`, `session`, `enhanced_tag`, `rest_mode_period` | Age, height, weight and sex as declared, on the last day only and never as a metric; sessions with their mood; tags without the words of the user's name; rest mode |

- **Never asked:** the model of the ring, its battery, and the email address. `interbeat_interval` is no longer in the API (specification 1.44).
- **Resting heart rate** is the lowest one of the night.
- **When.** Each time the app is opened, after connecting, and on demand. The first sync covers the last 365 days, the next ones start 8 days before the last sync: Oura does not say what changed. The heart rate is asked 30 days at a time, the most that Oura accepts, and `end_date` is not included in the answers.
- **One person per account**, so nothing has to be confirmed. The keyed hash of the person is still kept on each day, and connecting someone else is refused (`tracker_other_person`) while days of the first one are stored.
- **Access.** Oura sends the browser back to the page `/oura`. The refresh token works once: the new one is saved before anything is read. Disconnecting or deleting the account revokes the access.
- **What the user does not share** at Oura is left out. If nothing is shared, or without an active Oura membership, the sync fails with `oura_access_incomplete`.
- **Failures.** `oura_disabled`, `oura_connection_failed`, `oura_access_refused`, `oura_access_incomplete`, `oura_access_expired`, `oura_busy`, `oura_unavailable`.
- **Trying it without a ring.** Oura has a sandbox with made-up data, which accepts any token: give `data_path="/v2/sandbox/usercollection"` to `OuraTracker`. It has no `personal_info`.

## Withings connector

Uses the [Withings Public API](https://developer.withings.com/api-reference/) with OAuth, connected in **Settings → Connectors**. Setup: see [Deployment](deployment.md#withings).

- **What.** `measure/getmeas` only, with the scope `user.metrics`. Each group of measurements becomes one [reading](database.md#reading) with its time, so that a morning and an evening blood pressure stay apart. Steps, sleep and activities are not asked. Not imported either: the ECG result, and the values per limb of a body scan.
- **Nerve health.** Devices sold in Europe give a Nerve Health Score, those sold in the USA a Nerve Response Score. They are two metrics, never compared.
- **When.** Each time the app is opened, once confirmed; after the confirmation; and on demand. The first sync covers the last 365 days. The next ones ask for what changed since the day before the last sync (`lastupdate`), which includes older measurements assigned later.
- **Access.** Withings sends the browser back to the page `/withings`, like [Google Calendar](calendar.md#access). The code works for 30 seconds. Withings replaces the refresh token each time it is used: the new one is saved before anything is read, even if the sync then fails. Disconnecting or deleting the account revokes the access.
- **Failures.** `withings_disabled`, `withings_connection_failed`, `withings_access_refused`, `withings_access_expired`, `withings_busy`, `withings_unavailable`.

### Several people on one account

The access is for one person of the Withings account. Corpus makes sure that it is the right one:

1. Nothing is imported until the user confirms. To help, the settings show the last weighing of that person.
2. Each reading has a keyed hash of the person. Connecting someone else is refused (`tracker_other_person`) while readings of the first one are stored, even after a disconnection.
3. A measurement that Withings marks as possibly someone else's (`attrib` 1) is not imported. The settings say how many were left out by the last sync.
4. **Delete the Withings data** removes every reading and disconnects.

!!! warning "Limit"
    A measurement already imported, then given to someone else or deleted in the Withings app, stays in Corpus. Delete the Withings data and connect again to start afresh.

## Adding a source

1. In `adapters/outbound/trackers/`, implement `TrackerSource` if the user gives a key, or `OAuthTrackerSource` if they sign in there.
2. Add it to the matching list in `dependencies.py`, and to `TrackerSourceId` and `KeyTrackerId` or `OAuthTrackerId` in `schemas.py`.
3. Give it a place in the orders of `domain/sources.py`.
