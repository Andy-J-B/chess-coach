# Chess Helper frontend

React 18 + Vite + TypeScript UI for syncing games, reviewing analysis, viewing skill/weakness
dashboards, and solving generated drills.

## Quick start

```bash
npm install
npm run gen:api          # generate src/api/schema.d.ts from the backend OpenAPI snapshot
cp .env.example .env.local
npm run dev              # http://localhost:5173
```

To run the whole UI against MSW fixtures (no backend needed), set `VITE_USE_MOCKS=true` in
`.env.local` before starting the dev server. The mock dataset includes the `demo` user, ten games,
one fully annotated game, skills/weaknesses, and eight drills.

## Scripts

| Command                 | Purpose                                              |
| ----------------------- | ---------------------------------------------------- |
| `npm run dev`           | Vite dev server with `/api` proxy to `:8000`         |
| `npm run build`         | Typecheck + production build                         |
| `npm run typecheck`     | `tsc --noEmit`                                       |
| `npm run lint`          | ESLint (zero warnings)                               |
| `npm run format`        | Prettier for `src/**`                                |
| `npm run test`          | Vitest component tests (MSW-backed)                  |
| `npm run e2e`           | Playwright smoke test (starts Vite with mocks)       |
| `npm run gen:api`       | Regenerate types from `backend/tests/fixtures/openapi.json` |
| `npm run gen:api:live`  | Regenerate types from a running backend              |

## Notes

- All engine numbers come from the API. The client uses `chess.js` only for legal-move validation
  and PGN/FEN handling.
- `src/api/schema.d.ts` is generated and gitignored; run `npm run gen:api` after changing the
  backend contract.
- Playwright needs a browser once: `npx playwright install chromium`.
