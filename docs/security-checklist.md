# Security Requirements Checklist (summary of ./docs/security-guidelines.md)

The guidelines are mandatory (MUST / MUST NOT in the RFC 2119 sense). If a requirement conflicts with a feature request, STOP and ask; never weaken a control to make code or tests pass. Key points for corpus:

- **Baseline:** OWASP ASVS 5.0 Level 2, OWASP Top 10:2025, OWASP API Security Top 10, GDPR.
- **Authentication:** Google OAuth (OIDC) only, no custom auth or cryptography. No password login. MFA is mandatory for admin accounts.
- **Sessions:** tokens live in `HttpOnly; Secure; SameSite` cookies, never in `localStorage`/`sessionStorage`. Refresh tokens rotate on every use and are stored hashed. CSRF protection on all state-changing requests. Logout invalidates the session server-side.
- **Authorization:** deny by default, via a shared FastAPI dependency on every route. Every query is scoped to the authenticated user (user id comes from the verified token, never from the request). Shared access (doctor/coach) is checked server-side per object. Return the same 404 for "missing" and "not yours".
- **Schemas:** separate Pydantic input/output schemas, `extra="forbid"` on inputs, explicit `response_model` on every route, bounded sizes and pagination.
- **Injection:** SQLAlchemy with bound parameters only, no `shell=True`, `eval`, `pickle`, or unsafe YAML.
- **File uploads (documents, DICOM, images):** allowlist extensions, verify content by magic bytes, cap size, randomize stored file names, store in encrypted object storage, never serve user files inline from the app origin.
- **Front end:** no `dangerouslySetInnerHTML` without DOMPurify, no secrets in the bundle, no source maps in production, strict CSP (no `unsafe-inline`/`unsafe-eval`), no health data or identifiers in URLs, query strings, or analytics events. Clear client state on logout.
- **Transport and headers:** HTTPS only (TLS 1.2+, HSTS), security headers, explicit CORS allowlist (never `*` with credentials), and `Cache-Control: no-store` on every response containing health data. `/docs`, `/redoc`, and `/openapi.json` are disabled or protected in production.
- **Encryption:** application-level AES-256-GCM via `cryptography`, unique nonce per encryption, keys in a KMS/secret manager (never next to the data), with a key rotation plan. Backups are encrypted and restores are tested.
- **Secrets and config:** `pydantic-settings` from the environment, no default secrets in code, `.env.example` with empty values only.
- **Logging:** structured JSON security events (login, permission denied, token reuse, data export/deletion, share/revoke) with correlation id, never PII or health data. Fail closed on any error in an auth check.
- **GDPR:** privacy by design, recorded consent (what, when, text version), access/rectification/erasure/portability implemented as features, 72-hour breach notification process, DPIA (health data is a special category), DPAs with every processor including AI providers, and EU hosting preferred.
- **Supply chain:** locked dependencies, CI runs `pip-audit`, `npm audit`, `gitleaks`, `bandit`, `semgrep`, and Trivy.

## Definition of done for any feature touching user data

- Route requires authentication (or is explicitly documented as public).
- Authorization tested: user A cannot read, modify, or delete user B's data (negative tests expecting 403/404).
- Input and output schemas are explicit, extra fields are rejected, and sizes are bounded.
- No personal data or secrets in logs, URLs, error messages, or front-end storage.
- Rate limit on sensitive endpoints (login, sharing, export, upload, agent analysis).
- Security headers and CORS verified in a test.
- Linters and scanners pass with no new findings.
- New personal-data fields are documented (purpose, retention, deletion/export path).

## Rules for coding agents

- Never output real-looking credentials, keys, or default passwords.
- Never disable TLS verification, CSRF, CORS restrictions, or auth "temporarily" or "for tests"; use fixtures and dependency overrides.
- When unsure about a security decision, say so and ask.
- A new endpoint always comes with the auth dependency, the ownership-scoped query, input/output schemas, and negative tests.
- After each change, list which security requirements were touched and how they were satisfied.
