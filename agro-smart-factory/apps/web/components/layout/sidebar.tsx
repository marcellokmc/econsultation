"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { RefreshCw, X } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { visibleNavItems } from "@/lib/nav";
import { t, SLOGAN } from "@/lib/i18n/fr";
import { cn } from "@/lib/utils";
import { Logo } from "./logo";

export function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const { permissions, me } = useAuth();
  const pathname = usePathname();
  const items = visibleNavItems(permissions, Boolean(me?.is_platform_admin));
  return (
    <nav aria-label="Navigation principale" className="flex-1 overflow-y-auto px-2 py-3">
      <ul className="space-y-0.5">
        {items.map((it) => {
          const active = pathname === it.href || pathname.startsWith(`${it.href}/`);
          const Icon = it.icon;
          return (
            <li key={it.href}>
              <Link
                href={it.href}
                onClick={onNavigate}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  active ? "bg-brand-green text-white" : "text-slate-200 hover:bg-white/10 hover:text-white",
                )}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden />
                <span className="truncate">{it.label}</span>
              </Link>
            </li>
          );
        })}
        <li className="mt-2 border-t border-white/10 pt-2">
          <Link
            href="/sync"
            onClick={onNavigate}
            aria-current={pathname === "/sync" ? "page" : undefined}
            className={cn("flex items-center gap-3 rounded-md px-3 py-2 text-sm", pathname === "/sync" ? "bg-brand-green text-white" : "text-slate-300 hover:bg-white/10 hover:text-white")}
          >
            <RefreshCw className="h-4 w-4" aria-hidden />
            {t.nav.sync}
          </Link>
        </li>
      </ul>
    </nav>
  );
}

export function Sidebar() {
  return (
    <aside className="no-print sticky top-0 hidden h-screen w-64 shrink-0 flex-col bg-brand-blue lg:flex" data-testid="sidebar">
      <div className="border-b border-white/10 px-4 py-4">
        <Logo inverted />
      </div>
      <SidebarNav />
      <p className="px-4 py-3 text-[11px] leading-snug text-slate-400">{SLOGAN}</p>
    </aside>
  );
}

export function MobileDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label={t.nav.menu} data-testid="mobile-drawer">
      <div className="absolute inset-0 bg-brand-blue/60" onClick={onClose} aria-hidden />
      <div className="relative flex h-full w-72 max-w-[85vw] flex-col bg-brand-blue shadow-xl">
        <div className="flex items-center justify-between border-b border-white/10 px-4 py-4">
          <Logo inverted />
          <button type="button" onClick={onClose} className="rounded p-1 text-white hover:bg-white/10" aria-label={t.nav.closeMenu}>
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>
        <SidebarNav onNavigate={onClose} />
      </div>
    </div>
  );
}
