# Find nearby people: research and implementation plan

Research done 2026-12-19 against `main` at `ff748f4`. No code was changed; this is a plan only.

**Recommendation:** rebuild Nearby around one idea: snap every user's location to a grid cell of about 1 km when it is saved, and only ever show distance ranges.

## How it works today

- Users type their latitude and longitude by hand on the Profile page (`src/pages/Profile.tsx`). The backend does not validate the range, so a value like `lat=999` is accepted, and users can place themselves anywhere.
- The search loads every user with a location and computes haversine distances in Python (`backend/app/services/user.py:59-98`). There is no radius cap, no result limit and no index.
- Distances are returned rounded to 10 m. The `settings.privacy` field exists but no code reads it. Blocked users are not excluded. The leaderboard also exposes other users' exact coordinates (it uses `UserOut` instead of a public schema).
- Infrastructure: SQLite by default and in tests, plain Postgres 15 in Docker. PostGIS is not installed and there are no migrations (schema is created with `create_all`).
- Frontend gaps: `Nearby.tsx` uses `Card` without importing it, which breaks the filter and empty-state panels, and the PRD's "message from Nearby" button is not built.

## Why snapping matters

Researchers defeated apps that only rounded displayed distances, such as Bumble and Hinge, and located users to about 2 m ([USENIX Security 2024, reported by TechCrunch](https://techcrunch.com/2024/07/31/bumble-and-hinge-allowed-stalkers-to-pinpoint-users-locations-down-to-2-meters-researchers-say)). They spoofed their own position and watched when the displayed distance changed. The fix those apps adopted was to snap locations to a grid before computing distances. Adding random noise per request does not help, because averaging repeated requests cancels it out.

## Plan

1. **Consent.** Add a Nearby visibility setting, off by default. It is reciprocal: only visible users can search. Turning it off deletes the stored location.
2. **Location capture.** Use the browser Geolocation API instead of typed coordinates. The server rejects out-of-range values and impossible travel speeds, allows a few updates per hour, stores only the snapped cell centre plus `location_updated_at`, and discards the raw coordinates.
3. **Search.** Cap the radius at 50 km (default 10 km), return 20 to 50 results per page, and exclude blocked users (both directions), hidden users, inactive users and locations older than about 7 days. Return only a label such as "<1 km", "1-5 km" or "5-10 km", shuffled within each range, and never coordinates.
4. **Query.** Start with indexed snapped lat/lon columns and a bounding-box prefilter, then haversine in Python. This works on SQLite and Postgres, so existing tests keep running. Move to PostGIS (`ST_DWithin`) only if the user base grows.
5. **Rate limits.** Add `slowapi` backed by the existing Redis, for example 30 searches per hour per user.
6. **Clean-up.** Switch the leaderboard to the public user schema, fix the `Card` import in `Nearby.tsx`, and add the "message" button.
7. **Tests.** Assert that responses never contain coordinates, that the radius cap holds, that opted-out and blocked users are excluded, and that probing from many spoofed positions cannot narrow anyone down beyond their cell.

## Files that would change

- Backend: user model, schemas, service, controller and routes; `backend/requirements.txt` (slowapi).
- Frontend: `Nearby.tsx`, `Profile.tsx`, `Dashboard.tsx`, `Messages.tsx`, `UserCard.tsx`.
- Existing databases need a small migration or manual schema change for the new columns.

Suggested delivery: one PR.
