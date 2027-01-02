# Data inventory

Every personal data field, why it is kept, and how it goes away. Update this page with any new field.

| Data | Purpose | Where | Protection | Retention |
| --- | --- | --- | --- | --- |
| Name, email | Show who is signed in, check the allowlist | `identity.accounts` | Encrypted with the master key | Until account erasure; refreshed at each sign-in |
| Address of the Google picture | Show who is signed in | `identity.accounts` | Encrypted with the master key; the image itself is not stored | Until account erasure; refreshed at each sign-in |
| Birth date (optional) | Show it in the settings | `identity.accounts` | Encrypted with the master key | Until the user clears it, or account erasure |
| Display language | Show the app in the chosen language | `identity.accounts`, and the browser | Encrypted with the master key; readable in the browser | Until account erasure; in the browser, until its storage is cleared |
| Measurement system | Show and type measurements in metric or imperial units | `identity.accounts` | Encrypted with the master key | Until account erasure |
| Currency | Show and type prices | `identity.accounts` | Encrypted with the master key | Until account erasure |
| OpenRouter API key, monthly limit | Ask the AI with the user's own account, and stop at the price they chose | `identity.accounts` | Encrypted with the master key; only the last 3 characters of the key are shown | Until the user deletes the key or removes the limit, or account erasure. Not in the export |
| Tokens used by the AI this month: two totals | Show them in the settings | `identity.ai_usage` | Holds no health data | Past months are purged at the next sign-in; account erasure. Not in the export |
| Date of creation, last sign-in | Show them to the admins | `identity.accounts` | Encrypted with the master key: readable, they could tell whose files or records are whose | Until account erasure; the last sign-in is replaced at each one. Not in the export |
| Google subject | Find the account again | `identity.accounts` | Keyed hash only | Until account erasure |
| Link to the twin | Reach one's own health data | `identity.accounts` | Encrypted with the master key | Until account erasure |
| Sessions | Keep the user signed in | `identity.sessions` | Keyed hash of the token | 12 hours at most, purged at the next sign-in |
| Consents | Prove what was accepted, when, for which text | `identity.consents` | Holds no health data | Until account erasure |
| Dates and author of each health entry (creation, last change) | Keep track of the data | `health.records` | Encrypted with the entry; the author is the twin id or `agent` | With the entry |
| Export links | One download | `identity.export_tickets` | Keyed hash | Single use, 5 minutes |
| Conditions, symptoms, notes, measurements, medications, food supplements, activities, appointments, analyses, and the links between them | The service itself | `health.records` | AES-256-GCM with a key per twin | Until deleted by the user, or account erasure |
| Documents: anonymised images and PDF, and the text read in them | Keep reports and imaging with the appointment or condition they are about | Private Vercel Blob store, under a random name; name, description, type, sizes, links and text in `health.records` | Anonymised in the browser, the original is never received. AES-256-GCM with a key per twin | Until deleted by the user, or account erasure. An upload never finished: deleted at the first upload made more than a day later |
| Investigations: questions, reasoning, names and links of what was read, answers, options | Prepare an appointment | `health.records` | AES-256-GCM with a key per twin | Until deleted by the user, or account erasure |
| Conversations of the investigations with the model: what it read, searched and answered | Go on with an investigation | Schema `dotty` | AES-256-GCM with a key derived from that of the twin | With the investigation. Not in the export |
| Garmin daily summaries: steps, distance, floors, calories, heart rate, intensity minutes, stress, Body Battery, respiration, blood oxygen, sleep (times, stages, times awake, naps, score), weight | Show them in the charts and the timeline, and let the health agent read them | `health.records` | AES-256-GCM with a key per twin | Until account erasure |
| Garmin activities: title, address of the page on Garmin, sport, times, distance, speed, elevation, calories, heart rate, VO2 max, training effect and load, keyed hash of the Garmin id | Show them in the timeline, and let the health agent read them | `health.records` | AES-256-GCM with a key per twin; the user's name is removed from the title, which can name a place; the address of the page is left out of exports; never the route nor the owner | Until account erasure |
| Garmin API key, date of the last sync | Import the daily summaries, sleep, weight and activities | `health.trackers` | AES-256-GCM with a key per twin; only the last 3 characters of the key are shown | Until the user disconnects Garmin, or account erasure. Not in the export |
| Oura days: sleep (times, stages, naps, score, efficiency, heart rate, HRV, breaths) and advised bedtime, readiness, temperature deviation, resilience, stress, activity (score, steps, calories, active and sitting time), lowest and highest heart rate, VO2 max, vascular age, pulse wave velocity, blood oxygen, breathing disturbances, tags and comments, rest mode, age, height, weight and sex declared at Oura, keyed hash of the person | Show them in the charts and the timeline, let the health agent read those that are metrics, and never mix two people | `health.records` | AES-256-GCM with a key per twin; the user's name is removed from tags and comments; the hash of the person is left out of exports; never the samples, the email address nor the ring | Until the user deletes the Oura data, or account erasure |
| Oura workouts and sessions: type, title, times, distance, calories, average heart rate and HRV, mood, keyed hash of the Oura id | Show them in the timeline, and let the health agent read them | `health.records` | AES-256-GCM with a key per twin; the user's name is removed from the title | Until the user deletes the Oura data, or account erasure |
| Oura refresh token, id of the person at Oura, date of the last sync | Import the data of the right person | `health.trackers` | AES-256-GCM with a key per twin; the token and the id are never shown | Until the user disconnects Oura, or account erasure. Not in the export |
| Withings readings: weight and body composition, blood pressure and pulse, pulse wave velocity, vascular age, nerve health scores, skin conductance, body and skin temperature, their dates, keyed hashes of the Withings ids of the measurement and of the person | Show them in the charts and the timeline, let the health agent read them, and never mix two people | `health.records` | AES-256-GCM with a key per twin; the hash of the person is left out of exports | Until the user deletes the Withings data, or account erasure |
| Withings refresh token, id of the person at Withings, date of the last sync; until the user confirms, their last weighing | Import the readings of the right person | `health.trackers` | AES-256-GCM with a key per twin; the token and the id are never shown | Until the user disconnects Withings, or account erasure. Not in the export |
| Imported appointments: title, date, location, category, Google event id, whether it is hidden | Show health appointments and trips in the timeline | `health.records` | AES-256-GCM with a key per twin; the user's own name and email addresses are removed from the title and the location | Until the event is deleted in Google Calendar, or account erasure |
| Google Calendar refresh token, date of the last import, keyed hashes of irrelevant titles | Import the appointments, and send each title to the AI only once | `health.calendars` | AES-256-GCM with a key per twin | Until the user disconnects the calendar, or account erasure. Not in the export |
| Address of the calendar | Link to its events | `identity.accounts` | Encrypted with the master key | Until the user disconnects the calendar, or account erasure |
| IP address, account id | Limit abuse | `ops.rate_limits` | Keyed hash | About 2 days |
| Security events in the logs | Detect abuse | Server logs | Keyed hashes of the account and of the IP address, no health data | Set by the hosting plan |
| Security events of the account: what happened (sign-in, documents opened, export, connection of a source...), when, IP address, names of the browser and the system | Let the user spot an intrusion, and understand what it reached | `identity.security_events` | Encrypted with the master key, the time included; only the month is readable. Never which document or entry | 12 months at most, purged at the next sign-in; account erasure. Shown in the settings, with its own CSV export, and not in the one of health data |
| Deletion of an account: only that one was deleted, and when | Know that it happened | `identity.security_events` | Encrypted with the master key. No account, IP address nor device | 12 months at most, purged at the next sign-in |

Export: all `health.records` of the user, in JSON and CSV, and the files of the documents. Erasure: the files of the documents, the twin key, records and investigations, then the account and everything attached to it. Database backups follow the retention of the hosting plan.

The [admins](deployment.md#admins) see the name, email, dates, number of documents and storage used of every account, and its security events with their IP address and device. The server decrypts the records in memory to count the documents, and sends only totals.

## Recipients

| Recipient | Receives | When |
| --- | --- | --- |
| Vercel (documents included), Neon | Encrypted data; the function decrypts in memory | Always |
| Google | Sign-in request; picture request, from the server | At sign-in; when the picture is shown |
| Google Maps | The location of one appointment, from the browser | When the user clicks on its map button |
| Google Calendar | The access given by the user and the dates asked, from the server | When the calendar is connected, at each import, and when it is disconnected |
| Médicaments API | Search text or medication code, from the server | Medication search |
| data.gouv.fr | Search text or code of a food supplement, from the server | Food supplement search, and when a product found is saved |
| Garmin | The user's own API key and the dates asked, from the server | When a key is saved, and at each sync |
| Oura | The access given by the user and the dates asked, from the server | When Oura is connected, at each sync, and when it is disconnected or the account deleted |
| Withings | The access given by the user and the dates asked, from the server | When Withings is connected, at each sync, and when it is disconnected or the account deleted |
| OpenRouter | The user's own API key, from the server | When the key is saved, when its cost is shown, and with each request to the AI |
| European Central Bank | Nothing about the user: the exchange rates are downloaded | At most twice a day per server, to show prices in euros or check a limit in euros |
| OpenRouter, then a Claude provider | Entries of the last 90 days, and conditions, medications and food supplements still going on then, without identity. No appointments (medical tests included), no documents, no Garmin, Oura nor Withings data | Only when the user asks for an analysis and has agreed |
| OpenRouter, then a Claude provider | Anonymised images and PDF of documents, without their name, description, links or any identifier. What the user left visible goes with them | Once per document, to read its text, if the user agreed to the AI |
| OpenRouter, then a Claude provider | Photo of the label of a food supplement, without metadata nor any identifier. What the user left visible goes with it. Not stored | At each photo that the user chooses, if they agreed to the AI |
| OpenRouter, then a Claude provider | Titles of the calendar events of the last year and the next six months, each one once, without the user's name nor email addresses | At an import, if the user connected a calendar and agreed to the AI |
| OpenRouter, then a Claude provider | What is typed in the search of documents, without the user's name, email nor birth date | At each search with the AI button |
| OpenRouter, then a Claude provider | Excerpts of the documents found by a search (the chunk found and 2 around it, 6 documents at most) with their names, without the user's name, email nor birth date | At each search with the AI button |
| OpenRouter, then Voyage AI (MongoDB), which may keep it: no zero data retention | The text read in documents, and what is typed in their search, without the user's name, email nor birth date | When a document is read, and at each search with the AI button |
| OpenRouter, then a Claude provider | What the model chooses to read in all the entries, appointments, medical tests, texts of documents, Garmin metrics (sleep and weight included) and activities, Oura metrics and activities, Withings metrics, and the user's questions, without identity | [Investigations](investigations.md), at each question or option, if the user agreed to the AI |
| OpenRouter, then a search engine, which may keep it | Searches written by the model: general medical terms, which can show a symptom or a disease. It is told to add nothing about the person | Same, when the model decides to search |
| OpenRouter, then a Claude provider | The conversation of one branch of an investigation, what was read included, without identity. Same model and rules as the investigation | When the user asks for a note from it, if they agreed to the AI |

## Before opening to other people

These are organisational steps that code cannot do: a data protection impact assessment, processing agreements with each recipient above, a privacy policy, a breach notification procedure, a check of health data hosting rules (HDS in France), and a review of the consent texts by a qualified person.
