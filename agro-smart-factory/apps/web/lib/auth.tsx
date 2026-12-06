"use client";

/**
 * Authentication context: tokens (see lib/api.ts for the localStorage tradeoff), current user from
 * GET /auth/me (permissions of the active company), company switcher, `can(permission)` helper.
 * The UI hides actions without permission, but the API remains the authority.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, setAuthFailureHandler, tokenStore } from "./api";
import type { MeOut, TokenOut } from "./schemas";

const ME_CACHE_KEY = "asf.me";

type AuthStatus = "loading" | "authenticated" | "anonymous";

interface AuthContextValue {
  status: AuthStatus;
  me: MeOut | null;
  permissions: Set<string>;
  can: (permission: string) => boolean;
  canAny: (...permissions: string[]) => boolean;
  login: (email: string, password: string) => Promise<MeOut>;
  logout: () => Promise<void>;
  switchCompany: (companyId: string) => void;
  refreshMe: () => Promise<void>;
  currency: string;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readCachedMe(): MeOut | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(ME_CACHE_KEY);
    return raw ? (JSON.parse(raw) as MeOut) : null;
  } catch {
    return null;
  }
}

function writeCachedMe(me: MeOut | null): void {
  try {
    if (me) window.localStorage.setItem(ME_CACHE_KEY, JSON.stringify(me));
    else window.localStorage.removeItem(ME_CACHE_KEY);
  } catch {
    // storage unavailable (private mode): ignore
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [hasToken, setHasToken] = useState<boolean | null>(null);
  const [tenant, setTenant] = useState<string | null>(null);
  const [cachedMe, setCachedMe] = useState<MeOut | null>(null);

  useEffect(() => {
    // Read browser-only storage after mount (avoids SSR hydration mismatches).
    setHasToken(Boolean(tokenStore.getAccess() || tokenStore.getRefresh()));
    setTenant(tokenStore.getTenant());
    setCachedMe(readCachedMe());
    setAuthFailureHandler(() => {
      writeCachedMe(null);
      setHasToken(false);
      qc.clear();
      if (!window.location.pathname.startsWith("/login")) window.location.assign("/login?expired=1");
    });
  }, [qc]);

  const meQuery = useQuery({
    queryKey: ["auth", "me", tenant],
    queryFn: () => api.get<MeOut>("/auth/me"),
    enabled: hasToken === true,
    staleTime: 5 * 60_000,
    retry: (count, err) => !(err instanceof ApiError && (err.status === 401 || err.status === 403)) && count < 2,
  });

  const me = meQuery.data ?? (meQuery.isError && cachedMe ? cachedMe : null);

  useEffect(() => {
    const data = meQuery.data;
    if (!data) return;
    writeCachedMe(data);
    // Default company selection.
    if (data.active_company_id && tokenStore.getTenant() !== data.active_company_id) {
      const member = data.memberships.some((m) => m.company_id === tokenStore.getTenant());
      if (!member) {
        tokenStore.setTenant(data.active_company_id);
        setTenant(data.active_company_id);
      }
    }
  }, [meQuery.data]);

  useEffect(() => {
    // 403 on /auth/me with a stale tenant selection: fall back to the default company.
    if (meQuery.error instanceof ApiError && meQuery.error.status === 403 && tokenStore.getTenant()) {
      tokenStore.setTenant(null);
      setTenant(null);
    }
  }, [meQuery.error]);

  let status: AuthStatus;
  if (hasToken === null) status = "loading";
  else if (!hasToken) status = "anonymous";
  else if (me) status = "authenticated";
  else if (meQuery.isError && !(meQuery.error instanceof ApiError && meQuery.error.isNetworkError)) status = "anonymous";
  else status = "loading";

  const permissions = useMemo(() => new Set(me?.permissions ?? []), [me]);
  const can = useCallback((p: string) => permissions.has(p), [permissions]);
  const canAny = useCallback((...ps: string[]) => ps.some((p) => permissions.has(p)), [permissions]);

  const login = useCallback(
    async (email: string, password: string) => {
      const tokens = await api.post<TokenOut>("/auth/login", { email, password });
      tokenStore.setTokens(tokens.access_token, tokens.refresh_token);
      const data = await api.get<MeOut>("/auth/me");
      if (data.active_company_id) tokenStore.setTenant(data.active_company_id);
      writeCachedMe(data);
      qc.setQueryData(["auth", "me", tokenStore.getTenant()], data);
      setTenant(tokenStore.getTenant());
      setHasToken(true);
      return data;
    },
    [qc],
  );

  const logout = useCallback(async () => {
    const refresh = tokenStore.getRefresh();
    try {
      if (refresh) await api.post("/auth/logout", { refresh_token: refresh });
    } catch {
      // logout is best effort: local session is cleared anyway
    }
    tokenStore.clear();
    writeCachedMe(null);
    setHasToken(false);
    qc.clear();
    window.location.assign("/login");
  }, [qc]);

  const switchCompany = useCallback(
    (companyId: string) => {
      tokenStore.setTenant(companyId);
      setTenant(companyId);
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "auth" });
    },
    [qc],
  );

  const refreshMe = useCallback(async () => {
    await meQuery.refetch();
  }, [meQuery]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      me,
      permissions,
      can,
      canAny,
      login,
      logout,
      switchCompany,
      refreshMe,
      currency: me?.currency ?? "XOF",
    }),
    [status, me, permissions, can, canAny, login, logout, switchCompany, refreshMe],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}

export function useMe(): MeOut | null {
  return useAuth().me;
}

export function useCan(): (permission: string) => boolean {
  return useAuth().can;
}

/** Testing helper: provide a static auth value. */
export function StaticAuthProvider({ value, children }: { value: Partial<AuthContextValue> & { me: MeOut | null }; children: ReactNode }) {
  const permissions = new Set(value.me?.permissions ?? []);
  const full: AuthContextValue = {
    status: value.me ? "authenticated" : "anonymous",
    permissions,
    can: (p) => permissions.has(p),
    canAny: (...ps) => ps.some((p) => permissions.has(p)),
    login: async () => {
      throw new Error("not available");
    },
    logout: async () => undefined,
    switchCompany: () => undefined,
    refreshMe: async () => undefined,
    currency: value.me?.currency ?? "XOF",
    ...value,
  };
  return <AuthContext.Provider value={full}>{children}</AuthContext.Provider>;
}
