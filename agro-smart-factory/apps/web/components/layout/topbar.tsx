"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Building2, ChevronDown, Cloud, CloudOff, Menu, Search, UserCircle2 } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useOnline, useOutboxCounts } from "@/lib/offline/hooks";
import { DropdownMenu } from "@/components/ui";
import type { NotificationItem, SearchResult } from "@/lib/types";
import { formatDateTime } from "@/lib/format";
import { label, t } from "@/lib/i18n/fr";
import { cn } from "@/lib/utils";
import { ChangePasswordDialog } from "./change-password-dialog";

function GlobalSearch() {
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [open, setOpen] = useState(false);
  const router = useRouter();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(q.trim()), 250);
    return () => clearTimeout(id);
  }, [q]);
  useEffect(() => {
    const onDoc = (e: MouseEvent) => box.current && !box.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);
  const results = useQuery({
    queryKey: ["search", debounced],
    queryFn: () => api.get<SearchResult[]>("/search", { q: debounced }),
    enabled: debounced.length >= 2,
    retry: false,
  });
  return (
    <div ref={box} className="relative w-full max-w-md">
      <label htmlFor="global-search" className="sr-only">
        {t.common.search}
      </label>
      <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
      <input
        id="global-search"
        type="search"
        role="combobox"
        aria-expanded={open && debounced.length >= 2}
        aria-controls="global-search-results"
        aria-autocomplete="list"
        value={q}
        onChange={(e) => {
          setQ(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
        placeholder={t.topbar.searchPlaceholder}
        className="h-9 w-full rounded-md border border-slate-300 bg-brand-grey pr-3 pl-9 text-sm focus:border-brand-green focus:bg-white focus:ring-2 focus:ring-brand-green/30 focus:outline-none"
      />
      {open && debounced.length >= 2 && (
        <div id="global-search-results" role="listbox" className="absolute z-40 mt-1 max-h-96 w-full overflow-y-auto rounded-md border border-slate-200 bg-white py-1 shadow-lg">
          {results.isLoading && <p className="px-3 py-2 text-sm text-slate-500">{t.common.loading}</p>}
          {results.isError && <p className="px-3 py-2 text-sm text-danger">Recherche indisponible.</p>}
          {results.data && results.data.length === 0 && <p className="px-3 py-2 text-sm text-slate-500">Aucun résultat.</p>}
          {results.data?.map((r) => (
            <button
              key={`${r.type}-${r.id}`}
              role="option"
              aria-selected={false}
              type="button"
              onClick={() => {
                setOpen(false);
                setQ("");
                router.push(r.link);
              }}
              className="flex w-full items-start gap-2 px-3 py-2 text-left text-sm hover:bg-brand-grey"
            >
              <span className="mt-0.5 rounded bg-brand-grey px-1.5 text-[10px] font-semibold text-slate-600 uppercase">{label(r.type)}</span>
              <span className="min-w-0">
                <span className="block truncate font-medium">{r.label}</span>
                {r.sublabel && <span className="block truncate text-xs text-slate-500">{r.sublabel}</span>}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Notifications() {
  const [open, setOpen] = useState(false);
  const qc = useQueryClient();
  const router = useRouter();
  const ref = useRef<HTMLDivElement>(null);
  const q = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api.get<NotificationItem[]>("/notifications"),
    refetchInterval: 120_000,
    retry: false,
  });
  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  const items = q.data ?? [];
  const unread = items.filter((n) => !n.read_at).length;
  const markRead = async (n: NotificationItem) => {
    try {
      await api.post(`/notifications/${n.id}/read`);
    } catch {
      // ignore: navigation still happens
    }
    qc.invalidateQueries({ queryKey: ["notifications"] });
    setOpen(false);
    if (n.link) router.push(n.link);
  };
  const markAll = async () => {
    await api.post("/notifications/read-all").catch(() => undefined);
    qc.invalidateQueries({ queryKey: ["notifications"] });
  };
  return (
    <div className="relative" ref={ref}>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-label={`${t.topbar.notifications}${unread ? ` (${unread} non lues)` : ""}`} className="relative rounded-md p-2 text-brand-blue hover:bg-brand-grey">
        <Bell className="h-5 w-5" aria-hidden />
        {unread > 0 && <span className="absolute top-1 right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] font-bold text-white">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-1 w-80 max-w-[90vw] rounded-md border border-slate-200 bg-white shadow-lg" role="region" aria-label={t.topbar.notifications}>
          <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2">
            <span className="text-sm font-semibold">{t.topbar.notifications}</span>
            {unread > 0 && (
              <button type="button" className="text-xs text-brand-green hover:underline" onClick={markAll}>
                {t.topbar.markAllRead}
              </button>
            )}
          </div>
          <div className="max-h-96 overflow-y-auto">
            {q.isError && <p className="px-3 py-4 text-sm text-slate-500">Notifications indisponibles.</p>}
            {!q.isError && items.length === 0 && <p className="px-3 py-4 text-sm text-slate-500">{t.topbar.noNotifications}</p>}
            {items.map((n) => (
              <button key={n.id} type="button" onClick={() => markRead(n)} className={cn("block w-full border-b border-slate-50 px-3 py-2 text-left text-sm hover:bg-brand-grey", !n.read_at && "bg-sky-50/50")}>
                <span className="block font-medium">{n.title}</span>
                {n.message && <span className="block text-xs text-slate-600">{n.message}</span>}
                <span className="block text-[11px] text-slate-400">{formatDateTime(n.created_at)}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function SyncIndicator() {
  const online = useOnline();
  const { pending, rejected } = useOutboxCounts();
  const text = online ? t.topbar.online : t.topbar.offline;
  return (
    <Link
      href="/sync"
      className={cn("flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium", online ? "text-brand-green" : "bg-amber-50 text-warning")}
      aria-label={`${text}. ${pending} ${t.topbar.pendingOps}${rejected ? `, ${rejected} rejetée(s)` : ""}`}
      data-testid="sync-indicator"
    >
      {online ? <Cloud className="h-4 w-4" aria-hidden /> : <CloudOff className="h-4 w-4" aria-hidden />}
      <span className="hidden sm:inline">{text}</span>
      {pending > 0 && <span className="rounded-full bg-brand-orange px-1.5 text-[10px] text-brand-blue">{pending}</span>}
      {rejected > 0 && <span className="rounded-full bg-danger px-1.5 text-[10px] text-white">{rejected}</span>}
    </Link>
  );
}

function CompanySwitcher() {
  const { me, switchCompany } = useAuth();
  if (!me || me.memberships.length === 0) return null;
  if (me.memberships.length === 1) {
    return (
      <span className="hidden max-w-48 items-center gap-1.5 truncate text-sm font-medium md:flex">
        <Building2 className="h-4 w-4 shrink-0 text-slate-400" aria-hidden />
        <span className="truncate">{me.active_company_name}</span>
      </span>
    );
  }
  return (
    <div className="hidden items-center gap-1.5 md:flex">
      <Building2 className="h-4 w-4 text-slate-400" aria-hidden />
      <label htmlFor="company-switcher" className="sr-only">
        {t.auth.switchCompany}
      </label>
      <select id="company-switcher" value={me.active_company_id ?? ""} onChange={(e) => switchCompany(e.target.value)} className="h-8 max-w-52 rounded-md border border-slate-300 bg-white px-2 text-sm">
        {me.memberships.map((m) => (
          <option key={m.company_id} value={m.company_id}>
            {m.company_name}
          </option>
        ))}
      </select>
    </div>
  );
}

export function Topbar({ onMenu }: { onMenu: () => void }) {
  const { me, logout, switchCompany } = useAuth();
  const [pwd, setPwd] = useState(false);
  const multi = (me?.memberships.length ?? 0) > 1;
  return (
    <header className="no-print sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-slate-200 bg-white px-3 sm:px-4">
      <button type="button" onClick={onMenu} className="rounded-md p-2 text-brand-blue hover:bg-brand-grey lg:hidden" aria-label={t.nav.openMenu} data-testid="menu-button">
        <Menu className="h-5 w-5" aria-hidden />
      </button>
      <div className="min-w-0 flex-1">{me?.active_company_id && <GlobalSearch />}</div>
      <SyncIndicator />
      <CompanySwitcher />
      {me?.active_company_id && <Notifications />}
      <DropdownMenu
        label={t.topbar.userMenu}
        trigger={
          <>
            <UserCircle2 className="h-6 w-6" aria-hidden />
            <ChevronDown className="hidden h-4 w-4 sm:block" aria-hidden />
          </>
        }
        header={
          <div>
            <p className="font-medium">{me?.full_name}</p>
            <p className="text-xs text-slate-500">{me?.email}</p>
            {me?.active_company_name && <p className="mt-1 text-xs text-slate-500">{me.active_company_name}</p>}
          </div>
        }
        items={[
          ...(multi && me
            ? me.memberships
                .filter((m) => m.company_id !== me.active_company_id)
                .map((m) => ({ label: `↪ ${m.company_name}`, onSelect: () => switchCompany(m.company_id) }))
            : []),
          { label: t.auth.changePassword, onSelect: () => setPwd(true) },
          { label: t.auth.logout, onSelect: () => void logout(), danger: true },
        ]}
      />
      <ChangePasswordDialog open={pwd} onOpenChange={setPwd} />
    </header>
  );
}
