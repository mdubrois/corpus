<!-- Never put real health data, names, API keys or other secrets here, nor in screenshots. -->

## What changes

<!-- What it does for the user, and why. -->

Closes #

## Expected Version

- [ ] Major
- [ ] Minor
- [ ] Patch

## How it was tested

<!-- What you ran or tried by hand, and what is left to check. CI runs the linters and the tests. -->

## Screenshots

<!-- For a change in the interface, with made-up data. Delete this section otherwise. -->

## Checklist

<!-- Check what is done, and delete the lines that do not apply. -->

- [ ] `CHANGELOG.md` is updated, under Unreleased
- [ ] Texts are in every language (`en` and `fr`)
- [ ] The documentation is updated

If it touches user data ([definition of done](https://github.com/mdubrois/corpus/blob/main/docs/security-checklist.md#definition-of-done-for-any-feature-touching-user-data)):

- [ ] Routes need a session, and a test shows that a user cannot reach the data of another
- [ ] Inputs are bounded and refuse unknown fields, and sensitive routes have a rate limit
- [ ] No health data, identifier or secret is in logs, URLs, error messages or browser storage
- [ ] New personal data is in `docs/data-inventory.md`, encrypted, and in the export and the deletion
- [ ] `CONSENT_TEXT_VERSION` is bumped in the backend and the frontend if a consent text changed
