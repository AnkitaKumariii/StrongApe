/**
 * useChat — Real-time chat hook with optimistic UI and graceful fallback.
 *
 * Manages the full lifecycle of a WebSocket connection for a given thread:
 *  - Opens a WS connection when threadId changes.
 *  - Reconnects automatically with exponential back-off on failures.
 *  - Pushes received messages directly into state (no polling needed).
 *  - Optimistic UI: messages appear instantly on send; reconciled when the
 *    server echo arrives, rolled back on failure.
 *  - Tracks recipient online/offline presence via WS presence_check messages.
 *  - Returns a `wsStatus` so the UI can show "Connecting…" / "Live" / "Reconnecting".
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
  /** True if the server rejected the message. */
  failed?: boolean;
}

export type WsStatus = "connecting" | "connected" | "reconnecting" | "closed";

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

const PRESENCE_POLL_MS = 60_000;

const mkOptId = () => `opt_${Date.now()}_${Math.random().toString(36).slice(2)}`;

export function useChat(threadId: number | null, currentUserId?: number, recipientId?: number | null) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [wsStatus, setWsStatus] = useState<WsStatus>("closed");
  const [recipientOnline, setRecipientOnline] = useState(false);

  // Refs — stable across renders, no re-render on change
  const wsRef = useRef<WebSocket | null>(null);
  const retryCountRef = useRef(0);
  const retryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const presenceTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const mountedRef = useRef(true);
  const activeThreadRef = useRef<number | null>(null);
  const wsConnectedRef = useRef(false);

  const recipientIdRef = useRef(recipientId);
  recipientIdRef.current = recipientId;

  // ── REST: fetch messages ──────────────────────────────────────────────────
  const fetchMessages = useCallback(async (id: number, signal?: AbortSignal) => {
    try {
      const data = await api.get<Message[]>(
        `/api/chats/threads/${id}/messages`,
        signal ? { signal } : undefined
      );
      // Don't overwrite state if there are pending optimistic messages in-flight
      setMessages((prev) => {
        if (prev.some((m) => m.pending)) return prev;
        return data;
      });
    } catch (err: any) {
      if (err?.name !== "AbortError") {
        console.error("Failed to fetch messages:", err);
      }
    }
  }, []);

  // ── Presence check helper ─────────────────────────────────────────────────
  const checkPresence = useCallback((ws: WebSocket, targetUserId: number) => {
    if (ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "presence_check", user_id: targetUserId }));
    }
  }, []);

  // ── WebSocket lifecycle ───────────────────────────────────────────────────
  const openSocket = useCallback((id: number) => {
    const token = localStorage.getItem("token");
    if (!token) return;

    // Tear down any existing socket cleanly
    if (wsRef.current) {
      wsRef.current.onclose = null;
      wsRef.current.close();
      wsRef.current = null;
    }

    // Clear any stale presence polling from the previous connection
    if (presenceTimerRef.current) {
      clearInterval(presenceTimerRef.current);
      presenceTimerRef.current = null;
    }

    wsConnectedRef.current = false;
    setWsStatus(retryCountRef.current === 0 ? "connecting" : "reconnecting");
    setRecipientOnline(false);

    let ws: WebSocket;
    try {
      // The token goes in the subprotocol list, not the URL, so it never
      // lands in server or proxy access logs.
      ws = new WebSocket(`${WS_BASE}/ws/chats/${id}`, [
        "strongape.v1",
        `auth.${token}`,
      ]);
    } catch (e) {
      console.error("WS URL error:", e);
      return;
    }
    wsRef.current = ws;

    ws.onopen = () => {
      if (activeThreadRef.current !== id) return; // stale connection
      retryCountRef.current = 0;
      wsConnectedRef.current = true;
      setWsStatus("connected");

      // Client-side heartbeat: ping every 30s, if no pong within 35s → reconnect
      let pongReceived = true;
      const pingInterval = setInterval(() => {
        if (!pongReceived) {
          // Server silent — force reconnect
          clearInterval(pingInterval);
          ws.onclose = null;
          ws.close();
          if (activeThreadRef.current === id) {
            setWsStatus("reconnecting");
            wsConnectedRef.current = false;
            const delay = Math.min(500 * 2 ** retryCountRef.current, MAX_BACKOFF_MS);
            retryCountRef.current += 1;
            retryTimerRef.current = setTimeout(() => {
              if (activeThreadRef.current === id) openSocket(id);
            }, delay);
          }
          return;
        }
        pongReceived = false;
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }));
        }
      }, 30_000);

      // Intercept pong messages to reset the liveness flag
      const origOnMessage = ws.onmessage;
      ws.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data as string);
          if (payload.type === "pong") { pongReceived = true; return; }
        } catch { /* ignore */ }
        origOnMessage?.call(ws, event);
      };

      // Ensure ping interval is cleaned up when the socket closes
      const origOnClose = ws.onclose;
      ws.onclose = (event) => {
        clearInterval(pingInterval);
        origOnClose?.call(ws, event);
      };
    };

    ws.onmessage = (event) => {
      if (activeThreadRef.current !== id) return;
      try {
        const payload = JSON.parse(event.data as string);
        if (payload.type === "message") {
          const confirmed: Message = payload.data;
          setMessages((prev) => {
            // Replace the first matching pending optimistic message
            const optIdx = prev.findIndex(
              (m) =>
                m.pending &&
                m.content === confirmed.content &&
                m.sender_id === confirmed.sender_id
            );
            if (optIdx !== -1) {
              const next = [...prev];
              next[optIdx] = { ...confirmed };
              return next;
            }
            // Incoming from other participant — deduplicate and append
            if (prev.some((m) => m.id === confirmed.id)) return prev;
            return [...prev, confirmed];
          });
        } else if (payload.type === "presence") {
          // Update recipient online status
          const currentRecipientId = recipientIdRef.current;
          if (currentRecipientId && payload.user_id === currentRecipientId) {
            setRecipientOnline(payload.online);
          }
        } else if (payload.type === "pong") {
          // keepalive acknowledged
        }
      } catch {
        /* ignore malformed frames */
      }
    };

    ws.onclose = () => {
      if (activeThreadRef.current !== id) return; // stale
      wsRef.current = null;
      wsConnectedRef.current = false;
      setWsStatus("reconnecting");
      setRecipientOnline(false);
      if (presenceTimerRef.current) {
        clearInterval(presenceTimerRef.current);
        presenceTimerRef.current = null;
      }
      // Exponential back-off
      const delay = Math.min(500 * 2 ** retryCountRef.current, MAX_BACKOFF_MS);
      retryCountRef.current += 1;
      retryTimerRef.current = setTimeout(() => {
        if (activeThreadRef.current === id) openSocket(id);
      }, delay);
    };

    ws.onerror = () => ws.close();
  }, []); // stable — uses refs only

  // ── Presence Polling Effect ───────────────────────────────────────────────
  useEffect(() => {
    if (presenceTimerRef.current) {
      clearInterval(presenceTimerRef.current);
      presenceTimerRef.current = null;
    }

    if (
      wsStatus === "connected" &&
      wsRef.current &&
      wsRef.current.readyState === WebSocket.OPEN &&
      recipientId != null
    ) {
      checkPresence(wsRef.current, recipientId);
      presenceTimerRef.current = setInterval(() => {
        if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
          checkPresence(wsRef.current, recipientId);
        }
      }, PRESENCE_POLL_MS);
    }

    return () => {
      if (presenceTimerRef.current) {
        clearInterval(presenceTimerRef.current);
        presenceTimerRef.current = null;
      }
    };
  }, [recipientId, wsStatus, checkPresence]);

  // ── Send message (optimistic) ─────────────────────────────────────────────
  const sendMessage = useCallback(
    async (content: string, senderId: number): Promise<void> => {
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

      // Show instantly in the UI
      setMessages((prev) => [...prev, optimistic]);

      const ws = wsRef.current;
      if (ws && ws.readyState === WebSocket.OPEN) {
        // Fastest path — WS is open
        ws.send(JSON.stringify({ type: "message", content }));
        return;
      }

      // Fallback: REST when WS is temporarily down
      try {
        const confirmed = await api.post<Message>(
          `/api/chats/threads/${id}/messages`,
          { content }
        );
        setMessages((prev) => {
          const idx = prev.findIndex((m) => m.optimisticId === optId);
          if (idx === -1) return prev;
          const next = [...prev];
          next[idx] = { ...confirmed };
          return next;
        });
      } catch (err) {
        console.error("Failed to send message:", err);
        setMessages((prev) =>
          prev.map((m) =>
            m.optimisticId === optId
              ? { ...m, pending: false, failed: true }
              : m
          )
        );
      }
    },
    [] // uses refs — always fresh
  );

  // ── Main effect: runs when threadId changes ───────────────────────────────
  useEffect(() => {
    if (!threadId) {
      activeThreadRef.current = null;
      setMessages([]);
      setWsStatus("closed");
      setRecipientOnline(false);
      return;
    }

    activeThreadRef.current = threadId;
    retryCountRef.current = 0;
    wsConnectedRef.current = false;

    // Clear existing state immediately
    setMessages([]);
    setLoadingMessages(true);

    // 1. Load history via REST (reliable, always works)
    const controller = new AbortController();
    api
      .get<Message[]>(`/api/chats/threads/${threadId}/messages`, {
        signal: controller.signal,
      })
      .then((data) => {
        setMessages(data);
        setLoadingMessages(false);
      })
      .catch((err: any) => {
        if (err?.name !== "AbortError") {
          console.error("Failed to load message history:", err);
          setLoadingMessages(false);
        }
      });

    // 2. Open WebSocket for real-time delivery
    openSocket(threadId);

    return () => {
      // Abort the in-flight REST fetch
      controller.abort();

      // Stop reconnect timer
      if (retryTimerRef.current) {
        clearTimeout(retryTimerRef.current);
        retryTimerRef.current = null;
      }
      // Close WS without triggering the reconnect handler
      if (presenceTimerRef.current) {
        clearInterval(presenceTimerRef.current);
        presenceTimerRef.current = null;
      }

      if (wsRef.current) {
        wsRef.current.onclose = null;
        wsRef.current.close();
        wsRef.current = null;
      }

      wsConnectedRef.current = false;
      setWsStatus("closed");
      setRecipientOnline(false);
    };
  }, [threadId, openSocket]);

  // ── Cleanup on unmount ────────────────────────────────────────────────────
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (retryTimerRef.current) clearTimeout(retryTimerRef.current);
      if (presenceTimerRef.current) clearInterval(presenceTimerRef.current);
      if (wsRef.current) {
        wsRef.current.onclose = null;
        wsRef.current.close();
      }
    };
  }, []);

  return { messages, setMessages, loadingMessages, wsStatus, recipientOnline, sendMessage };
}
