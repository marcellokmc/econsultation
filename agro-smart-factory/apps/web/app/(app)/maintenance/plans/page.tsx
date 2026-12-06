"use client";

import { CalendarClock } from "lucide-react";
import { CrudSection } from "@/components/data/crud-section";
import { reader, type FieldDef } from "@/components/forms/form-dialog";
import { Button, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { toOptions, useAction, useById, useMachines } from "@/lib/hooks";
import type { MaintenanceOrder, MaintenancePlan } from "@/lib/types";
import { formatDate } from "@/lib/format";
import { todayIso } from "@/lib/utils";

export default function PlansPage() {
  const { can } = useAuth();
  const machines = useMachines().data;
  const machineMap = useById(machines);
  const generate = useAction(() => api.post<MaintenanceOrder[]>("/maintenance/plans/generate"), {
    success: (r) => (r.length ? `${r.length} intervention(s) préventive(s) créée(s)` : "Aucun plan arrivé à échéance"),
    invalidate: [["maintenance"]],
  });
  const today = todayIso();
  const fields: FieldDef[] = [
    { name: "machine_id", label: "Machine", type: "select", required: true, options: toOptions(machines, (m) => m.id, (m) => `${m.code} — ${m.name}`) },
    { name: "title", label: "Intitulé", required: true },
    { name: "frequency_days", label: "Fréquence (jours)", type: "integer", required: true, min: 1 },
    { name: "next_due_at", label: "Prochaine échéance", type: "date", required: true },
    { name: "is_active", label: "Actif", type: "checkbox" },
    { name: "instructions", label: "Instructions", type: "textarea", wide: true },
  ];
  return (
    <CrudSection<MaintenancePlan>
      queryKey={["maintenance", "plans"]}
      fetch={() => api.get<MaintenancePlan[]>("/maintenance/plans")}
      columns={[
        { key: "machine", header: "Machine", cell: (p) => machineMap.get(p.machine_id)?.name ?? "—", csv: (p) => machineMap.get(p.machine_id)?.name },
        { key: "title", header: "Intitulé", cell: (p) => <span className="font-medium">{p.title}</span>, csv: (p) => p.title },
        { key: "freq", header: "Fréquence", cell: (p) => `${p.frequency_days} j`, csv: (p) => p.frequency_days },
        { key: "last", header: "Dernière réalisation", cell: (p) => formatDate(p.last_done_at), csv: (p) => p.last_done_at },
        { key: "next", header: "Prochaine échéance", cell: (p) => <span className={p.is_active && p.next_due_at <= today ? "font-medium text-danger" : ""}>{formatDate(p.next_due_at)}</span>, csv: (p) => p.next_due_at },
        { key: "active", header: "Statut", cell: (p) => <StatusBadge status={p.is_active ? "active" : "inactive"} /> },
      ]}
      fields={fields}
      initial={{ is_active: true, next_due_at: today, frequency_days: "30" }}
      toBody={(v) => {
        const r = reader(v);
        return { machine_id: r.str("machine_id"), title: r.str("title"), frequency_days: r.int("frequency_days"), next_due_at: r.str("next_due_at"), is_active: r.bool("is_active"), instructions: r.opt("instructions") };
      }}
      create={(b) => api.post("/maintenance/plans", b)}
      update={(id, b) => api.put(`/maintenance/plans/${id}`, b)}
      writePermission="maintenance.write"
      noun="Plan"
      createLabel="Nouveau plan"
      emptyDescription="Définissez les opérations préventives récurrentes de vos machines."
      exportName="plans-maintenance"
      toolbar={can("maintenance.write") ? <Button variant="outline" onClick={() => generate.mutate(undefined)} loading={generate.isPending}><CalendarClock className="h-4 w-4" aria-hidden /> Générer les interventions échues</Button> : undefined}
    />
  );
}
