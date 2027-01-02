# Changelog

## [Unreleased]

### Added

- Add food supplements in the new Food supplements page: search the French public database (Compl'Alim), read a photo of the label with the AI, or type them by hand
- Keep the brand, nutrients, ingredients, dosage, start and end of each food supplement, and see them in the timeline
- Github pull request template

### Changed

- Ask for the consents again: the AI consent now covers the photos of labels, which are never stored
- Update Pillow to 13.1.0, which fixes CVE-2026-137940

## [0.3.1] - 2027-01-01

### Changed

- Declare the version in a single file, `backend/app/__init__.py`
- Fix false positive in security CI

## [0.3.0] - 2027-01-01

### Changed

- Use dotty 0.4.1

## [0.2.1] - 2027-01-01

### Added

- Github Issue template for bug reports and feature requests

## [0.2.0] - 2027-01-01

### Added

- See the security events of every account in a new tab of the Admin page (`/admin?tab=security-events`): filter them by user, event and date, sort them by column, and export them as CSV
- See the activity of your account in the settings: sign-ins, documents opened, exports, connections and other important actions, with the device, the IP address and the date. Sort it by column and export it as CSV
- Sign out all your devices at once, in the new Activity section of the settings
- Keep the security events encrypted, for 12 months at most, and delete them with the account
- Manage the accounts in the new Admin page, only for the admins listed in `AUTH_ADMIN_EMAILS`: storage, number of documents, creation, last sign-in, and deletion
- See in the settings the space that your data takes, by type, and how much is left for documents
- Choose the currency of prices in the settings: euros or US dollars
- Use your own OpenRouter API key for the AI, see the price and the tokens of the month, and set a monthly limit, in the new AI section of the settings
- Let the health agent look at the images of documents in a discussion: scans, X-rays, photos and PDF pages
- Import the images of an MRI, CT scan, X-ray or ultrasound from a CD, anonymized in the browser, with nothing to install
- See every event of the timeline in the calendar, not only appointments, and filter them by type
- See the calendar by week or by 3 days, with each event at its time
- Collapse the left menu with a button or Ctrl+B
- Expand a metric to see its chart in detail, with its lowest, highest, average and latest values
- Connect Oura to import sleep, readiness, stress, activity, heart rate, fitness, blood oxygen, workouts, sessions, tags and profile
- List once an activity that two trackers recorded
- Connect Withings to import body composition, blood pressure, cardiovascular health, nerve health and temperature
- Choose, for each metric, which source is shown when Garmin, Oura or Withings have it
- Link a symptom to activities
- Show the Garmin title, the calories, an icon per sport and a link to Garmin Connect on each imported activity
- Import sleep, weight and all sport activities from Garmin, for the charts, the timeline and the health agent
- Add agent option sections and progress handling
- Init the app

### Changed

- Show in the server logs which account signs in and which sessions are refused, with the account and the IP address hashed
- Improve the consents description
- The AI no longer uses the OpenRouter key of the server (`OPENROUTER_API_KEY`): each user must save their own in the settings
- Replace the logo with the new Corpus icon on the sign-in page, in the left menu, in the browser tab and on the iOS home screen
- Rename Appointments to Calendar in the left menu, and fit the whole calendar in the window
