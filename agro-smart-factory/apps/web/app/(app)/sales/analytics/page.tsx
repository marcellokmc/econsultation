"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardContent, CardHeader, EmptyState, ErrorState, Input, PageSkeleton, StatCard } from "@/components/ui";
import { api } from "@/lib/api";
import type { SalesAnalytics } from "@/lib/types";
import { formatMoney, formatNumber, toNumber } from "@/lib/format";
import { daysAgoIso, todayIso } from "@/lib/utils";

function HBar({ data, dataKey, nameKey, currency }: { data: Record<string, unknown>[]; dataKey: string; nameKey: string; currency: string }) {
  return (
    <div style={{ height: Math.max(160, data.length * 36) }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ left: 10, right: 20 }}>
          <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
          <XAxis type="number" tickFormatter={(v: number) => formatNumber(v, 0)} tick={{ fontSize: 11 }} />
          <YAxis type="category" dataKey={nameKey} width={140} tick={{ fontSize: 12 }} />
          <Tooltip formatter={(v) => formatMoney(Number(v), currency)} />
          <Bar dataKey={dataKey} name="Chiffre d'affaires HT" fill="#25845C" radius={[0, 3, 3, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export default function SalesAnalyticsPage() {
  const [from, setFrom] = useState(daysAgoIso(365));
  const [to, setTo] = useState(todayIso());
  const q = useQuery({ queryKey: ["sales", "analytics", from, to], queryFn: () => api.get<SalesAnalytics>("/sales/analytics", { date_from: from, date_to: to }) });
  const d = q.data;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div><label htmlFor="an-from" className="mb-1 block text-sm">Du</label><Input id="an-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
        <div><label htmlFor="an-to" className="mb-1 block text-sm">Au</label><Input id="an-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
      </div>
      {q.isLoading ? <PageSkeleton /> : q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : d && (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <StatCard label="Chiffre d'affaires HT facturé" value={formatMoney(d.total_excl_tax, d.currency)} tone="green" />
            <StatCard label="Produits vendus" value={d.by_product.length} tone="blue" />
            <StatCard label="Clients facturés" value={d.by_customer.length} tone="orange" />
          </div>
          {d.by_month.length === 0 ? <EmptyState title="Aucune facture sur la période" description="Les analyses portent sur les factures émises (hors annulées)." /> : (
            <>
              <Card>
                <CardHeader title="Chiffre d'affaires mensuel" />
                <CardContent>
                  <div className="h-64" role="img" aria-label="Chiffre d'affaires par mois">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={d.by_month.map((m) => ({ ...m, amount: toNumber(m.amount) }))}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                        <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                        <YAxis tickFormatter={(v: number) => formatNumber(v, 0)} width={80} tick={{ fontSize: 11 }} />
                        <Tooltip formatter={(v) => formatMoney(Number(v), d.currency)} />
                        <Bar dataKey="amount" name="CA HT" fill="#122B35" radius={[3, 3, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </CardContent>
              </Card>
              <div className="grid gap-4 lg:grid-cols-2">
                <Card><CardHeader title="Par produit" /><CardContent><HBar data={d.by_product.slice(0, 10).map((p) => ({ name: p.item_name, amount: toNumber(p.amount) }))} dataKey="amount" nameKey="name" currency={d.currency} /></CardContent></Card>
                <Card><CardHeader title="Par client" /><CardContent><HBar data={d.by_customer.slice(0, 10).map((c) => ({ name: c.customer_name, amount: toNumber(c.amount) }))} dataKey="amount" nameKey="name" currency={d.currency} /></CardContent></Card>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
