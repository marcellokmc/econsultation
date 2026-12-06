"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardContent, CardHeader, ErrorState, Input, PageSkeleton, StatCard, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { EnergyIndicators } from "@/lib/types";
import { formatMoney, formatNumber, formatPct, formatQty, toNumber } from "@/lib/format";
import { label } from "@/lib/i18n/fr";
import { daysAgoIso, todayIso } from "@/lib/utils";

export default function IndicatorsPage() {
  const { currency } = useAuth();
  const [from, setFrom] = useState(daysAgoIso(30));
  const [to, setTo] = useState(todayIso());
  const q = useQuery({ queryKey: ["energy", "indicators", from, to], queryFn: () => api.get<EnergyIndicators>("/energy/indicators", { date_from: from, date_to: to }) });
  const filters = (
    <div className="mb-4 flex flex-wrap items-end gap-3">
      <div><label htmlFor="ei-from" className="mb-1 block text-sm">Du</label><Input id="ei-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
      <div><label htmlFor="ei-to" className="mb-1 block text-sm">Au</label><Input id="ei-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
    </div>
  );
  if (q.isLoading) return <>{filters}<PageSkeleton /></>;
  if (q.error || !q.data) return <>{filters}<ErrorState error={q.error} onRetry={() => q.refetch()} /></>;
  const d = q.data;
  const totalCost = d.by_resource.reduce((s, r) => s + toNumber(r.cost), 0);
  return (
    <>
      {filters}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Coût énergie et eau" value={formatMoney(totalCost, currency)} tone="blue" />
        <StatCard label="Déchets" value={formatQty(d.waste.total_kg, "kg")} tone="orange" />
        <StatCard label="Taux de valorisation" value={formatPct(d.waste.recovery_rate_pct)} hint="Part recyclée, compostée ou donnée aux animaux" tone="green" />
        <StatCard label="Production" value={d.produced.length ? d.produced.map((p) => formatQty(p.quantity, p.unit)).join(" · ") : "—"} tone="blue" />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title="Coût par ressource" />
          <CardContent>
            {d.by_resource.length === 0 ? <p className="text-sm text-slate-500">Aucun relevé sur la période.</p> : (
              <div className="h-60" role="img" aria-label="Coût par ressource">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.by_resource.map((r) => ({ name: label(r.resource_type), cost: toNumber(r.cost) }))}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} width={70} tickFormatter={(v: number) => formatNumber(v, 0)} />
                    <Tooltip formatter={(v) => formatMoney(Number(v), currency)} />
                    <Bar dataKey="cost" name="Coût" fill="#E7AD43" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader title="Consommations et intensité" description="Consommation rapportée à la quantité produite sur la période." />
          <Table>
            <THead><tr><TH>Ressource</TH><TH className="text-right">Quantité</TH><TH className="text-right">Coût</TH><TH className="text-right">Par unité produite</TH></tr></THead>
            <TBody>
              {d.by_resource.map((r) => {
                const intens = d.intensity.filter((i) => i.resource_type === r.resource_type && i.unit === r.unit);
                return (
                  <TR key={`${r.resource_type}-${r.unit}`}>
                    <TD className="font-medium">{label(r.resource_type)}</TD>
                    <TD className="text-right">{formatQty(r.quantity, r.unit)}</TD>
                    <TD className="text-right">{formatMoney(r.cost, currency)}</TD>
                    <TD className="text-right">{intens.length ? intens.map((i) => `${formatNumber(i.per_unit_produced, 3)} ${i.unit}/${i.product_unit}`).join(" · ") : "—"}</TD>
                  </TR>
                );
              })}
              {d.by_resource.length === 0 && <TR><TD colSpan={4} className="text-center text-slate-500">Aucune donnée</TD></TR>}
            </TBody>
          </Table>
        </Card>
        <Card>
          <CardHeader title="Consommation par machine" />
          <Table>
            <THead><tr><TH>Machine</TH><TH>Ressource</TH><TH className="text-right">Quantité</TH></tr></THead>
            <TBody>
              {d.by_machine.map((m) => <TR key={`${m.machine_id}-${m.resource_type}`}><TD>{m.name}</TD><TD>{label(m.resource_type)}</TD><TD className="text-right">{formatNumber(m.quantity)}</TD></TR>)}
              {d.by_machine.length === 0 && <TR><TD colSpan={3} className="text-center text-slate-500">Aucun sous-comptage par machine</TD></TR>}
            </TBody>
          </Table>
        </Card>
        <Card>
          <CardHeader title="Déchets par type" />
          <Table>
            <THead><tr><TH>Type</TH><TH className="text-right">Quantité</TH></tr></THead>
            <TBody>
              {d.waste.by_type.map((w) => <TR key={w.waste_type}><TD>{label(w.waste_type)}</TD><TD className="text-right">{formatQty(w.quantity_kg, "kg")}</TD></TR>)}
              {d.waste.by_type.length === 0 && <TR><TD colSpan={2} className="text-center text-slate-500">Aucun déchet déclaré</TD></TR>}
            </TBody>
          </Table>
        </Card>
      </div>
    </>
  );
}
