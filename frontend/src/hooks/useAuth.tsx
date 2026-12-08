import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, session } from "../services/api";
import type { User } from "../services/types";

interface AuthCtx { user: User | null; loading: boolean; isAdmin: boolean; login: (u: string, p: string) => Promise<void>; logout: () => Promise<void> }
const Ctx = createContext<AuthCtx>(null as unknown as AuthCtx);
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    if (!session.token) { setLoading(false); return; }
    api.me().then(setUser).catch(() => session.clear()).finally(() => setLoading(false));
  }, []);
  useEffect(() => {
    const h = () => setUser(null);
    window.addEventListener("auth:logout", h);
    return () => window.removeEventListener("auth:logout", h);
  }, []);
  const login = useCallback(async (u: string, p: string) => { const r = await api.login(u, p); session.set(r.access_token); setUser(r.user); }, []);
  const logout = useCallback(async () => { try { await api.logout(); } catch { /* token may already be invalid */ } session.clear(); setUser(null); }, []);
  const value = useMemo(() => ({ user, loading, isAdmin: user?.role === "admin", login, logout }), [user, loading, login, logout]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
