"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Info, RefreshCw } from "lucide-react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button, Card, CardContent, CardHeader, ErrorState, PageSkeleton, Select, StatCard } from "@/components/ui";
import { PageHeader, RequirePermission } from "@/components/layout/page-header";
import { ReportsPanel } from "@/components/reports-panel";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction } from "@/lib/hooks";
import type { DashboardSummary } from "@/lib/types";
import { formatDate, formatMoney, formatNumber, formatPct, toNumber } from "@/lib/format";
import { label, t } from "@/lib/i18n/fr";
import { cn } from "@/lib/utils";

const shortDate = (d: string) => d.slice(5).split("-").reverse().join("/");

function Dashboard() {
  const { me, can } = useAuth();
  const [days, setDays] = useState("30");
  const q = useQuery({ queryKey: ["dashboard", days], queryFn: () => api.get<DashboardSummary>("/dashboard/summary", { days }), refetchInterval: 5 * 60_000 });
  const refresh = useAction(() => api.post<{ count: number }>("/notifications/refresh"), { success: (r) => `${r.count} alerte(s) générée(s)`, invalidate: [["notifications"], ["dashboard"]] });
  if (q.isLoading) return <PageSkeleton />;
  if (q.error || !q.data) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data;
  const cur = d.currency;
  return (
    <>
      <PageHeader
        title={t.nav.dashboard}
        description={`${me?.active_company_name ?? ""} · du ${formatDate(d.period.from)} au ${formatDate(d.period.to)}`}
        actions={
          <>
            <label htmlFor="db-days" className="sr-only">Période</label>
            <Select id="db-days" value={days} onChange={(e) => setDays(e.target.value)} options={[{ value: "7", label: "7 derniers jours" }, { value: "30", label: "30 derniers jours" }, { value: "90", label: "90 derniers jours" }]} className="w-48" />
            <Button variant="outline" onClick={() => refresh.mutate(undefined)} loading={refresh.isPending}><RefreshCw className="h-4 w-4" aria-hidden /> Actualiser les alertes</Button>
          </>
        }
      />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {d.production && <StatCard label="OF en cours" value={d.production.orders_open} hint={`${d.production.orders_completed} terminés sur la période · rendement moyen ${formatPct(d.production.avg_yield_pct)}`} tone="blue" />}
        {d.sales && <StatCard label="Chiffre d'affaires" value={formatMoney(d.sales.revenue, cur)} hint={`${d.sales.orders_open} commande(s) ouverte(s)`} tone="green" />}
        {d.stock && <StatCard label="Valeur du stock" value={formatMoney(d.stock.stock_value, cur)} hint={`${d.stock.low_stock_count} sous le minimum · ${d.stock.expiring_count} à péremption proche · ${d.stock.lots_in_quarantine} lot(s) en quarantaine`} tone="orange" />}
        {d.quality && <StatCard label="Non-conformités ouvertes" value={d.quality.open_nc} hint={`${d.quality.critical_nc} critique(s) · conformité contrôles ${formatPct(d.quality.checks_pass_rate_pct)} · ${d.quality.haccp_deviations} écart(s) HACCP`} tone="red" />}
        {d.maintenance && <StatCard label="Interventions ouvertes" value={d.maintenance.open_orders} hint={`${formatNumber(d.maintenance.downtime_minutes)} min d'arrêt sur la période`} tone="blue" />}
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        {d.production && (
          <Card className="xl:col-span-1">
            <CardHeader title="Production journalière" />
            <CardContent>
              <div className="h-56" role="img" aria-label="Quantités produites par jour">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.production.produced_by_day.map((x) => ({ date: x.date, quantity: toNumber(x.quantity) }))}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                    <XAxis dataKey="date" tickFormatter={shortDate} tick={{ fontSize: 11 }} minTickGap={16} />
                    <YAxis tick={{ fontSize: 11 }} width={50} tickFormatter={(v: number) => formatNumber(v, 0)} />
                    <Tooltip labelFormatter={(l) => formatDate(String(l))} formatter={(v) => formatNumber(Number(v))} />
                    <Bar dataKey="quantity" name="Produit" fill="#25845C" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>
        )}
        {d.sales && (
          <Card className="xl:col-span-1">
            <CardHeader title="Chiffre d'affaires journalier" />
            <CardContent>
              <div className="h-56" role="img" aria-label="Chiffre d'affaires par jour">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={d.sales.revenue_by_day.map((x) => ({ date: x.date, amount: toNumber(x.amount) }))}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                    <XAxis dataKey="date" tickFormatter={shortDate} tick={{ fontSize: 11 }} minTickGap={16} />
                    <YAxis tick={{ fontSize: 11 }} width={70} tickFormatter={(v: number) => formatNumber(v, 0)} />
                    <Tooltip labelFormatter={(l) => formatDate(String(l))} formatter={(v) => formatMoney(Number(v), cur)} />
                    <Area dataKey="amount" name="CA" stroke="#122B35" fill="#122B35" fillOpacity={0.15} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>
        )}
        <Card className="xl:col-span-1">
          <CardHeader title="Alertes" description={`${d.alerts.length} alerte(s)`} />
          <ul className="max-h-72 divide-y divide-slate-100 overflow-y-auto">
            {d.alerts.length === 0 && <li className="p-4 text-sm text-slate-500">Aucune alerte. Tout est sous contrôle.</li>}
            {d.alerts.map((a, i) => (
              <li key={i} className="flex gap-3 px-4 py-2.5 text-sm">
                {a.level === "info" ? <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" aria-hidden /> : <AlertTriangle className={cn("mt-0.5 h-4 w-4 shrink-0", a.level === "critical" ? "text-danger" : "text-warning")} aria-hidden />}
                <div className="min-w-0">
                  <p className="font-medium">{a.link ? <Link href={a.link} className="hover:underline">{a.title}</Link> : a.title}</p>
                  <p className="text-xs text-slate-600">{a.message}</p>
                  <p className="text-[11px] text-slate-400">{label(a.level)} · {label(a.category)}</p>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      </div>
      {can("reports.read") && <div className="mt-4"><ReportsPanel /></div>}
    </>
  );
}

export default function Page() {
  return (
    <RequirePermission anyOf={["dashboard.read"]}>
      <Dashboard />
    </RequirePermission>
  );
}
