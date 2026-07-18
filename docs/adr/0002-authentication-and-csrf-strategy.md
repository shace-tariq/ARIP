# ADR 0002: Authentication token & CSRF strategy

- **Status:** Accepted
- **Date:** 2026-07-19
- **Relates to:** ARCHITECTURE.md §13, §14

## Context

The platform is an API-first SPA (Next.js) talking to a FastAPI backend. We
need session semantics that are resistant to both XSS (token theft) and CSRF
(forged authenticated requests), without a stateful server session store.

## Decision

### Token model
- **Access token**: short-lived JWT (default 15 min), returned in the JSON
  response body and held **in memory** by the browser client. It is sent as
  `Authorization: Bearer <token>`. Because it is never written to
  `localStorage` or a cookie, it is not readable by injected script at rest
  and is not attached automatically by the browser.
- **Refresh token**: opaque high-entropy value delivered **only** as a cookie
  with `HttpOnly`, `Secure` (in production), `SameSite=Strict`, and
  `Path=/api/v1/auth`. Only a SHA-256 hash is stored server-side. It is
  **rotated on every use** with reuse detection (replaying a revoked token
  revokes the whole token family — see §14).

### Why this resists CSRF
CSRF attacks abuse **ambient credentials** — cookies the browser attaches
automatically to cross-site requests. Our defense is layered:

1. **The access token is not a cookie.** Authenticated API calls
   (`/candidates`, `/jobs`, …) authorize via the `Authorization` header, which
   the browser never adds automatically on a cross-site request. A forged
   `<form>` or image request therefore cannot carry it → no CSRF surface on
   the authenticated API.
2. **The refresh cookie is `SameSite=Strict`.** The browser will not send it
   on any cross-site navigation or request, so an attacker's site cannot drive
   the `/api/v1/auth/refresh` endpoint using the victim's cookie.
3. **Scoped cookie path.** The refresh cookie is only sent to
   `/api/v1/auth/*`, minimizing where it is ever transmitted.
4. **CORS allowlist with credentials.** `allow_credentials=true` is paired
   with an explicit origin allowlist (never `*`), so only the trusted frontend
   origin can make credentialed requests.

### Defense in depth (planned)
If a future requirement forces relaxing `SameSite` (e.g. cross-subdomain
flows), we will add a **double-submit CSRF token** to the refresh/logout
endpoints: a non-HttpOnly `csrf` cookie mirrored in an `X-CSRF-Token` header,
verified server-side. This is not required under the current
`SameSite=Strict` design and is intentionally deferred.

### XSS posture
The refresh token (the long-lived secret) is `HttpOnly` and thus not readable
by script. The access token is in memory and short-lived. Standard XSS
mitigations (framework escaping, CSP at the edge, dependency scanning) remain
the primary control; these token choices limit the blast radius if XSS occurs.

## Consequences
- No server-side session store; horizontal scaling stays trivial.
- A page reload loses the in-memory access token and transparently restores
  the session via the refresh cookie (`restoreSession`).
- The refresh endpoint is the single most security-sensitive route and is rate
  limited and audited.
