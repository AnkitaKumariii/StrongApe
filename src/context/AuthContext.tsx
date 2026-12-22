import React, { createContext, useContext, useState, useEffect } from "react";
import { api, APIError, UNAUTHORIZED_EVENT } from "@/lib/api";

/** Saved by the "Your Fitness Profile" form on the Workout Plans page. */
export interface FitnessProfile {
  primaryGoal?: string;
  weight?: string;
  height?: string;
  dietMeat?: boolean;
  dietLactose?: boolean;
  dietVegan?: boolean;
  dietGlutenFree?: boolean;
  dietNutFree?: boolean;
  allergies?: string[];
  eatingStyle?: string;
  caffeine?: string;
  sugar?: string;
}

export interface UserSettings {
  notifications?: boolean;
  /** Hide me from gym member lists on Nearby Apes. */
  privacy?: boolean;
  fitness_profile?: FitnessProfile;
  [key: string]: unknown;
}

export interface User {
  id: number;
  email: string;
  username: string;
  full_name: string;
  avatar_url: string | null;
  level: number;
  xp: number;
  current_streak: number;
  gym_name: string | null;
  gym_id: number | null;
  settings: UserSettings;
  created_at: string;
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (usernameOrEmail: string, password: string) => Promise<void>;
  register: (email: string, username: string, fullName: string, password: string) => Promise<void>;
  logout: () => void;
  updateProfile: (profileData: {
    full_name?: string;
    avatar_url?: string;
    settings?: UserSettings;
  }) => Promise<void>;
  refreshProfile: () => Promise<void>;
  isLoginOpen: boolean;
  setIsLoginOpen: (open: boolean) => void;
  isRegisterOpen: boolean;
  setIsRegisterOpen: (open: boolean) => void;
  googleClientId: string;
  /** "loading" while sign-in config is fetched, "unavailable" if Google sign-in can't be offered. */
  googleStatus: "loading" | "ready" | "unavailable";
  loginWithGoogle: (credential: string) => Promise<void>;
}

const USER_CACHE_KEY = "strongape_user";

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const GUEST_USER: User = {
  id: 0,
  email: "guest@strongape.com",
  username: "guest_ape",
  full_name: "Guest Ape",
  avatar_url: null,
  level: 1,
  xp: 0,
  current_streak: 0,
  gym_name: null,
  gym_id: null,
  settings: {},
  created_at: new Date().toISOString()
};

// Cached profile so a reload can show the page right away while the
// backend (which may be waking from sleep) answers in the background.
function readCachedUser(): User | null {
  try {
    const raw = localStorage.getItem(USER_CACHE_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("token"));
  // Guests and users with a cached profile see the page immediately;
  // only a first load with a token and no cache waits for the backend.
  const [user, setUser] = useState<User | null>(() =>
    localStorage.getItem("token") ? readCachedUser() : GUEST_USER
  );
  const [loading, setLoading] = useState<boolean>(() => user === null);
  const [isLoginOpen, setIsLoginOpen] = useState(false);
  const [isRegisterOpen, setIsRegisterOpen] = useState(false);
  const [googleClientId, setGoogleClientId] = useState<string>("");
  const [googleStatus, setGoogleStatus] = useState<"loading" | "ready" | "unavailable">("loading");

  // Only a rejected token should log the user out; a slow or offline
  // backend should not.
  const isAuthError = (error: unknown) =>
    error instanceof APIError && (error.status === 401 || error.status === 403);

  const logout = () => {
    localStorage.removeItem("token");
    localStorage.removeItem(USER_CACHE_KEY);
    setToken(null);
    setUser(GUEST_USER);
  };

  const refreshProfile = async () => {
    try {
      const userData = await api.get<User>("/api/users/me");
      setUser(userData);
    } catch (error) {
      console.error("Failed to fetch current user profile:", error);
      if (isAuthError(error)) logout();
    }
  };


  // Keep the cached profile in step with the signed-in user.
  useEffect(() => {
    if (user && user.id !== 0) {
      localStorage.setItem(USER_CACHE_KEY, JSON.stringify(user));
    }
  }, [user]);

  // Google config is only needed for sign-in, so it never blocks the page, and a
  // signed-in visitor doesn't fetch it at all (it loads after signing out).
  // The backend may be waking from sleep, so retry a few times before giving up.
  const signedIn = !!token;
  useEffect(() => {
    if (signedIn || googleClientId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const delays = [2000, 5000, 10000, 20000];

    const load = (attempt: number) => {
      api
        .get<{ google_client_id: string }>("/api/auth/config")
        .then((config) => {
          if (cancelled) return;
          if (config.google_client_id) {
            setGoogleClientId(config.google_client_id);
            setGoogleStatus("ready");
          } else {
            setGoogleStatus("unavailable");
          }
        })
        .catch((error) => {
          if (cancelled) return;
          if (attempt < delays.length) {
            timer = setTimeout(() => load(attempt + 1), delays[attempt]);
          } else {
            console.error("Failed to load sign-in configuration:", error);
            setGoogleStatus("unavailable");
          }
        });
    };
    load(0);

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [signedIn, googleClientId]);

  // Any request rejected with 401 means the stored token expired or was revoked:
  // sign out and offer the login dialog instead of failing silently.
  useEffect(() => {
    const onUnauthorized = () => {
      if (!localStorage.getItem("token")) return;
      logout();
      setIsLoginOpen(true);
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, []);

  useEffect(() => {
    let cancelled = false;

    if (!token) return;
    const cached = readCachedUser();

    api
      .get<User>("/api/users/me")
      .then((userData) => {
        if (!cancelled) setUser(userData);
      })
      .catch((error) => {
        if (cancelled) return;
        console.error("Failed to fetch current user profile:", error);
        if (isAuthError(error)) {
          logout();
        } else if (!cached) {
          // Backend unreachable and nothing cached: show the guest view,
          // but keep the token so the next load can try again.
          setUser(GUEST_USER);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [token]);

  const login = async (usernameOrEmail: string, password: string) => {
    const data = await api.post<{ access_token: string; token_type: string }>("/api/auth/login", {
      username_or_email: usernameOrEmail,
      password,
    });
    localStorage.setItem("token", data.access_token);
    setToken(data.access_token);
  };

  const register = async (email: string, username: string, fullName: string, password: string) => {
    // 1. Register the user
    await api.post<User>("/api/auth/register", {
      email,
      username,
      full_name: fullName,
      password,
    });
    // 2. Automatically log in after registration. If only this step fails (server
    // busy or waking up), say the account exists, so trying "Create account" again
    // doesn't end in a confusing "username not available".
    try {
      await login(username, password);
    } catch {
      throw new Error("Your account was created, but signing in didn't work just now. Please use Sign in with your username and password.");
    }
  };

  const loginWithGoogle = async (credential: string) => {
    const data = await api.post<{ access_token: string; token_type: string }>("/api/auth/google", {
      credential,
    });
    localStorage.setItem("token", data.access_token);
    setToken(data.access_token);
  };

  const updateProfile = async (profileData: {
    full_name?: string;
    avatar_url?: string;
    settings?: UserSettings;
  }) => {
    const updatedUser = await api.patch<User>("/api/users/me/profile", profileData);
    setUser(updatedUser);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        login,
        register,
        logout,
        updateProfile,
        refreshProfile,
        isLoginOpen,
        setIsLoginOpen,
        isRegisterOpen,
        setIsRegisterOpen,
        googleClientId,
        googleStatus,
        loginWithGoogle,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
