import { APP_NAME } from "@/lib/i18n/fr";
import { cn } from "@/lib/utils";

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={cn("h-9 w-9", className)} aria-hidden focusable="false">
      <rect width="64" height="64" rx="14" fill="#122B35" />
      <path d="M14 46V30l10-6v6l10-6v6l10-6v22z" fill="#25845C" />
      <path d="M40 22c0-7 5-11 12-11 0 7-4 12-12 11z" fill="#E7AD43" />
      <path d="M40 22c2-4 5-7 9-8" stroke="#122B35" strokeWidth="1.5" fill="none" />
      <rect x="14" y="46" width="36" height="4" rx="1" fill="#F2F5F6" />
    </svg>
  );
}

export function Logo({ inverted = false, compact = false }: { inverted?: boolean; compact?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2">
      <LogoMark />
      {!compact && (
        <span className={cn("leading-tight font-bold tracking-tight", inverted ? "text-white" : "text-brand-blue")}>
          <span className="block text-sm">AGRO SMART</span>
          <span className="block text-xs text-brand-orange">FACTORY</span>
          <span className="sr-only">{APP_NAME}</span>
        </span>
      )}
    </span>
  );
}
