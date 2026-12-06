import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, describeError, parseError, setAuthFailureHandler, tokenStore } from "@/lib/api";

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("api client", () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  beforeEach(() => {
    localStorage.clear();
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends the bearer token and the tenant header", async () => {
    tokenStore.setTokens("access-1", "refresh-1");
    tokenStore.setTenant("tenant-42");
    fetchMock.mockResolvedValueOnce(json(200, { ok: true }));
    await api.get("/catalog/items", { page: 2, q: "" });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/api/v1/catalog/items?page=2");
    expect(url).not.toContain("q=");
    const headers = init.headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer access-1");
    expect(headers.get("X-Tenant-Id")).toBe("tenant-42");
  });

  it("refreshes the tokens on 401 (rotation) and retries once", async () => {
    tokenStore.setTokens("old-access", "old-refresh");
    fetchMock
      .mockResolvedValueOnce(json(401, { error: { code: "unauthorized", message: "expired" } }))
      .mockResolvedValueOnce(json(200, { access_token: "new-access", refresh_token: "new-refresh" }))
      .mockResolvedValueOnce(json(200, { id: "x" }));
    const out = await api.get<{ id: string }>("/auth/me");
    expect(out).toEqual({ id: "x" });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    const refreshCall = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(refreshCall[0]).toContain("/auth/refresh");
    expect(JSON.parse(String(refreshCall[1].body))).toEqual({ refresh_token: "old-refresh" });
    expect(tokenStore.getAccess()).toBe("new-access");
    expect(tokenStore.getRefresh()).toBe("new-refresh");
    expect(((fetchMock.mock.calls[2] as [string, RequestInit])[1].headers as Headers).get("Authorization")).toBe("Bearer new-access");
  });

  it("clears the session and calls the auth-failure handler when refresh fails", async () => {
    tokenStore.setTokens("old-access", "old-refresh");
    const onFail = vi.fn();
    setAuthFailureHandler(onFail);
    fetchMock.mockResolvedValueOnce(json(401, { error: { code: "unauthorized", message: "expired" } })).mockResolvedValueOnce(json(401, { error: { code: "invalid_token", message: "bad" } }));
    await expect(api.get("/stock/summary")).rejects.toBeInstanceOf(ApiError);
    expect(onFail).toHaveBeenCalledOnce();
    expect(tokenStore.getAccess()).toBeNull();
  });

  it("parses the error envelope with blockers and missing permissions", async () => {
    const err = await parseError(json(409, { error: { code: "release_blocked", message: "Libération impossible", details: { blockers: ["Contrôle microbiologique manquant", "Lot expiré"] } } }));
    expect(err.status).toBe(409);
    expect(err.code).toBe("release_blocked");
    expect(err.message).toBe("Libération impossible");
    expect(err.extraLines).toEqual(["Contrôle microbiologique manquant", "Lot expiré"]);
    const forbidden = await parseError(json(403, { error: { code: "forbidden", message: "Accès refusé", details: { missing: ["quality.release"] } } }));
    expect(forbidden.extraLines[0]).toContain("quality.release");
    expect(describeError(forbidden)).toEqual({ message: "Accès refusé", lines: forbidden.extraLines });
  });

  it("turns validation errors into readable lines and falls back on status messages", async () => {
    const err = await parseError(json(422, { error: { code: "validation_error", message: "Données invalides", details: { errors: [{ loc: ["body", "lines", 0, "quantity"], msg: "doit être > 0" }] } } }));
    expect(err.extraLines).toEqual(["lines.0.quantity : doit être > 0"]);
    const plain = await parseError(new Response("oops", { status: 500 }));
    expect(plain.message).toBe("Erreur interne du serveur.");
  });

  it("maps a network failure to a status-0 ApiError", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const err = await api.get("/stock/summary").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).isNetworkError).toBe(true);
  });
});
