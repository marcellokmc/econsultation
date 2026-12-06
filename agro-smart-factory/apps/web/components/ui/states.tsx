import type { ReactNode } from "react";
import { AlertTriangle, Inbox } from "lucide-react";
import { Button } from "./button";
import { describeError } from "@/lib/api";
import { t } from "@/lib/i18n/fr";
import { cn } from "@/lib/utils";

export function EmptyState({ title, description, action, icon, className }: { title: string; description?: ReactNode; action?: ReactNode; icon?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-2 px-4 py-10 text-center", className)}>
      <div className="rounded-full bg-brand-grey p-3 text-slate-400" aria-hidden>
        {icon ?? <Inbox className="h-6 w-6" />}
      </div>
      <p className="font-medium text-brand-blue">{title}</p>
      {description && <p className="max-w-md text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry, className }: { error: unknown; onRetry?: () => void; className?: string }) {
  const { message, lines } = describeError(error);
  return (
    <div role="alert" className={cn("flex flex-col items-center justify-center gap-2 px-4 py-10 text-center", className)}>
      <div className="rounded-full bg-red-50 p-3 text-danger" aria-hidden>
        <AlertTriangle className="h-6 w-6" />
      </div>
      <p className="font-medium text-brand-blue">{t.common.errorTitle}</p>
      <p className="max-w-md text-sm text-slate-600">{message}</p>
      {lines.length > 0 && (
        <ul className="list-disc text-left text-sm text-slate-600">
          {lines.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      )}
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry} className="mt-2">
          {t.common.retry}
        </Button>
      )}
    </div>
  );
}

export function InlineAlert({ tone = "info", title, children }: { tone?: "info" | "warning" | "danger" | "success"; title?: string; children?: ReactNode }) {
  const tones = {
    info: "border-sky-200 bg-sky-50 text-sky-900",
    warning: "border-amber-200 bg-amber-50 text-amber-900",
    danger: "border-red-200 bg-red-50 text-red-900",
    success: "border-emerald-200 bg-emerald-50 text-emerald-900",
  } as const;
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={cn("rounded-md border px-3 py-2 text-sm", tones[tone])}>
      {title && <p className="font-medium">{title}</p>}
      {children}
    </div>
  );
}
