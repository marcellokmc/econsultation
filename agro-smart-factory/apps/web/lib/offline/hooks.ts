"use client";

import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { ApiError } from "../api";
import { useToast } from "@/components/ui/toast";
import type { OfflineOpType } from "../types";
import { countByStatus, enqueue, subscribeOutbox } from "./outbox";

function subscribeOnline(cb: () => void): () => void {
  window.addEventListener("online", cb);
  window.addEventListener("offline", cb);
  return () => {
    window.removeEventListener("online", cb);
    window.removeEventListener("offline", cb);
  };
}

export function useOnline(): boolean {
  return useSyncExternalStore(
    subscribeOnline,
    () => navigator.onLine,
    () => true,
  );
}

export function useOutboxCounts(): { pending: number; rejected: number } {
  const [counts, setCounts] = useState({ pending: 0, rejected: 0 });
  useEffect(() => {
    let alive = true;
    const load = () =>
      countByStatus()
        .then((c) => alive && setCounts({ pending: c.pending, rejected: c.rejected }))
        .catch(() => undefined);
    load();
    const unsub = subscribeOutbox(load);
    return () => {
      alive = false;
      unsub();
    };
  }, []);
  return counts;
}

/**
 * Offline-capable submission: online → call the API; offline (or network failure) → enqueue the
 * operation in the outbox and show "En attente de synchronisation".
 */
export function useOfflineSubmit() {
  const toast = useToast();
  return useCallback(
    async <T,>(opType: OfflineOpType, payload: Record<string, unknown>, online: () => Promise<T>, label?: string): Promise<{ queued: true } | { queued: false; result: T }> => {
      const queue = async () => {
        await enqueue(opType, payload, label);
        toast.queued();
        return { queued: true as const };
      };
      if (typeof navigator !== "undefined" && !navigator.onLine) return queue();
      try {
        return { queued: false as const, result: await online() };
      } catch (e) {
        if (e instanceof ApiError && e.isNetworkError) return queue();
        throw e;
      }
    },
    [toast],
  );
}
