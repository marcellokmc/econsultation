"use client";

import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { CheckCircle2, Info, X, XCircle, CloudOff } from "lucide-react";
import { describeError } from "@/lib/api";
import { cn } from "@/lib/utils";
import { t } from "@/lib/i18n/fr";

type Variant = "success" | "error" | "info" | "offline";
interface ToastItem {
  id: number;
  title: string;
  description?: string;
  lines?: string[];
  variant: Variant;
}
interface ToastApi {
  toast: (t: Omit<ToastItem, "id">) => void;
  success: (title: string, description?: string) => void;
  error: (err: unknown, title?: string) => void;
  queued: () => void;
}

const ToastContext = createContext<ToastApi | null>(null);
let counter = 0;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const remove = useCallback((id: number) => setItems((xs) => xs.filter((x) => x.id !== id)), []);
  const toast = useCallback(
    (item: Omit<ToastItem, "id">) => {
      const id = ++counter;
      setItems((xs) => [...xs.slice(-3), { ...item, id }]);
      setTimeout(() => remove(id), item.variant === "error" ? 9000 : 5000);
    },
    [remove],
  );
  const api = useMemo<ToastApi>(
    () => ({
      toast,
      success: (title, description) => toast({ title, description, variant: "success" }),
      error: (err, title) => {
        const { message, lines } = describeError(err);
        toast({ title: title ?? message, description: title ? message : undefined, lines, variant: "error" });
      },
      queued: () => toast({ title: t.common.queuedOffline, description: t.common.queuedOfflineDesc, variant: "offline" }),
    }),
    [toast],
  );
  const icons = { success: CheckCircle2, error: XCircle, info: Info, offline: CloudOff };
  const colors = { success: "border-l-brand-green", error: "border-l-danger", info: "border-l-brand-blue", offline: "border-l-brand-orange" };
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div aria-live="polite" aria-atomic="false" className="no-print pointer-events-none fixed right-0 bottom-0 z-[60] flex w-full max-w-sm flex-col gap-2 p-4">
        {items.map((it) => {
          const Icon = icons[it.variant];
          return (
            <div key={it.id} role={it.variant === "error" ? "alert" : "status"} className={cn("animate-toast-in pointer-events-auto flex gap-3 rounded-md border border-l-4 border-slate-200 bg-white p-3 shadow-lg", colors[it.variant])}>
              <Icon className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
              <div className="min-w-0 flex-1 text-sm">
                <p className="font-medium text-brand-blue">{it.title}</p>
                {it.description && <p className="text-slate-600">{it.description}</p>}
                {it.lines && it.lines.length > 0 && (
                  <ul className="mt-1 list-disc pl-4 text-slate-600">
                    {it.lines.map((l) => (
                      <li key={l}>{l}</li>
                    ))}
                  </ul>
                )}
              </div>
              <button type="button" onClick={() => remove(it.id)} aria-label={t.common.close} className="h-6 w-6 shrink-0 rounded text-slate-400 hover:text-slate-700">
                <X className="h-4 w-4" aria-hidden />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside <ToastProvider>");
  return ctx;
}
