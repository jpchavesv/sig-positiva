/* eslint-disable react-refresh/only-export-components */
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError } from "./api";
import type { Session } from "./types";

interface AuthValue {
  session: Session | null;
  projectId: string | null;
  setProjectId: (projectId: string) => void;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const STORAGE_KEY = "sig-positiva-session";
const PROJECT_KEY = "sig-positiva-project";
const AuthContext = createContext<AuthValue | null>(null);

function loadSession(): Session | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(loadSession);
  const [projectId, setProjectIdState] = useState<string | null>(() =>
    localStorage.getItem(PROJECT_KEY),
  );
  useEffect(() => {
    const stored = loadSession();
    if (!stored) return;
    let active = true;
    void api<Session>("/auth/me", {}, stored.access_token)
      .then((next) => {
        if (!active) return;
        setSession(next);
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
        setProjectIdState((current) => {
          const selected = current && next.projects.some((project) => project.id === current)
            ? current
            : next.projects[0]?.id ?? null;
          if (selected) localStorage.setItem(PROJECT_KEY, selected);
          else localStorage.removeItem(PROJECT_KEY);
          return selected;
        });
      })
      .catch((error: unknown) => {
        if (!active || !(error instanceof ApiError) || error.status !== 401) return;
        setSession(null);
        setProjectIdState(null);
        localStorage.removeItem(STORAGE_KEY);
        localStorage.removeItem(PROJECT_KEY);
      });
    return () => { active = false; };
  }, []);

  const value = useMemo<AuthValue>(
    () => ({
      session,
      projectId: projectId ?? session?.projects[0]?.id ?? null,
      setProjectId: (next) => {
        setProjectIdState(next);
        localStorage.setItem(PROJECT_KEY, next);
      },
      login: async (email, password) => {
        const next = await api<Session>("/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        setSession(next);
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
        const nextProject = next.projects[0]?.id ?? null;
        setProjectIdState(nextProject);
        if (nextProject) localStorage.setItem(PROJECT_KEY, nextProject);
      },
      logout: () => {
        setSession(null);
        setProjectIdState(null);
        localStorage.removeItem(STORAGE_KEY);
        localStorage.removeItem(PROJECT_KEY);
      },
    }),
    [projectId, session],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth debe usarse dentro de AuthProvider");
  return value;
}
