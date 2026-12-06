/**
 * Offline read-through cache for reference data (units, items, warehouses, employees…).
 *
 * Successful GETs are copied into IndexedDB (per tenant); when the network is unreachable
 * the last copy is returned so that offline-capable forms still have their option lists.
 * Only reference/operational lists used by offline forms go through here — never write paths.
 */
import { ApiError, tokenStore } from "@/lib/api";
import { readSnapshot, saveSnapshot } from "./db";

const cacheKey = (key: string) => `cache:${tokenStore.getTenant() ?? "none"}:${key}`;

export async function cachedFetch<T>(key: string, fetcher: () => Promise<T>): Promise<T> {
  try {
    const data = await fetcher();
    saveSnapshot(cacheKey(key), data).catch(() => undefined);
    return data;
  } catch (e) {
    if (e instanceof ApiError && e.isNetworkError) {
      const rec = await readSnapshot<T>(cacheKey(key)).catch(() => null);
      if (rec) return rec.data;
    }
    throw e;
  }
}
