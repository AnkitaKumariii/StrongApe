# StrongApe — Known Problems & Technical Debt

> **Last updated:** 2026-07-10  
> **Purpose:** Tracking high-impact known issues and a summary of resolved architectural debt.

---

## 🔴 High-Impact Open Issues

### 1. No Message Pagination (Performance Risk)
- **Location:** `backend/app/services/chat.py` / `src/lib/useChat.ts`
- **Description:** Loading a thread fetches *all* messages at once. `list_threads` also eagerly loads all messages for all threads just to compute `unread_count` and `last_message` in Python memory.
- **Fix:** Implement cursor-based pagination for `get_thread_messages()` and replace ORM eager loading in `list_threads()` with SQL subqueries for unread counts.

### 2. Media Uploads Silent Fallback (Broken State)
- **Location:** `backend/app/routes/posts.py`
- **Description:** If Supabase Storage fails, uploads silently fall back to the local filesystem. These images are only accessible by the uploading machine, appearing broken to everyone else.
- **Fix:** Remove local fallback entirely. If Supabase fails, throw a hard 500 error.

### 3. Long-Lived DB Session in WebSockets
- **Location:** `backend/app/routes/ws_chats.py`
- **Description:** The WebSocket message loop holds a single `AsyncSessionLocal` open for the entire connection lifetime, tying up the connection pool and risking transaction isolation bloat.
- **Fix:** Open a fresh DB session per-message event instead of wrapping the `while True` loop.

### 4. No Client-Side WebSocket Heartbeat
- **Location:** `src/lib/useChat.ts`
- **Description:** The client never pings the server. If the network drops silently (e.g., mobile wifi switch, laptop sleep), the connection stays "open" indefinitely without receiving messages.
- **Fix:** Implement a 30s client-side `ping` interval and auto-reconnect if no `pong` is received.

---

## ✅ Resolved Architectural Debt (Summary)

*In July 2026, 53 discrete WebSocket and Presence issues (P-EXT-01 to P-EXT-53) were resolved. Below is the high-level summary of those improvements:*

### Presence System Rewritten to Redis ZSETs
Migrated presence tracking from naive in-memory sets/Hashes to a fully multi-worker safe Redis Sorted Set (`ZSET`). Replaced raw counters with strictly idempotent `connection_id`s, solving multi-tab offline bugs and counter underflows. Implemented true per-connection expiration scores (`time.time() + TTL`) with automatic stale key eviction.

### WebSocket Stability & Leak Prevention
Hardened the WS connect/disconnect lifecycles. Handled all Redis connection failures and initialization exceptions securely so that `manager.disconnect()` is guaranteed to execute. This completely eliminated "ghost" connections and server memory leaks during Redis outages or connection storms.

### Caching, Anti-Spam & Security
Redesigned the internal `verified_targets` cache to prevent thread membership probing (a major DoS vector) by caching both positive and negative checks. Protected memory by bounding the cache to a max size of 100 entries and strictly using `time.monotonic()` to prevent NTP skew expiration failures.

### Instant Real-Time Responsiveness
Reduced frontend WebSocket polling dependency by introducing instant server-side broadcasting. When a user connects or disconnects, the server instantly pushes a presence payload to active listeners in the thread, dropping UI sync latency from 15 seconds to under 100ms.

### Resilient Startup & Fast-Fail
Made Redis strictly mandatory in production (`DEBUG=False`) but optional for local development. Configured short 3.0s connection timeouts and strict `REDIS_URL` validation so misconfigured containers crash instantly with actionable logs, preventing the API from silently degrading into a broken state.
