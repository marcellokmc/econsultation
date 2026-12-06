"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, Select, useToast } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { toOptions, useById, useMachines, usePaging } from "@/lib/hooks";
import { useOfflineSubmit } from "@/lib/offline/hooks";
import type { EnergyReading, Page } from "@/lib/types";
import { formatDate, formatMoney, formatQty } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";
import { todayIso } from "@/lib/utils";

const DEFAULT_UNIT: Record<string, string> = { electricity: "kWh", water: "m3", diesel: "L", gas: "kg", firewood: "kg", other_fuel: "L" };

export default function EnergyReadingsPage() {
  const { can, currency } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const submit = useOfflineSubmit();
  const paging = usePaging(25);
  const [resource, setResource] = useState("");
  const q = useQuery({ queryKey: ["energy", "readings", paging.page, resource], queryFn: () => api.get<Page<EnergyReading>>("/energy/readings", { page: paging.page, page_size: paging.pageSize, resource_type: resource }) });
  const machines = useMachines().data;
  const machineMap = useById(machines);
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState("electricity");
  return (
    <>
      <DataTable
        columns={[
          { key: "p", header: "Période", cell: (r) => `${formatDate(r.period_start)} → ${formatDate(r.period_end)}`, csv: (r) => `${r.period_start} ${r.period_end}` },
          { key: "r", header: "Ressource", cell: (r) => <span className="font-medium">{label(r.resource_type)}</span>, csv: (r) => label(r.resource_type) },
          { key: "q", header: "Quantité", cell: (r) => formatQty(r.quantity, r.unit), align: "right", csv: (r) => r.quantity },
          { key: "c", header: "Coût", cell: (r) => formatMoney(r.cost, currency), align: "right", csv: (r) => r.cost },
          { key: "s", header: "Source", cell: (r) => (r.source ? label(r.source) : "—"), csv: (r) => (r.source ? label(r.source) : "") },
          { key: "m", header: "Machine", cell: (r) => (r.machine_id ? machineMap.get(r.machine_id)?.name ?? "—" : "—"), csv: (r) => (r.machine_id ? machineMap.get(r.machine_id)?.name : "") },
          { key: "n", header: "Notes", cell: (r) => r.notes ?? "", csv: (r) => r.notes },
        ]}
        rows={q.data?.items}
        rowKey={(r) => r.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        exportName="releves-energie"
        pagination={q.data ? { page: paging.page, pageSize: paging.pageSize, total: q.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={
          <>
            <div><label htmlFor="en-r" className="sr-only">Ressource</label><Select id="en-r" value={resource} onChange={(e) => { setResource(e.target.value); paging.reset(); }} options={enumOptions(ENUMS.resourceType)} placeholder="Toutes les ressources" className="w-52" /></div>
            {can("energy.write") && <Button onClick={() => { setKind("electricity"); setOpen(true); }}><Plus className="h-4 w-4" aria-hidden /> Nouveau relevé</Button>}
          </>
        }
        empty={{ title: "Aucun relevé", description: "Saisissez vos factures ou compteurs d'électricité, d'eau et de combustibles." }}
      />
      <FormDialog
        open={open}
        onOpenChange={setOpen}
        title="Nouveau relevé"
        description="Fonctionne hors ligne : le relevé est mis en file et synchronisé au retour du réseau."
        initial={{ resource_type: kind, unit: DEFAULT_UNIT[kind], period_start: todayIso(), period_end: todayIso() }}
        fields={[
          { name: "resource_type", label: "Ressource", type: "select", required: true, options: enumOptions(ENUMS.resourceType) },
          { name: "unit", label: "Unité", type: "select", required: true, options: ENUMS.energyUnit.map((u) => ({ value: u, label: u === "m3" ? "m³" : u })) },
          { name: "quantity", label: "Quantité", type: "number", required: true, positive: true },
          { name: "cost", label: `Coût (${currency})`, type: "number" },
          { name: "period_start", label: "Début de période", type: "date", required: true },
          { name: "period_end", label: "Fin de période", type: "date", required: true },
          { name: "source", label: "Source", type: "select", options: enumOptions(ENUMS.energySource) },
          { name: "machine_id", label: "Machine (sous-compteur)", type: "select", options: toOptions(machines, (m) => m.id, (m) => `${m.code} — ${m.name}`) },
          { name: "notes", label: "Notes", type: "textarea", wide: true },
        ]}
        onSubmit={async (v) => {
          const r = reader(v);
          if (r.str("period_end") < r.str("period_start")) throw new Error("La fin de période doit être postérieure au début.");
          const body = { resource_type: r.str("resource_type"), unit: r.str("unit"), quantity: r.num("quantity"), cost: r.numOr("cost", "0"), period_start: r.str("period_start"), period_end: r.str("period_end"), source: r.opt("source"), machine_id: r.opt("machine_id"), notes: r.opt("notes") };
          const res = await submit("energy.reading", body, () => api.post<EnergyReading>("/energy/readings", body), `Relevé ${label(body.resource_type)} ${body.period_start}`);
          if (!res.queued) {
            toast.success("Relevé enregistré");
            qc.invalidateQueries({ queryKey: ["energy"] });
          }
        }}
      />
    </>
  );
}
