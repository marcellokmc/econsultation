/** IndexedDB (via idb): `snapshot` (reference data for offline forms) and `outbox` (queued operations). */
import { deleteDB, openDB, type DBSchema, type IDBPDatabase } from "idb";
import type { OfflineOpType } from "../types";

export type OutboxStatus = "pending" | "rejected" | "done";

export interface OutboxOp {
  client_op_id: string;
  op_type: OfflineOpType;
  payload: Record<string, unknown>;
  client_timestamp: string;
  status: OutboxStatus;
  label?: string;
  attempts: number;
  next_attempt_at: number;
  error_code?: string | null;
  error_message?: string | null;
  result?: unknown;
  synced_at?: string;
}

export interface SnapshotRecord {
  key: string;
  data: unknown;
  saved_at: string;
}

interface AsfDB extends DBSchema {
  snapshot: { key: string; value: SnapshotRecord };
  outbox: { key: string; value: OutboxOp; indexes: { "by-status": OutboxStatus } };
}

const DB_NAME = "asf-offline";
const DB_VERSION = 1;
let dbPromise: Promise<IDBPDatabase<AsfDB>> | null = null;

export function getDb(): Promise<IDBPDatabase<AsfDB>> {
  if (!dbPromise) {
    dbPromise = openDB<AsfDB>(DB_NAME, DB_VERSION, {
      upgrade(db) {
        if (!db.objectStoreNames.contains("snapshot")) db.createObjectStore("snapshot", { keyPath: "key" });
        if (!db.objectStoreNames.contains("outbox")) {
          const store = db.createObjectStore("outbox", { keyPath: "client_op_id" });
          store.createIndex("by-status", "status");
        }
      },
    });
  }
  return dbPromise;
}

/** Tests only: close the cached connection and delete the database. */
export async function resetDbForTests(): Promise<void> {
  if (dbPromise) (await dbPromise).close();
  dbPromise = null;
  await deleteDB(DB_NAME);
}

export async function saveSnapshot(key: string, data: unknown): Promise<void> {
  const db = await getDb();
  await db.put("snapshot", { key, data, saved_at: new Date().toISOString() });
}

export async function readSnapshot<T>(key: string): Promise<{ data: T; saved_at: string } | null> {
  const db = await getDb();
  const rec = await db.get("snapshot", key);
  return rec ? { data: rec.data as T, saved_at: rec.saved_at } : null;
}
