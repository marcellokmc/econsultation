"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardContent, CardHeader, ErrorState, Input, Skeleton, StatCard, Tabs } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { PageHeader, RequirePermission } from "@/components/layout/page-header";
import { ReportsPanel } from "@/components/reports-panel";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { FinanceSummary, OrderCost, ProductCost } from "@/lib/types";
import { formatDate, formatMoney, formatNumber, formatPct, formatQty, toNumber } from "@/lib/format";
import { t } from "@/lib/i18n/fr";
import { cn, daysAgoIso, todayIso } from "@/lib/utils";

const varianceClass = (v: number | null) => (v === null ? "" : v > 5 ? "font-medium text-danger" : v < -5 ? "font-medium text-brand-green" : "");

function Finance() {
  const { can } = useAuth();
  const [from, setFrom] = useState(daysAgoIso(30));
  const [to, setTo] = useState(todayIso());
  const [tab, setTab] = useState("products");
  const period = { date_from: from, date_to: to };
  const summary = useQuery({ queryKey: ["finance", "summary", from, to], queryFn: () => api.get<FinanceSummary>("/finance/summary", period) });
  const products = useQuery({ queryKey: ["finance", "products", from, to], queryFn: () => api.get<ProductCost[]>("/finance/product-costs", period), enabled: tab === "products" });
  const orders = useQuery({ queryKey: ["finance", "orders", from, to], queryFn: () => api.get<OrderCost[]>("/finance/order-costs", period), enabled: tab === "orders" });
  const s = summary.data;
  const cur = s?.currency ?? "XOF";
  const breakdown = s ? [
    { name: "Matières", value: toNumber(s.materials) },
    { name: "Main-d'œuvre", value: toNumber(s.labor) },
    { name: "Énergie", value: toNumber(s.energy) },
    { name: "Machines", value: toNumber(s.machine) },
    { name: "Frais généraux", value: toNumber(s.overhead) },
    { name: "Maintenance", value: toNumber(s.maintenance) },
  ] : [];
  return (
    <>
      <PageHeader
        title={t.nav.finance}
        description="Coûts de revient, marges et écarts théorique / réel."
        actions={
          <div className="flex flex-wrap items-end gap-2">
            <div><label htmlFor="fi-from" className="mb-1 block text-xs">Du</label><Input id="fi-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
            <div><label htmlFor="fi-to" className="mb-1 block text-xs">Au</label><Input id="fi-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
          </div>
        }
      />
      {summary.isLoading && <Skeleton className="h-28" />}
      {summary.error && <ErrorState error={summary.error} onRetry={() => summary.refetch()} />}
      {s && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Chiffre d'affaires" value={formatMoney(s.revenue, cur)} tone="green" />
            <StatCard label="Coût des ventes" value={formatMoney(s.cost_of_goods_sold, cur)} tone="orange" />
            <StatCard label="Marge brute" value={formatMoney(s.gross_margin, cur)} hint={`Taux de marge ${formatPct(s.gross_margin_pct)}`} tone={toNumber(s.gross_margin) < 0 ? "red" : "blue"} />
            <StatCard label="Coût total de production" value={formatMoney(s.production_total, cur)} tone="blue" />
          </div>
          <Card className="mt-4">
            <CardHeader title="Répartition des coûts de production" />
            <CardContent>
              <div className="h-56" role="img" aria-label="Répartition des coûts">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={breakdown} layout="vertical" margin={{ left: 20, right: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
                    <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v: number) => formatNumber(v, 0)} />
                    <YAxis type="category" dataKey="name" tick={{ fontSize: 11 }} width={100} />
                    <Tooltip formatter={(v) => formatMoney(Number(v), cur)} />
                    <Bar dataKey="value" name="Coût" fill="#122B35" radius={[0, 3, 3, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>
        </>
      )}
      <div className="mt-4">
        <Tabs value={tab} onChange={setTab} items={[{ value: "products", label: "Coût par produit" }, { value: "orders", label: "Coût par OF clôturé" }]} />
        <div className="mt-3">
          {tab === "products" && (
            <DataTable
              columns={[
                { key: "p", header: "Produit", cell: (p) => <span className="font-medium">{p.code} — {p.name}</span>, csv: (p) => `${p.code} ${p.name}` },
                { key: "q", header: "Produit (qté)", cell: (p) => formatQty(p.produced_quantity, p.unit), align: "right", csv: (p) => p.produced_quantity },
                { key: "th", header: "Coût théorique / u", cell: (p) => formatMoney(p.theoretical_unit_cost, cur), align: "right", csv: (p) => p.theoretical_unit_cost },
                { key: "re", header: "Coût réel / u", cell: (p) => formatMoney(p.actual_unit_cost, cur), align: "right", csv: (p) => p.actual_unit_cost },
                { key: "v", header: "Écart", cell: (p) => <span className={varianceClass(p.variance_pct)}>{formatPct(p.variance_pct)}</span>, align: "right", csv: (p) => p.variance_pct },
                { key: "pv", header: "Prix de vente", cell: (p) => formatMoney(p.sale_price, cur), align: "right", csv: (p) => p.sale_price },
                { key: "m", header: "Marge / u", cell: (p) => <span className={cn(p.unit_margin !== null && toNumber(p.unit_margin) < 0 && "font-medium text-danger")}>{formatMoney(p.unit_margin, cur)}</span>, align: "right", csv: (p) => p.unit_margin },
                { key: "mp", header: "Taux de marge", cell: (p) => formatPct(p.margin_pct), align: "right", csv: (p) => p.margin_pct },
              ]}
              rows={products.data}
              rowKey={(p) => p.item_id}
              isLoading={products.isLoading}
              error={products.error}
              onRetry={() => products.refetch()}
              exportName={`couts-produits-${from}-${to}`}
              empty={{ title: "Aucun produit fini", description: "Les coûts apparaissent dès qu'un produit fini a une recette approuvée ou une production." }}
            />
          )}
          {tab === "orders" && (
            <DataTable
              columns={[
                { key: "n", header: "OF", cell: (o) => <span className="font-medium">{o.number}</span>, csv: (o) => o.number },
                { key: "d", header: "Clôturé le", cell: (o) => formatDate(o.closed_at), csv: (o) => o.closed_at },
                { key: "p", header: "Produit", cell: (o) => o.product.name, csv: (o) => o.product.name },
                { key: "q", header: "Produit / prévu", cell: (o) => `${formatNumber(o.produced_quantity)} / ${formatQty(o.planned_quantity, o.product.unit)}`, align: "right", csv: (o) => o.produced_quantity },
                { key: "mat", header: "Matières", cell: (o) => formatMoney(o.materials, cur), align: "right", csv: (o) => o.materials },
                { key: "lab", header: "M.-d'œuvre", cell: (o) => formatMoney(o.labor, cur), align: "right", csv: (o) => o.labor },
                { key: "en", header: "Énergie", cell: (o) => formatMoney(o.energy, cur), align: "right", csv: (o) => o.energy },
                { key: "th", header: "Théorique", cell: (o) => formatMoney(o.theoretical_total, cur), align: "right", csv: (o) => o.theoretical_total },
                { key: "re", header: "Réel", cell: (o) => formatMoney(o.actual_total, cur), align: "right", csv: (o) => o.actual_total },
                { key: "v", header: "Écart", cell: (o) => <span className={varianceClass(o.variance_pct)}>{formatPct(o.variance_pct)}</span>, align: "right", csv: (o) => o.variance_pct },
                { key: "u", header: "Coût réel / u", cell: (o) => formatMoney(o.actual_unit_cost, cur), align: "right", csv: (o) => o.actual_unit_cost },
              ]}
              rows={orders.data}
              rowKey={(o) => o.order_id}
              isLoading={orders.isLoading}
              error={orders.error}
              onRetry={() => orders.refetch()}
              exportName={`couts-of-${from}-${to}`}
              empty={{ title: "Aucun OF clôturé sur la période", description: "Le coût réel d'un OF est figé à sa clôture." }}
            />
          )}
        </div>
      </div>
      {can("reports.read") && <div className="mt-6"><ReportsPanel /></div>}
    </>
  );
}

export default function Page() {
  return (
    <RequirePermission anyOf={["finance.read"]}>
      <Finance />
    </RequirePermission>
  );
}
