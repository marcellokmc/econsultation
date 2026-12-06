import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { tokenStore } from "@/lib/api";
import { resetDbForTests } from "@/lib/offline/db";
import { backoffDelay, countByStatus, enqueue, flush, listOps } from "@/lib/offline/outbox";

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("offline outbox", () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  beforeEach(async () => {
    await resetDbForTests();
    localStorage.clear();
    tokenStore.setTokens("a", "r");
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => vi.unstubAllGlobals());

  it("enqueues operations with a unique client_op_id and pending status", async () => {
    const a = await enqueue("stock.receipt", { supplier_id: "s" }, "Réception 1");
    const b = await enqueue("hr.attendance", { employee_id: "e" });
    expect(a.client_op_id).not.toBe(b.client_op_id);
    expect(a.status).toBe("pending");
    expect(await countByStatus()).toMatchObject({ pending: 2, rejected: 0, done: 0 });
  });

  it("flushes in client order and maps applied / duplicate / rejected", async () => {
    const a = await enqueue("stock.receipt", { n: 1 });
    const b = await enqueue("quality.check", { n: 2 });
    const c = await enqueue("energy.reading", { n: 3 });
    fetchMock.mockResolvedValueOnce(
      json(200, {
        results: [
          { client_op_id: a.client_op_id, status: "applied", error_code: null, error_message: null, result: { id: "r1" } },
          { client_op_id: b.client_op_id, status: "duplicate", error_code: null, error_message: null, result: null },
          { client_op_id: c.client_op_id, status: "rejected", error_code: "validation_error", error_message: "Quantité invalide", result: null },
        ],
      }),
    );
    const r = await flush({ force: true });
    expect(r).toMatchObject({ sent: 3, applied: 1, duplicate: 1, rejected: 1, failed: false });
    const body = JSON.parse(String((fetchMock.mock.calls[0] as [string, RequestInit])[1].body)) as { operations: { client_op_id: string; op_type: string }[] };
    expect(body.operations.map((o) => o.client_op_id)).toEqual([a.client_op_id, b.client_op_id, c.client_op_id]);
    const ops = await listOps();
    const byId = new Map(ops.map((o) => [o.client_op_id, o]));
    expect(byId.get(a.client_op_id)?.status).toBe("done");
    expect(byId.get(b.client_op_id)?.status).toBe("done");
    expect(byId.get(c.client_op_id)).toMatchObject({ status: "rejected", error_message: "Quantité invalide" });
  });

  it("does not resend done operations (idempotent flush)", async () => {
    const a = await enqueue("stock.transfer", { n: 1 });
    fetchMock.mockResolvedValueOnce(json(200, { results: [{ client_op_id: a.client_op_id, status: "applied", error_code: null, error_message: null, result: null }] }));
    await flush({ force: true });
    const second = await flush({ force: true });
    expect(second.sent).toBe(0);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("keeps every operation on network failure and schedules a retry with backoff", async () => {
    await enqueue("production.consume", { order_id: "o1" });
    await enqueue("production.output", { order_id: "o1" });
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const r = await flush({ force: true });
    expect(r.failed).toBe(true);
    const ops = await listOps();
    expect(ops).toHaveLength(2);
    for (const o of ops) {
      expect(o.status).toBe("pending");
      expect(o.attempts).toBe(1);
      expect(o.next_attempt_at).toBeGreaterThan(Date.now());
    }
    // Not due yet: a non-forced flush sends nothing.
    expect((await flush()).sent).toBe(0);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("caps the exponential backoff", () => {
    expect(backoffDelay(1)).toBe(2000);
    expect(backoffDelay(2)).toBe(4000);
    expect(backoffDelay(30)).toBe(5 * 60_000);
  });
});
