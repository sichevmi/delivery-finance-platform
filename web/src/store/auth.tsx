import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import * as authApi from "../api/auth";
import { setUnauthorizedHandler, tokenStore } from "../api/client";

interface AuthContextValue {
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [accessToken, setAccessToken] = useState<string | null>(() => tokenStore.getAccess());

  // Если API-клиент исчерпал refresh (401 после повтора) — сбрасываем сессию,
  // RequireAuth отправит пользователя на /login.
  useEffect(() => {
    setUnauthorizedHandler(() => setAccessToken(null));
    return () => setUnauthorizedHandler(null);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const tokens = await authApi.login(email, password);
    tokenStore.set(tokens.access_token, tokens.refresh_token);
    setAccessToken(tokens.access_token);
  }, []);

  const register = useCallback(async (email: string, password: string) => {
    // /auth/register не выдаёт токены — сразу логинимся.
    await authApi.register(email, password);
    const tokens = await authApi.login(email, password);
    tokenStore.set(tokens.access_token, tokens.refresh_token);
    setAccessToken(tokens.access_token);
  }, []);

  const logout = useCallback(async () => {
    const refresh = tokenStore.getRefresh();
    if (refresh) {
      try {
        await authApi.logout(refresh);
      } catch {
        // logout — best-effort: локально чистим в любом случае
      }
    }
    tokenStore.clear();
    setAccessToken(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ isAuthenticated: accessToken !== null, login, register, logout }),
    [accessToken, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth должен использоваться внутри AuthProvider");
  }
  return ctx;
}
