"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Select } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { MachineKpi } from "@/lib/types";
import { formatMoney, formatNumber, formatPct } from "@/lib/format";

export default function KpisPage() {
  const { currency } = useAuth();
  const [days, setDays] = useState("90");
  const q = useQuery({ queryKey: ["maintenance", "kpis", days], queryFn: () => api.get<MachineKpi[]>("/maintenance/kpis", { days }) });
  return (
    <DataTable
      columns={[
        { key: "machine", header: "Machine", cell: (k) => <span className="font-medium">{k.code} — {k.name}</span>, csv: (k) => `${k.code} ${k.name}` },
        { key: "f", header: "Pannes", cell: (k) => k.failures, align: "right", csv: (k) => k.failures },
        { key: "d", header: "Arrêt (min)", cell: (k) => formatNumber(k.downtime_minutes, 0), align: "right", csv: (k) => k.downtime_minutes },
        { key: "mtbf", header: "MTBF (h)", cell: (k) => formatNumber(k.mtbf_hours, 1), align: "right", csv: (k) => k.mtbf_hours },
        { key: "mttr", header: "MTTR (h)", cell: (k) => formatNumber(k.mttr_hours, 1), align: "right", csv: (k) => k.mttr_hours },
        { key: "av", header: "Disponibilité", cell: (k) => formatPct(k.availability_pct), align: "right", csv: (k) => k.availability_pct },
        { key: "cost", header: "Coût total", cell: (k) => formatMoney(k.total_cost, currency), align: "right", csv: (k) => k.total_cost },
      ]}
      rows={q.data}
      rowKey={(k) => k.machine_id}
      isLoading={q.isLoading}
      error={q.error}
      onRetry={() => q.refetch()}
      exportName="indicateurs-maintenance"
      toolbar={<div><label htmlFor="kpi-days" className="sr-only">Période</label><Select id="kpi-days" value={days} onChange={(e) => setDays(e.target.value)} options={[{ value: "30", label: "30 jours" }, { value: "90", label: "90 jours" }, { value: "365", label: "12 mois" }]} className="w-40" /></div>}
      empty={{ title: "Aucune machine", description: "Les indicateurs MTBF/MTTR apparaissent dès qu'une machine est enregistrée." }}
    />
  );
}
