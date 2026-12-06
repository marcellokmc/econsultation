/**
 * Offline outbox: operations are stored in IndexedDB with a client_op_id (UUID) and an ISO
 * client_timestamp, then flushed to POST /api/v1/sync/operations (≤ 100 per call) when online.
 * - applied / duplicate → marked done (server is idempotent on client_op_id);
 * - rejected → kept with the error for user review (/sync page), never retried automatically;
 * - network or server failure → kept pending, retried with exponential backoff. Ops are never dropped.
 * Quality release, recipe approval, OF closure and adjustments are NOT allowed offline (server rule).
 */
import { api, ApiError } from "../api";
import type { OfflineOpType, SyncOperationResult } from "../types";
import { getDb, type OutboxOp } from "./db";

const BATCH = 100;
const BASE_DELAY_MS = 2_000;
const MAX_DELAY_MS = 5 * 60_000;

type Listener = () => void;
const listeners = new Set<Listener>();
export function subscribeOutbox(fn: Listener): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
function emit(): void {
  listeners.forEach((fn) => fn());
}

function uuid(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  // RFC4122 v4 fallback
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

export function backoffDelay(attempts: number): number {
  return Math.min(MAX_DELAY_MS, BASE_DELAY_MS * 2 ** Math.max(0, attempts - 1));
}

let lastTimestamp = 0;
/** Strictly increasing client timestamps keep replay order even for ops queued in the same millisecond. */
function nextTimestamp(): string {
  lastTimestamp = Math.max(Date.now(), lastTimestamp + 1);
  return new Date(lastTimestamp).toISOString();
}

export async function enqueue(opType: OfflineOpType, payload: Record<string, unknown>, label?: string): Promise<OutboxOp> {
  const op: OutboxOp = {
    client_op_id: uuid(),
    op_type: opType,
    payload,
    client_timestamp: nextTimestamp(),
    status: "pending",
    label,
    attempts: 0,
    next_attempt_at: 0,
  };
  const db = await getDb();
  await db.put("outbox", op);
  emit();
  return op;
}

export async function listOps(): Promise<OutboxOp[]> {
  const db = await getDb();
  const all = await db.getAll("outbox");
  return all.sort((a, b) => a.client_timestamp.localeCompare(b.client_timestamp));
}

export async function countByStatus(): Promise<{ pending: number; rejected: number; done: number }> {
  const db = await getDb();
  const [pending, rejected, done] = await Promise.all([
    db.countFromIndex("outbox", "by-status", "pending"),
    db.countFromIndex("outbox", "by-status", "rejected"),
    db.countFromIndex("outbox", "by-status", "done"),
  ]);
  return { pending, rejected, done };
}

export async function removeOp(id: string): Promise<void> {
  const db = await getDb();
  await db.delete("outbox", id);
  emit();
}

/** Put a rejected op back in the queue (after the user fixed the cause, e.g. stock). */
export async function retryOp(id: string): Promise<void> {
  const db = await getDb();
  const op = await db.get("outbox", id);
  if (!op) return;
  await db.put("outbox", { ...op, status: "pending", attempts: 0, next_attempt_at: 0, error_code: null, error_message: null });
  emit();
}

export async function clearDone(): Promise<void> {
  const db = await getDb();
  const done = await db.getAllFromIndex("outbox", "by-status", "done");
  const tx = db.transaction("outbox", "readwrite");
  await Promise.all([...done.map((o) => tx.store.delete(o.client_op_id)), tx.done]);
  emit();
}

export interface FlushResult {
  sent: number;
  applied: number;
  duplicate: number;
  rejected: number;
  failed: boolean;
  error?: string;
}

let flushing: Promise<FlushResult> | null = null;

/** Send due pending ops. Concurrent calls share the same flush. */
export function flush(opts: { force?: boolean } = {}): Promise<FlushResult> {
  if (flushing) return flushing;
  flushing = doFlush(opts.force ?? false).finally(() => {
    flushing = null;
  });
  return flushing;
}

async function doFlush(force: boolean): Promise<FlushResult> {
  const result: FlushResult = { sent: 0, applied: 0, duplicate: 0, rejected: 0, failed: false };
  const db = await getDb();
  const now = Date.now();
  const due = (await db.getAllFromIndex("outbox", "by-status", "pending"))
    .filter((o) => force || o.next_attempt_at <= now)
    .sort((a, b) => a.client_timestamp.localeCompare(b.client_timestamp));
  for (let i = 0; i < due.length; i += BATCH) {
    const batch = due.slice(i, i + BATCH);
    let results: SyncOperationResult[];
    try {
      const res = await api.post<{ results: SyncOperationResult[] }>("/sync/operations", {
        operations: batch.map((o) => ({ client_op_id: o.client_op_id, op_type: o.op_type, payload: o.payload, client_timestamp: o.client_timestamp })),
      });
      results = res.results ?? [];
    } catch (e) {
      // Network / server failure: keep every op, schedule a retry with backoff.
      result.failed = true;
      result.error = e instanceof ApiError || e instanceof Error ? e.message : String(e);
      const tx = db.transaction("outbox", "readwrite");
      await Promise.all([
        ...batch.map((o) => {
          const attempts = o.attempts + 1;
          return tx.store.put({ ...o, attempts, next_attempt_at: Date.now() + backoffDelay(attempts), error_message: result.error ?? null });
        }),
        tx.done,
      ]);
      emit();
      return result;
    }
    result.sent += batch.length;
    const byId = new Map(results.map((r) => [r.client_op_id, r]));
    const tx = db.transaction("outbox", "readwrite");
    const writes: Promise<unknown>[] = [];
    for (const op of batch) {
      const r = byId.get(op.client_op_id);
      if (!r) {
        // No answer for this op: keep it pending for the next flush.
        const attempts = op.attempts + 1;
        writes.push(tx.store.put({ ...op, attempts, next_attempt_at: Date.now() + backoffDelay(attempts) }));
        continue;
      }
      if (r.status === "applied" || r.status === "duplicate") {
        result[r.status] += 1;
        writes.push(tx.store.put({ ...op, status: "done", result: r.result, error_code: null, error_message: null, synced_at: new Date().toISOString() }));
      } else {
        result.rejected += 1;
        writes.push(tx.store.put({ ...op, status: "rejected", error_code: r.error_code, error_message: r.error_message, attempts: op.attempts + 1 }));
      }
    }
    await Promise.all([...writes, tx.done]);
    emit();
  }
  return result;
}

let started = false;
/** Flush on reconnection and periodically while online. Safe to call several times. */
export function startAutoFlush(intervalMs = 30_000): () => void {
  if (started || typeof window === "undefined") return () => undefined;
  started = true;
  const tick = () => {
    if (navigator.onLine) void flush().catch(() => undefined);
  };
  window.addEventListener("online", tick);
  const timer = window.setInterval(tick, intervalMs);
  tick();
  return () => {
    started = false;
    window.removeEventListener("online", tick);
    window.clearInterval(timer);
  };
}
