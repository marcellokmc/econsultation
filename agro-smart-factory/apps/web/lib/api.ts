/**
 * Typed fetch client for the AGRO SMART FACTORY API.
 *
 * - Base URL: NEXT_PUBLIC_API_URL (default http://localhost:8000), prefix /api/v1.
 * - Attaches `Authorization: Bearer <access>` and `X-Tenant-Id: <selected company>`.
 *   The tenant header is only a *selection*: the server validates it against the user's memberships.
 * - On 401: tries POST /auth/refresh once (refresh tokens rotate: the new one is stored), retries the
 *   request, otherwise clears the session and redirects to /login.
 * - Errors `{error: {code, message, details}}` are parsed into `ApiError`.
 */
import { toQuery } from "./utils";

/** Accepts "http://host:8000", "http://host:8000/api/v1" or a same-origin "/api/v1" (reverse proxy). */
export function normalizeApiUrl(raw: string | undefined): string {
  return (raw || "http://localhost:8000").replace(/\/+$/, "").replace(/\/api\/v1$/, "");
}
export const API_URL = normalizeApiUrl(process.env.NEXT_PUBLIC_API_URL);
export const API_PREFIX = "/api/v1";

const ACCESS_KEY = "asf.access_token";
const REFRESH_KEY = "asf.refresh_token";
const TENANT_KEY = "asf.tenant_id";

/*
 * Token storage tradeoff: tokens are kept in localStorage (not httpOnly cookies) because the app is an
 * offline-capable PWA served separately from the API: the service worker / outbox must be able to
 * replay queued operations with a bearer token after reconnecting, without a same-site cookie session.
 * Mitigations: the access token is short-lived (15 min), refresh tokens rotate on every use and are
 * revoked on logout, strict CSP-friendly code (no dangerouslySetInnerHTML of user data), and no secret
 * API keys ever reach the client.
 */
function storage(): Storage | null {
  try {
    return typeof window !== "undefined" ? window.localStorage : null;
  } catch {
    return null;
  }
}

export const tokenStore = {
  getAccess: (): string | null => storage()?.getItem(ACCESS_KEY) ?? null,
  getRefresh: (): string | null => storage()?.getItem(REFRESH_KEY) ?? null,
  setTokens(access: string, refresh: string): void {
    storage()?.setItem(ACCESS_KEY, access);
    storage()?.setItem(REFRESH_KEY, refresh);
  },
  clear(): void {
    storage()?.removeItem(ACCESS_KEY);
    storage()?.removeItem(REFRESH_KEY);
  },
  getTenant: (): string | null => storage()?.getItem(TENANT_KEY) ?? null,
  setTenant(id: string | null): void {
    if (id) storage()?.setItem(TENANT_KEY, id);
    else storage()?.removeItem(TENANT_KEY);
  },
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details?: Record<string, unknown>) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details ?? {};
  }

  /** True when the request never reached the server (offline, DNS, CORS...). */
  get isNetworkError(): boolean {
    return this.status === 0;
  }

  /** Extra explanatory lines: release blockers, missing permissions, validation errors. */
  get extraLines(): string[] {
    const out: string[] = [];
    const blockers = this.details.blockers;
    if (Array.isArray(blockers)) out.push(...blockers.map(String));
    const missing = this.details.missing;
    if (Array.isArray(missing) && missing.length) out.push(`Permission(s) manquante(s) : ${missing.map(String).join(", ")}`);
    else if (typeof missing === "string") out.push(`Permission manquante : ${missing}`);
    const errors = this.details.errors;
    if (Array.isArray(errors)) {
      for (const e of errors) {
        if (e && typeof e === "object") {
          const rec = e as Record<string, unknown>;
          const loc = Array.isArray(rec.loc) ? rec.loc.filter((x) => x !== "body").join(".") : "";
          out.push(loc ? `${loc} : ${String(rec.msg ?? "")}` : String(rec.msg ?? ""));
        }
      }
    }
    return out;
  }
}

const STATUS_MESSAGES: Record<number, string> = {
  0: "Serveur injoignable. Vérifiez votre connexion.",
  401: "Session expirée, veuillez vous reconnecter.",
  403: "Vous n'avez pas l'autorisation pour cette action.",
  404: "Ressource introuvable.",
  409: "Conflit : l'opération n'est pas possible dans l'état actuel.",
  422: "Données invalides.",
  429: "Trop de tentatives, réessayez plus tard.",
  500: "Erreur interne du serveur.",
};

export async function parseError(res: Response): Promise<ApiError> {
  let code = "http_error";
  let message = STATUS_MESSAGES[res.status] ?? `Erreur ${res.status}`;
  let details: Record<string, unknown> | undefined;
  try {
    const body: unknown = await res.json();
    if (body && typeof body === "object" && "error" in body) {
      const err = (body as { error: unknown }).error;
      if (err && typeof err === "object") {
        const e = err as Record<string, unknown>;
        if (typeof e.code === "string") code = e.code;
        if (typeof e.message === "string" && e.message) message = e.message;
        if (e.details && typeof e.details === "object") details = e.details as Record<string, unknown>;
      }
    } else if (body && typeof body === "object" && "detail" in body) {
      const d = (body as { detail: unknown }).detail;
      if (typeof d === "string") message = d;
    }
  } catch {
    // non-JSON body: keep the generic message
  }
  return new ApiError(res.status, code, message, details);
}

type AuthFailureHandler = () => void;
let authFailureHandler: AuthFailureHandler = () => {
  if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
    window.location.assign("/login?expired=1");
  }
};
export function setAuthFailureHandler(fn: AuthFailureHandler): void {
  authFailureHandler = fn;
}

let refreshPromise: Promise<boolean> | null = null;

/** Single-flight refresh: concurrent 401s share one refresh call. */
export function refreshTokens(): Promise<boolean> {
  if (refreshPromise) return refreshPromise;
  const refresh = tokenStore.getRefresh();
  if (!refresh) return Promise.resolve(false);
  refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_URL}${API_PREFIX}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
      });
      if (!res.ok) return false;
      const data = (await res.json()) as { access_token: string; refresh_token: string };
      tokenStore.setTokens(data.access_token, data.refresh_token);
      return true;
    } catch {
      return false;
    } finally {
      // Concurrent callers already hold this promise; a later 401 must trigger a fresh refresh.
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export type QueryParams = Record<string, string | number | boolean | null | undefined>;

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  query?: QueryParams;
  formData?: FormData;
  signal?: AbortSignal;
  /** Response handling: json (default), blob, text. */
  as?: "json" | "blob" | "text";
  /** Internal: skip the refresh/retry logic. */
  noRetry?: boolean;
  /** Do not send X-Tenant-Id (platform admin routes). */
  noTenant?: boolean;
}

function buildHeaders(opts: RequestOptions): Headers {
  const h = new Headers();
  const access = tokenStore.getAccess();
  if (access) h.set("Authorization", `Bearer ${access}`);
  const tenant = tokenStore.getTenant();
  if (tenant && !opts.noTenant) h.set("X-Tenant-Id", tenant);
  if (opts.body !== undefined && !opts.formData) h.set("Content-Type", "application/json");
  h.set("Accept", opts.as === "blob" ? "*/*" : "application/json");
  return h;
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const url = `${API_URL}${API_PREFIX}${path}${toQuery(opts.query)}`;
  let res: Response;
  try {
    res = await fetch(url, {
      method: opts.method ?? "GET",
      headers: buildHeaders(opts),
      body: opts.formData ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined),
      signal: opts.signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "network_error", STATUS_MESSAGES[0]);
  }

  const isAuthRoute = path.startsWith("/auth/login") || path.startsWith("/auth/refresh");
  if (res.status === 401 && !opts.noRetry && !isAuthRoute) {
    const ok = await refreshTokens();
    if (ok) return request<T>(path, { ...opts, noRetry: true });
    tokenStore.clear();
    authFailureHandler();
    throw await parseError(res);
  }
  if (!res.ok) throw await parseError(res);
  if (res.status === 204) return undefined as T;
  if (opts.as === "blob") return (await res.blob()) as T;
  if (opts.as === "text") return (await res.text()) as T;
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export const api = {
  get: <T>(path: string, query?: QueryParams, opts?: Omit<RequestOptions, "query" | "method">) =>
    request<T>(path, { ...opts, query }),
  post: <T>(path: string, body?: unknown, opts?: Omit<RequestOptions, "body" | "method">) =>
    request<T>(path, { ...opts, method: "POST", body: body ?? {} }),
  put: <T>(path: string, body?: unknown, opts?: Omit<RequestOptions, "body" | "method">) =>
    request<T>(path, { ...opts, method: "PUT", body: body ?? {} }),
  patch: <T>(path: string, body?: unknown, opts?: Omit<RequestOptions, "body" | "method">) =>
    request<T>(path, { ...opts, method: "PATCH", body: body ?? {} }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
  upload: <T>(path: string, formData: FormData) => request<T>(path, { method: "POST", formData }),
  blob: (path: string, query?: QueryParams) => request<Blob>(path, { query, as: "blob" }),
};

/** Human readable message + detail lines for any thrown value. */
export function describeError(err: unknown): { message: string; lines: string[] } {
  if (err instanceof ApiError) return { message: err.message, lines: err.extraLines };
  if (err instanceof Error) return { message: err.message, lines: [] };
  return { message: "Une erreur inattendue est survenue.", lines: [] };
}
