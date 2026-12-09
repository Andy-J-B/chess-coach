# 11 — Accounts, Authentication & Sessions

**Depends on:** 00, 07 (API/jobs), 09 (schema/migrations)
**Owns:** `backend/app/auth/` (new), `accounts` / `user_sessions` tables, auth routers, frontend auth pages and context

**Status:** planned. Nothing in this plan is implemented yet.

## Goal

Turn the current anonymous username lookup into a real multi-user product:

- A person can sign up, log in, log out and stay logged in across refreshes.
- An account owns one Chess.com player profile and all derived data (games, moves,
  tags, scores, weaknesses, scenarios, attempts, coach cache).
- Existing anonymous data is preserved and attached to the first account that
  claims that Chess.com username — no re-fetch and no duplicate rows.
- No account can read or mutate another account's data.

This plan deliberately does **not** change any deterministic analysis, scoring,
tagging or scenario rule.

## Current state

- `users` is both the player and the account:
  `users(id, chesscom_username UNIQUE, created_at, last_synced_at)`.
- Every API route takes `{username}` from the URL and trusts it. There is no
  authentication or authorization.
- The frontend stores the username in `localStorage` and calls public routes.
- `sync_user` is single-flight per user, but any caller can enqueue it.
- `backend/app/api/deps.py` has `require_user` but it only checks existence.

## Decision: add `accounts`, keep `users` as the player

Do not overload `users`. Keeping it as the analysis root means every existing
foreign key (`games`, `skill_scores`, `weakness_profiles`, `scenarios`,
`scenario_attempts`) stays valid and the migration is non-destructive.

```sql
accounts (
  id              PK,
  user_id         FK users.id UNIQUE NULL,   -- null until a Chess.com player is linked
  email           TEXT UNIQUE NOT NULL,      -- stored lowercase
  password_hash   TEXT NOT NULL,             -- Argon2id encoded string
  display_name    TEXT NULL,
  is_active       BOOLEAN NOT NULL DEFAULT true,
  email_verified_at TIMESTAMPTZ NULL,
  last_login_at   TIMESTAMPTZ NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
)

user_sessions (
  id           PK,
  account_id   FK accounts.id ON DELETE CASCADE,
  token_hash   TEXT UNIQUE NOT NULL,         -- sha256(opaque random token)
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at   TIMESTAMPTZ NOT NULL,
  revoked_at   TIMESTAMPTZ NULL,
  user_agent   TEXT NULL,
  ip_hash      TEXT NULL                     -- privacy-preserving audit only
)
```

Why a separate table:

- Existing anonymous `users` rows are not rewritten and keep their IDs.
- One account maps to one player (`accounts.user_id` is UNIQUE). Two accounts
  cannot attach to the same Chess.com username.
- Sessions can be revoked without touching player data.
- Account deletion can be handled independently from analysis data retention.

## Linking an existing player

Signup is `email + password + chesscom_username`.

1. Normalize the username to lowercase.
2. Validate it with the existing Chess.com client (`GET /player/{username}`).
   A 404 becomes a field error, not a 500.
3. If a `users` row already exists and is unclaimed, attach it:
   `accounts.user_id = users.id`. The new account immediately sees all existing
   games, scores and drills.
4. If the row is already claimed, return `409 player_already_claimed`.
5. If no row exists, create the `users` row now (no games yet) and attach it.
6. Do **not** fetch games during signup. Enqueue the first sync after login
   (plan 12).

Chess.com data is public, so "claiming" is a product policy, not proof of
ownership. MVP policy: the first account to claim a username owns it; support
can transfer later. Optional abuse reduction (not MVP): require a short token in
the Chess.com profile bio/location before claiming an existing row.

## Password and session security

- Hash passwords with **Argon2id** (`argon2-cffi`), unique salt per password.
  Verify with the library's constant-time helper.
- Minimum password length 10; reject obviously weak passwords. A breached
  password check can be added later.
- Login rate limit per IP and per email. The current in-process limiter is fine
  for one API process; plan 12/ops can move it to the database or a shared
  store when there are multiple API instances.
- Unknown email still runs a dummy hash verification so timing does not reveal
  whether the email exists.
- Session token: 32 random bytes, returned only in an `HttpOnly` cookie. Store
  only `sha256(token)` in `user_sessions`.
- Cookie flags: `HttpOnly`, `Secure` in production, `SameSite=Lax`, `Path=/`,
  `Max-Age=30 days`. Sliding refresh at most once per hour.
- Logout sets `revoked_at` and clears the cookie.
- CSRF: `SameSite=Lax` plus a double-submit token for state-changing requests
  (CSRF cookie readable by JS + `X-CSRF-Token` header checked by dependency).
- Never put tokens in `localStorage` or `sessionStorage`.
- In dev, `VITE_API_URL` and the frontend are different ports but same site;
  CORS must use `allow_credentials=True` with the exact `FRONTEND_ORIGIN`.

## API surface

```text
POST /api/auth/signup   {email, password, chesscom_username}
                        -> 201 {account, player}
POST /api/auth/login    {email, password}
                        -> 200 {account, player} + Set-Cookie
POST /api/auth/logout   -> 204 + clear cookie
GET  /api/auth/me       -> {account, player}
```

Errors use the existing RFC 7807-style `AppError` shape:

| Code | Meaning |
|---|---|
| `unauthenticated` | No/expired session |
| `forbidden` | Authenticated but not the owner |
| `email_taken` | Email already registered |
| `player_already_claimed` | Chess.com username already linked |
| `invalid_chesscom_username` | Chess.com lookup failed |

### Authorization

- Add `get_current_account` and `get_current_player` dependencies in
  `app/api/deps.py`.
- Add canonical `/api/me/...` routes that resolve the player from the session:
  `/api/me/games`, `/api/me/skills`, `/api/me/weaknesses`, `/api/me/summary`,
  `/api/me/sync`, `/api/me/scenarios`, `/api/me/drills`.
- Keep `/api/users/{username}/...` temporarily for the public `demo` account
  and for backwards compatibility. If kept for real users, require that the
  path username is the current account's player; otherwise `403`.
- `GET /api/jobs/{job_id}` must check that `job.user_id` belongs to the caller.
- Never trust a username from a request body or query when the session already
  identifies the player.

## Migration

`backend/alembic/versions/0003_accounts_and_sessions.py`:

- Create `accounts` and `user_sessions`.
- Create the unique and lookup indexes described above.
- Do not alter or delete existing `users` rows.
- Update the migration drift test.

## Frontend

- `src/auth/AuthProvider.tsx` with `me`, `login`, `signup`, `logout`.
- New pages `/login` and `/signup`; protected `DashboardPage`,
  `GameReviewPage` and `DrillsPage`.
- On 401, redirect to `/login` with a `next` path.
- After login/signup, navigate to `/u/<chesscom_username>` and start the
  post-login sync status flow from plan 12.
- Account menu shows email and logout. `localStorage` may keep a UI hint, but it
  is no longer the source of truth.
- `src/api/client.ts` must send `credentials: "include"` and the CSRF header.
- MSW handlers cover signup, login, logout and 401.

## Tests

- Unit: Argon2 hash/verify, token generation/hash, session expiry, CSRF check.
- Integration: signup → login → `me` → logout; duplicate email; claim existing
  player preserves games/IDs; claimed player rejected; cross-user access
  forbidden; job ownership; migration drift.
- Frontend: login/signup validation, protected redirect, logout, 401 handling.

## Acceptance criteria

- A new user can sign up, log in, refresh the page and still be logged in.
- An existing anonymous player is attached on first claim with no duplicate
  games, moves, scores or scenarios.
- One account cannot read another account's games, skills, drills or jobs.
- Logout invalidates the session server-side.
- No password or raw session token is stored in plaintext or in browser storage.
- OpenAPI snapshot and frontend `schema.d.ts` are regenerated; `make lint` and
  the auth tests pass.
