/**
 * useChat — Real-time chat hook with optimistic UI and graceful fallback.
 *
 * Manages the full lifecycle of a WebSocket connection for a given thread:
 *  - Opens a WS connection when threadId changes.
 *  - Reconnects with exponential back-off, gives up after a few failed attempts
 *    (status "failed"), and can be restarted with `reconnect()`.
 *  - Pushes received messages and deletions directly into state.
 *  - Optimistic UI: messages appear instantly on send; reconciled by client id
 *    when the server echo arrives; marked failed (with the reason) when the
 *    server rejects them or no confirmation arrives in time.
 *  - Tracks recipient online/offline presence via WS presence_check messages.
 */

import { useState, useEffect, useRef, useCallback } from "react";
import { api } from "@/lib/api";

export interface Message {
  id: number;
  thread_id: number;
  sender_id: number;
  content: string;
  is_read: boolean;
  created_at: string;
  /** Present only on optimistic (not-yet-confirmed) messages. */
  optimisticId?: string;
  /** True while waiting for server confirmation. */
  pending?: boolean;
  /** True if the message could not be delivered. */
  failed?: boolean;
  /** Why it failed, when the server said. */
  error?: string;
}

export type WsStatus = "connecting" | "connected" | "reconnecting" | "closed" | "failed";

/** Same limit as the server's ChatMessageCreate.content. */
export const MAX_MESSAGE_LENGTH = 2000;

/** Derive the WebSocket base URL from env or window.location (proxy mode). */
function getWsBase(): string {
  const apiUrl = import.meta.env.VITE_API_URL as string | undefined;
  if (apiUrl) {
    return apiUrl.replace(/^http/, "ws").replace(/\/$/, "");
  }
  // Vite proxy mode: connect to the same host, Vite's /ws rule forwards it
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}`;
}

const WS_BASE = getWsBase();
const MAX_BACKOFF_MS = 16_000;
/** Consecutive failed attempts before we stop and show "failed". */
const MAX_RETRIES = 8;
const PING_INTERVAL_MS = 30_000;
const PRESENCE_POLL_MS = 60_000;
/** A message with no confirmation after this long is shown as failed. */
const PENDING_TIMEOUT_MS = 15_000;

const mkOptId = () => `opt_${Date.now()}_${Math.random().toString(36).slice(2)}`;

function markFailed(list: Message[], optId: string, error: string): Message[] {
  return list.map((m) =>
    m.optimisticId === optId && m.pending ? { ...m, pending: false, failed: true, error } : m
  );
}

/** Put a confirmed server message in place of its optimistic copy (or append it). */
function reconcile(list: Message[], confirmed: Message, clientId?: string): Message[] {
  if (list.some((m) => m.id === confirmed.id)) {
    // Already have it (e.g. REST reply arrived first); just drop the optimistic copy.
    return clientId ? list.filter((m) => m.optimisticId !== clientId) : list;
  }
  let idx = clientId ? list.findIndex((m) => m.optimisticId === clientId) : -1;
  if (idx === -1) {
    // Frames without a client id (REST sends): match the oldest pending copy by content.
    idx = list.findIndex(
      (m) => m.pending && m.sender_id === confirmed.sender_id && m.content === confirmed.content
    );
  }
  if (idx === -1) return [...list, confirmed];
  const next = [...list];
  next[idx] = { ...confirmed };
  return next;
}

/** Fresh history from the server, keeping optimistic messages it doesn't contain yet. */
function mergeHistory(current: Message[], history: Message[]): Message[] {
  const optimistic = current.filter(
    (m) =>
      (m.pending || m.failed) &&
      !history.some((h) => h.sender_id === m.sender_id && h.content === m.content &&
        new Date(h.created_at).getTime() >= new Date(m.created_at).getTime() - 5_000)
  );
  return [...history, ...optimistic];
}

export function useChat(threadId: number | null, recipientId?: number | null) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [loadingMessages, setLoadingMessages] = useState(threadId !== null);
  const [wsStatus, setWsStatus] = useState<WsStatus>(threadId !== null ? "connecting" : "closed");
  const [recipientOnline, setRecipientOnline] = useState(false);

  // Switching chats clears the old one straight away (during render, not in an effect).
  const [shownThreadId, setShownThreadId] = useState(threadId);
  if (shownThreadId !== threadId) {
    setShownThreadId(threadId);
    setMessages([]);
    setLoadingMessages(threadId !== null);
    setWsStatus(threadId !== null ? "connecting" : "closed");
    setRecipientOnline(false);
  }

  const wsRef = useRef<WebSocket | null>(null);
  const retryCountRef = useRef(0);
  const retryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const presenceTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pendingTimersRef = useRef(new Map<string, ReturnType<typeof setTimeout>>());
  const activeThreadRef = useRef<number | null>(null);

  const recipientIdRef = useRef(recipientId);
  useEffect(() => {
    recipientIdRef.current = recipientId;
  }, [recipientId]);
  // Lets a retry timer reopen the socket without openSocket referring to itself.
  const openSocketRef = useRef<(id: number) => void>(() => {});

  const clearPendingTimer = (optId: string) => {
    const t = pendingTimersRef.current.get(optId);
    if (t) {
      clearTimeout(t);
      pendingTimersRef.current.delete(optId);
    }
  };

  /** Close the socket and stop every timer tied to it, without reconnecting. */
  const teardownSocket = useCallback(() => {
    if (retryTimerRef.current) {
      clearTimeout(retryTimerRef.current);
      retryTimerRef.current = null;
    }
    if (pingTimerRef.current) {
      clearInterval(pingTimerRef.current);
      pingTimerRef.current = null;
    }
    if (presenceTimerRef.current) {
      clearInterval(presenceTimerRef.current);
      presenceTimerRef.current = null;
    }
    const ws = wsRef.current;
    if (ws) {
      ws.onopen = null;
      ws.onmessage = null;
      ws.onerror = null;
      ws.onclose = null;
      ws.close();
      wsRef.current = null;
    }
  }, []);

  const loadHistory = useCallback(async (id: number, signal?: AbortSignal) => {
    const data = await api.get<Message[]>(`/api/chats/threads/${id}/messages`, signal ? { signal } : undefined);
    if (activeThreadRef.current === id) setMessages((prev) => mergeHistory(prev, data));
  }, []);

  // ── WebSocket lifecycle ───────────────────────────────────────────────────
  const openSocket = useCallback((id: number) => {
    const token = localStorage.getItem("token");
    if (!token) {
      setWsStatus("closed");
      return;
    }

    teardownSocket();
    setWsStatus(retryCountRef.current === 0 ? "connecting" : "reconnecting");
    setRecipientOnline(false);

    let ws: WebSocket;
    try {
      // The token goes in the subprotocol list, not the URL, so it never
      // lands in server or proxy access logs.
      ws = new WebSocket(`${WS_BASE}/ws/chats/${id}`, ["strongape.v1", `auth.${token}`]);
    } catch (e) {
      console.error("WS URL error:", e);
      setWsStatus("failed");
      return;
    }
    wsRef.current = ws;
    let opened = false;
    let pongReceived = true;

    ws.onopen = () => {
      if (activeThreadRef.current !== id || wsRef.current !== ws) return;
      const wasReconnect = retryCountRef.current > 0;
      opened = true;
      retryCountRef.current = 0;
      setWsStatus("connected");

      // Heartbeat: if the server misses a pong, treat the socket as dead.
      pingTimerRef.current = setInterval(() => {
        if (!pongReceived) {
          ws.close();
          return;
        }
        pongReceived = false;
        if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "ping" }));
      }, PING_INTERVAL_MS);

      // Catch up on anything sent while we were disconnected.
      if (wasReconnect) {
        loadHistory(id).catch((err) => console.error("Failed to refresh messages:", err));
      }
    };

    ws.onmessage = (event) => {
      if (activeThreadRef.current !== id || wsRef.current !== ws) return;
      let payload: any; // eslint-disable-line @typescript-eslint/no-explicit-any
      try {
        payload = JSON.parse(event.data as string);
      } catch {
        return; // ignore malformed frames
      }
      switch (payload?.type) {
        case "pong":
          pongReceived = true;
          break;
        case "message": {
          const confirmed: Message = payload.data;
          const clientId: string | undefined = payload.client_id;
          if (clientId) clearPendingTimer(clientId);
          setMessages((prev) => reconcile(prev, confirmed, clientId));
          break;
        }
        case "message_deleted":
          setMessages((prev) => prev.filter((m) => m.id !== payload.message_id));
          break;
        case "presence": {
          const currentRecipientId = recipientIdRef.current;
          if (currentRecipientId && payload.user_id === currentRecipientId) {
            setRecipientOnline(Boolean(payload.online));
          }
          break;
        }
        case "error": {
          const detail: string = payload.detail || "Message not delivered";
          const clientId: string | undefined = payload.client_id;
          if (clientId) {
            clearPendingTimer(clientId);
            setMessages((prev) => markFailed(prev, clientId, detail));
          } else {
            console.warn("Chat server error:", detail);
          }
          break;
        }
      }
    };

    ws.onclose = () => {
      if (activeThreadRef.current !== id || wsRef.current !== ws) return;
      wsRef.current = null;
      if (pingTimerRef.current) {
        clearInterval(pingTimerRef.current);
        pingTimerRef.current = null;
      }
      setRecipientOnline(false);

      retryCountRef.current += 1;
      // The handshake was refused: the token may have expired. Checking the
      // profile signs the user out (via the global 401 handler) if so.
      if (!opened && retryCountRef.current === 2) {
        api.get("/api/users/me").catch(() => undefined);
      }
      if (retryCountRef.current > MAX_RETRIES) {
        setWsStatus("failed");
        return;
      }
      setWsStatus("reconnecting");
      const delay = Math.min(500 * 2 ** (retryCountRef.current - 1), MAX_BACKOFF_MS);
      retryTimerRef.current = setTimeout(() => {
        if (activeThreadRef.current === id) openSocketRef.current(id);
      }, delay);
    };

    ws.onerror = () => ws.close();
  }, [teardownSocket, loadHistory]);

  useEffect(() => {
    openSocketRef.current = openSocket;
  }, [openSocket]);

  /** Start again after the hook gave up ("failed"). */
  const reconnect = useCallback(() => {
    const id = activeThreadRef.current;
    if (!id) return;
    retryCountRef.current = 0;
    openSocket(id);
  }, [openSocket]);

  // ── Presence Polling Effect ───────────────────────────────────────────────
  useEffect(() => {
    if (presenceTimerRef.current) {
      clearInterval(presenceTimerRef.current);
      presenceTimerRef.current = null;
    }
    const ws = wsRef.current;
    if (wsStatus !== "connected" || !ws || ws.readyState !== WebSocket.OPEN || recipientId == null) return;

    const check = () => {
      const current = wsRef.current;
      if (current && current.readyState === WebSocket.OPEN) {
        current.send(JSON.stringify({ type: "presence_check", user_id: recipientId }));
      }
    };
    check();
    presenceTimerRef.current = setInterval(check, PRESENCE_POLL_MS);
    return () => {
      if (presenceTimerRef.current) {
        clearInterval(presenceTimerRef.current);
        presenceTimerRef.current = null;
      }
    };
  }, [recipientId, wsStatus]);

  // ── Send message (optimistic) ─────────────────────────────────────────────
  const sendMessage = useCallback(async (content: string, senderId: number): Promise<void> => {
    const id = activeThreadRef.current;
    if (!id) return;

    const optId = mkOptId();
    const optimistic: Message = {
      id: -1,
      thread_id: id,
      sender_id: senderId,
      content,
      is_read: false,
      created_at: new Date().toISOString(),
      optimisticId: optId,
      pending: true,
    };
    setMessages((prev) => [...prev, optimistic]);

    if (content.length > MAX_MESSAGE_LENGTH) {
      setMessages((prev) => markFailed(prev, optId, `Message is too long (max ${MAX_MESSAGE_LENGTH} characters)`));
      return;
    }

    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "message", content, client_id: optId }));
      // If neither a confirmation nor an error arrives, don't leave it pending forever.
      pendingTimersRef.current.set(
        optId,
        setTimeout(() => {
          pendingTimersRef.current.delete(optId);
          setMessages((prev) => markFailed(prev, optId, "Not delivered"));
        }, PENDING_TIMEOUT_MS)
      );
      return;
    }

    // Fallback: REST when the socket is down. The server also pushes it live to the other person.
    try {
      const confirmed = await api.post<Message>(`/api/chats/threads/${id}/messages`, { content });
      setMessages((prev) => reconcile(prev, confirmed, optId));
    } catch (err) {
      console.error("Failed to send message:", err);
      const reason = err instanceof Error && err.message ? err.message : "Not delivered";
      setMessages((prev) => markFailed(prev, optId, reason));
    }
  }, []);

  /** Send a failed message again. */
  const retryMessage = useCallback(
    (failed: Message) => {
      setMessages((prev) => prev.filter((m) => m.optimisticId !== failed.optimisticId));
      sendMessage(failed.content, failed.sender_id);
    },
    [sendMessage]
  );

  // ── Main effect: runs when threadId changes ───────────────────────────────
  useEffect(() => {
    const pendingTimers = pendingTimersRef.current;
    if (!threadId) {
      activeThreadRef.current = null;
      return;
    }

    activeThreadRef.current = threadId;
    retryCountRef.current = 0;

    // 1. Load history via REST (reliable, always works)
    const controller = new AbortController();
    loadHistory(threadId, controller.signal)
      .catch((err) => {
        if (err?.name !== "AbortError") console.error("Failed to load message history:", err);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingMessages(false);
      });

    // 2. Open WebSocket for real-time delivery. Connecting is the external system this
    // effect syncs with; openSocket records its status ("connecting") as it starts.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    openSocket(threadId);

    return () => {
      controller.abort();
      activeThreadRef.current = null;
      teardownSocket();
      pendingTimers.forEach((t) => clearTimeout(t));
      pendingTimers.clear();
      setWsStatus("closed");
      setRecipientOnline(false);
    };
  }, [threadId, openSocket, teardownSocket, loadHistory]);

  // Come back quickly when the network returns or the tab is shown again.
  useEffect(() => {
    const revive = () => {
      if (document.hidden || !activeThreadRef.current) return;
      if (!wsRef.current) reconnect();
    };
    window.addEventListener("online", revive);
    document.addEventListener("visibilitychange", revive);
    return () => {
      window.removeEventListener("online", revive);
      document.removeEventListener("visibilitychange", revive);
    };
  }, [reconnect]);

  return { messages, setMessages, loadingMessages, wsStatus, recipientOnline, sendMessage, retryMessage, reconnect };
}
