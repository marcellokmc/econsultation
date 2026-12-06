import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { label } from "@/lib/i18n/fr";

export type BadgeTone = "grey" | "green" | "orange" | "red" | "blue" | "purple";

const tones: Record<BadgeTone, string> = {
  grey: "bg-slate-100 text-slate-700 ring-slate-200",
  green: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  orange: "bg-amber-50 text-amber-800 ring-amber-200",
  red: "bg-red-50 text-red-800 ring-red-200",
  blue: "bg-sky-50 text-sky-800 ring-sky-200",
  purple: "bg-violet-50 text-violet-800 ring-violet-200",
};

export function Badge({ tone = "grey", children, className }: { tone?: BadgeTone; children: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ring-1 ring-inset", tones[tone], className)}>
      {children}
    </span>
  );
}

const STATUS_TONES: Record<string, BadgeTone> = {
  released: "green",
  approved: "green",
  active: "green",
  validated: "green",
  completed: "green",
  closed: "grey",
  done: "green",
  verified: "green",
  paid: "green",
  pass: "green",
  received: "green",
  shipped: "green",
  invoiced: "blue",
  operational: "green",
  present: "green",
  passed: "green",
  applied: "green",
  quarantine: "orange",
  draft: "grey",
  planned: "blue",
  requested: "blue",
  in_progress: "blue",
  confirmed: "blue",
  sent: "blue",
  issued: "blue",
  open: "orange",
  investigating: "orange",
  action_pending: "orange",
  partially_shipped: "orange",
  partially_paid: "orange",
  partially_received: "orange",
  trial: "blue",
  maintenance: "orange",
  late: "orange",
  minor: "orange",
  pending: "orange",
  synced: "green",
  warning: "orange",
  high: "orange",
  rejected: "red",
  blocked: "red",
  cancelled: "grey",
  suspended: "red",
  fail: "red",
  failed: "red",
  down: "red",
  absent: "red",
  critical: "red",
  major: "red",
  urgent: "red",
  overdue: "red",
  past_due: "red",
  archived: "grey",
  inactive: "grey",
  retired: "grey",
  info: "blue",
  duplicate: "grey",
};

export function StatusBadge({ status, className }: { status: string | null | undefined; className?: string }) {
  if (!status) return <span className="text-slate-400">—</span>;
  return (
    <Badge tone={STATUS_TONES[status] ?? "grey"} className={className}>
      {label(status)}
    </Badge>
  );
}
