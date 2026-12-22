export const BASE_URL = import.meta.env.VITE_API_URL || "";

/** Fired when the server rejects a stored token, so the app can sign the user out. */
export const UNAUTHORIZED_EVENT = "strongape:unauthorized";

export class APIError extends Error {
  status: number;
  data: unknown;

  constructor(message: string, status: number, data: unknown) {
    super(message);
    this.name = "APIError";
    this.status = status;
    this.data = data;
  }
}

/**
 * The backend runs on Render's free plan, which sleeps after 15 idle minutes and
 * takes up to about a minute to wake. While it wakes, requests fail with a network
 * error ("Failed to fetch") or a 502/503/504. Reads are safe to repeat, so GETs are
 * retried for up to about 75 seconds before giving up. Writes are not retried.
 */
const WAKE_RETRY_DELAYS_MS = [1000, 2000, 4000, 8000, 15000, 15000, 15000, 15000];
const WAKING_STATUSES = new Set([502, 503, 504]);
export const SERVER_WAKING_MESSAGE =
  "The server is waking up. This can take up to a minute, please try again shortly.";
export const OFFLINE_MESSAGE = "You seem to be offline. Check your connection and try again.";

/** Request options. `retry: false` skips the wake-up retries (for background polls that run again anyway). */
export type RequestOptions = RequestInit & { retry?: boolean };

const isOffline = () => typeof navigator !== "undefined" && navigator.onLine === false;

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

async function fetchWithWakeRetry(url: string, init: RequestInit, retry = true): Promise<Response> {
  const method = (init.method || "GET").toUpperCase();
  const retries = method === "GET" && retry ? WAKE_RETRY_DELAYS_MS : [];
  for (let attempt = 0; ; attempt++) {
    try {
      const response = await fetch(url, init);
      if (!WAKING_STATUSES.has(response.status) || attempt >= retries.length) {
        return response;
      }
    } catch (err) {
      if (init.signal?.aborted) throw err;
      // No network at all: waiting for the server won't help, so say so right away.
      if (isOffline()) throw new APIError(OFFLINE_MESSAGE, 0, null);
      if (attempt >= retries.length) {
        throw new APIError(SERVER_WAKING_MESSAGE, 0, null);
      }
    }
    await sleep(retries[attempt]);
  }
}

async function request<T>(
  path: string,
  { retry = true, ...options }: RequestOptions = {}
): Promise<T> {
  const token = localStorage.getItem("token");
  
  const headers: Record<string, string> = {};
  if (options.headers) {
    Object.entries(options.headers).forEach(([key, value]) => {
      headers[key] = value as string;
    });
  }

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetchWithWakeRetry(`${BASE_URL}${path}`, {
    ...options,
    headers,
  }, retry);

  if (!response.ok) {
    // An expired or revoked token: tell the app once, instead of every caller
    // silently failing. Login and signup errors are not about a stored token.
    if (response.status === 401 && token && !path.startsWith("/api/auth/")) {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    let errorData;
    try {
      errorData = await response.json();
    } catch {
      errorData = { detail: "An unknown error occurred" };
    }
    let message = response.statusText;
    if (errorData && errorData.error) {
      if (Array.isArray(errorData.error.details)) {
        message = errorData.error.details
          .map((d: { loc?: (string | number)[]; msg: string }) => {
            const field = d.loc ? d.loc[d.loc.length - 1] : "";
            const formattedField = typeof field === "string" && field ? field.charAt(0).toUpperCase() + field.slice(1).replace("_", " ") : "";
            return formattedField ? `${formattedField}: ${d.msg}` : d.msg;
          })
          .join(", ");
      } else {
        message = errorData.error.message || message;
      }
    } else if (errorData.detail) {
      message = typeof errorData.detail === "string" ? errorData.detail : JSON.stringify(errorData.detail);
    } else if (errorData.message) {
      message = errorData.message;
    }
    throw new APIError(message, response.status, errorData);
  }

  if (response.status === 204) {
    return null as unknown as T;
  }

  return response.json();
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "GET" }),
    
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, {
      ...options,
      method: "POST",
      body: body instanceof FormData ? body : JSON.stringify(body),
    }),
    
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, {
      ...options,
      method: "PATCH",
      body: body instanceof FormData ? body : JSON.stringify(body),
    }),
    
  put: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, {
      ...options,
      method: "PUT",
      body: body instanceof FormData ? body : JSON.stringify(body),
    }),
    
  delete: <T>(path: string, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "DELETE" }),
};

/** A readable message from anything a `catch` receives. */
export function errorMessage(err: unknown, fallback = "Something went wrong. Please try again."): string {
  if (err instanceof Error && err.message) return err.message
  if (typeof err === "string" && err) return err
  return fallback
}
