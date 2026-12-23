# Security Requirements — FastAPI + React app handling personal data

Audience: an LLM (or developer) writing code for this project.
Keywords MUST / MUST NOT / SHOULD are used in the RFC 2119 sense.
If a requirement conflicts with a feature request, STOP and ask. Never silently weaken a control to make code or tests pass.

## 0. Reference standards (the baseline this file is derived from)

| Standard | Use |
|---|---|
| OWASP ASVS 5.0.0 (May 2025) | Verification checklist. Target **Level 2** as baseline for an app with personal data (project decision; ASVS does not impose a level). |
| OWASP Top 10:2025 | Risk awareness list: A01 Broken Access Control, A02 Security Misconfiguration, A03 Software Supply Chain Failures, A05 Injection, A09 Logging & Alerting Failures, A10 Mishandling of Exceptional Conditions (plus Cryptographic Failures, Insecure Design, Authentication Failures, Software/Data Integrity Failures). |
| OWASP API Security Top 10 (2023) | API-specific risks (BOLA, mass assignment, excessive data exposure, rate limiting). |
| NIST SP 800-63B-4 (final, July 2025) | Authentication and federation guidance (MFA, session management). |
| OWASP Cheat Sheet Series | Implementation details (Session Management, CSRF, CSP, Logging, Secrets Management). |
| GDPR (if any EU/EEA user) | Legal obligations on personal data (see section 9). |

## 1. Authentication

1. Authentication is delegated to Google OAuth (OIDC). There is NO password login: the app MUST NOT store, hash, or handle user passwords, and MUST NOT implement password reset or email verification flows.
2. MUST NOT invent cryptography or an auth protocol. Use a maintained OIDC library.
3. OIDC: use the authorization code flow with PKCE, validate `state` and `nonce`, verify the ID token (`iss`, `aud`, `exp`, signature), and request only the minimum scopes needed.
4. MFA: rely on the identity provider's MFA. Make MFA mandatory for admin accounts (enforce via the provider or by checking the `amr`/`acr` claims). Preferably support passkeys (phishing-resistant).
5. Brute-force and abuse protection: rate-limit the login and OAuth callback endpoints per IP and per account, with progressive backoff.
6. Stored third-party credentials (e.g. OAuth and tracker access tokens) MUST be encrypted (see section 7) and revocable by the user.

## 2. Sessions and tokens

1. Preferred: server-side session or short-lived JWT access token (5-15 min) + rotating refresh token.
2. Browser tokens MUST live in cookies with `HttpOnly; Secure; SameSite=Lax|Strict` (use `__Host-` prefix when possible). MUST NOT store tokens in `localStorage`/`sessionStorage` or expose them to JavaScript.
3. Refresh tokens: rotate on every use, detect reuse (revoke the whole family), store only a hash server-side, restrict cookie `Path` to the refresh endpoint.
4. JWT validation (use `PyJWT`): pin allowed algorithms explicitly (never trust the `alg` header, never accept `none`), verify `exp`, `iss`, `aud`, `nbf`. Keys from env/secret manager, never hard-coded. Support key rotation (`kid`).
5. CSRF: since auth uses cookies, state-changing requests (POST/PUT/PATCH/DELETE) MUST be protected: `SameSite` + verify `Origin`/`Referer` + CSRF token (double-submit or synchronizer). Never perform state changes on GET.
6. Logout MUST invalidate the session/refresh token server-side.

```python
response.set_cookie(
    "refresh_token", token,
    httponly=True, secure=True, samesite="strict",
    path="/auth/refresh", max_age=REFRESH_TTL_SECONDS,
)
```

## 3. Authorization (OWASP A01 — the #1 risk)

1. **Deny by default.** Every route MUST declare its auth requirement through a shared FastAPI dependency (`Depends(get_current_user)`); no unauthenticated route unless explicitly listed as public.
2. **Object-level authorization on every data access.** Always scope queries by the authenticated user/tenant. The user id MUST come from the verified token, never from the request body, path or query.
3. Role/permission checks live server-side in one central place. The React app hiding a button is UX, not security.
4. Prevent mass assignment: separate Pydantic schemas for input and output, `model_config = ConfigDict(extra="forbid")` on input models, never pass `request.dict()` straight into the ORM.
5. Prevent excessive data exposure: every route sets `response_model` (an explicit output schema). Never return ORM objects, password hashes, internal ids/flags or other users' data.
6. Use unguessable identifiers (UUIDv4/v7) for public ids, but still enforce ownership checks.

```python
# Good: ownership enforced in the query itself
stmt = select(Document).where(Document.id == doc_id, Document.owner_id == user.id)
doc = (await session.execute(stmt)).scalar_one_or_none()
if doc is None:
    raise HTTPException(404)  # same answer for "missing" and "not yours"
```

## 4. Input handling and injection (A05)

1. Validate everything with Pydantic v2 (types, `min_length/max_length`, regex, enums, `Field(ge=, le=)`). Bound list sizes and pagination (`limit` max).
2. Database: SQLAlchemy ORM/Core with bound parameters only. MUST NOT build SQL by string concatenation/f-strings. Same rule for NoSQL, LDAP, shell and templates.
3. MUST NOT call `subprocess` with `shell=True`, `eval`, `exec`, `pickle.loads` or `yaml.load` on untrusted data (use `yaml.safe_load`).
4. File uploads: allowlist extensions **and** verify content type by magic bytes, cap size (reject early), randomize stored file names, store outside the web root/in object storage, never serve user files inline from the app origin, scan if feasible.
5. Outbound requests from user-supplied URLs (SSRF): allowlist hosts, block private/link-local/metadata IP ranges, no redirects by default.
6. Limit request body size and set timeouts at the reverse proxy and server.

## 5. React front end

1. Never use `dangerouslySetInnerHTML` unless the HTML is sanitized with DOMPurify. No `eval`/`new Function`. Validate URL schemes before rendering `href`/`src` (block `javascript:`).
2. No secrets in the bundle: every `VITE_*`/`REACT_APP_*` variable is public. Disable source maps in production builds.
3. Do not keep personal data longer than needed in client state/storage; clear on logout. No personal data in URLs, query strings or analytics events.
4. Add a strict **Content-Security-Policy** (no `unsafe-inline`/`unsafe-eval`, use nonces/hashes) and set `frame-ancestors 'none'`.
5. Third-party scripts: avoid; if needed, pin version and use Subresource Integrity.
6. Treat all API data as untrusted when rendering. Handle 401/403 centrally (redirect to login, never leak details).

## 6. Transport, headers, CORS, config (A02)

1. HTTPS everywhere, TLS 1.2 minimum (1.3 preferred), HSTS (`max-age=31536000; includeSubDomains`). Terminate TLS at the proxy/ingress; redirect HTTP to HTTPS.
2. Security headers (middleware or reverse proxy): `Content-Security-Policy`, `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin` (or stricter), `Permissions-Policy`, `Cache-Control: no-store` on responses containing personal data.
3. CORS: explicit origin allowlist via `CORSMiddleware`. MUST NOT use `allow_origins=["*"]` together with credentials. Restrict methods and headers.
4. `TrustedHostMiddleware` with the real hostnames.
5. Production: debug off, no stack traces to clients, disable or protect `/docs`, `/redoc`, `/openapi.json`.
6. Configuration via `pydantic-settings` from environment/secret manager. Secrets MUST NOT be committed, baked in images, logged, or given default values in code. Separate secrets per environment.
7. Run containers as non-root, minimal base image, read-only filesystem when possible, no privileged mode. Database not exposed publicly; DB user has least privilege (no superuser, no DDL at runtime). Network policies between services.

## 7. Data protection

1. Data minimization: collect only what a feature needs; document each personal-data field and its purpose and retention.
2. In transit: TLS also between services/DB when crossing a network boundary.
3. At rest: encrypt DB volumes and backups. Extra-sensitive fields (health, ID, etc.) get application-level encryption with keys from a KMS/secret manager (AES-256-GCM via `cryptography`, unique nonce per encryption, key rotation plan). Keys MUST NOT live next to the data.
4. Never log personal data, tokens, passwords, or full request bodies. Mask emails/ids in logs. Do not put personal data in URLs (they end up in logs).
5. Backups: encrypted, access-controlled, restore tested, retention aligned with deletion policy.
6. Implement retention/deletion jobs; support export and erasure of a user's data (see section 9).
7. Use `secrets` (not `random`) for anything security-sensitive. Use timezone-aware UTC timestamps.

## 8. Errors, logging, monitoring (A09, A10)

1. Fail closed: on any error in an auth/authorization check, deny.
2. Global exception handlers return generic messages with a correlation id; details go only to server logs. Never leak SQL errors, paths or stack traces.
3. Log security events as structured JSON: login success/failure, MFA events, permission denied, token reuse, admin actions, data export/deletion. Include timestamp, user id, source IP, correlation id. Never log secrets/PII.
4. Logs are append-only/centralized, access-restricted, and have alerts on anomalies (spikes of 401/403/429, refresh-token reuse).
5. Handle resource exhaustion: timeouts, pagination caps, rate limits (`slowapi` or at the gateway), request size limits, bounded concurrency.

## 9. Privacy / GDPR (applies if you have EU/EEA users — not legal advice, validate with a DPO/lawyer)

1. Privacy by design and by default (Art. 25); security of processing appropriate to risk (Art. 32).
2. Lawful basis per processing purpose; record consent (what, when, version of the text) and make withdrawal as easy as giving it. Privacy policy matches what the code really does.
3. Data-subject rights implemented as features: access, rectification, erasure, portability (machine-readable export), objection.
4. Breach process: detect, document, and notify the supervisory authority within 72 hours when required (Art. 33).
5. Keep a record of processing activities; run a DPIA for high-risk processing; sign DPAs with every processor (hosting, email, analytics). Prefer EU hosting or valid transfer mechanisms.

## 10. Software supply chain (A03)

1. Lock dependencies (`uv.lock`/`poetry.lock`/`pip-tools` with hashes; `package-lock.json` + `npm ci`). Pin base images by digest.
2. Add only well-known, maintained packages; verify the exact name (typosquatting). Do not add a dependency for something trivial.
3. CI MUST run: `pip-audit`, `npm audit` (or Trivy/OSV-Scanner), secret scanning (`gitleaks`), SAST (`bandit`, `semgrep`), container scan (Trivy). Dependabot/Renovate enabled. Generate an SBOM.
4. CI/CD hardening: least-privilege tokens, protected main branch, mandatory review, signed/ pinned actions, no secrets printed in logs.

## 11. Testing and definition of done

A feature touching user data is NOT done until:

- [ ] Route requires authentication (or is explicitly documented as public).
- [ ] Authorization tested: user A cannot read/modify/delete user B's objects (negative tests, expecting 403/404).
- [ ] Input and output schemas explicit; extra fields rejected; sizes bounded.
- [ ] No personal data or secrets in logs, URLs, error messages or front-end storage.
- [ ] Rate limit on sensitive endpoints (login, OAuth callback, MFA, search/export).
- [ ] Security headers and CORS verified in a test.
- [ ] Linters and scanners (bandit, semgrep, pip-audit, npm audit, gitleaks) pass with no new findings.
- [ ] New personal-data fields documented (purpose, retention, deletion/export path).

## 12. Behaviour rules for the coding LLM

1. Never output real-looking credentials, keys or default passwords; use environment variables and `.env.example` with empty values.
2. Never disable TLS verification, CSRF, CORS restrictions or auth "temporarily" or "for tests". Use test fixtures/dependency overrides instead.
3. If unsure about a security decision, say so and ask, rather than guessing. Prefer a maintained library to custom code.
4. When generating a new endpoint, always produce together: the auth dependency, the ownership-scoped query, input/output schemas, and negative tests.
5. After each change, list which requirements above were touched and how they were satisfied.
