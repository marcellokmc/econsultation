"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, ConfirmDialog, Select, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { itemOptions, namedOptions, toOptions, useAction, useById, useCompanyUsers, useItems, useMachines, usePaging, useWarehouses } from "@/lib/hooks";
import type { MaintenanceOrder, Page } from "@/lib/types";
import { formatDate, formatDateTime, formatMoney, toNumber } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

type Dialog = { kind: "complete" | "parts" | "cancel" | "start"; order: MaintenanceOrder } | null;

export default function MaintenanceOrdersPage() {
  const { can, currency } = useAuth();
  const writable = can("maintenance.write");
  const paging = usePaging(25);
  const [status, setStatus] = useState("");
  const [machineId, setMachineId] = useState("");
  const q = useQuery({
    queryKey: ["maintenance", "orders", paging.page, status, machineId],
    queryFn: () => api.get<Page<MaintenanceOrder>>("/maintenance/orders", { page: paging.page, page_size: paging.pageSize, status, machine_id: machineId }),
  });
  const machines = useMachines().data;
  const machineMap = useById(machines);
  const users = useCompanyUsers().data;
  const items = useItems({ kind: "spare_part" }).data;
  const allItems = useItems().data;
  const warehouses = useWarehouses().data;
  const [creating, setCreating] = useState(false);
  const [dialog, setDialog] = useState<Dialog>(null);
  const inv = { invalidate: [["maintenance"], ["stock"]] };
  const create = useAction((b: unknown) => api.post<MaintenanceOrder>("/maintenance/orders", b), { success: "Intervention créée", ...inv });
  const act = useAction(({ id, action, body }: { id: string; action: string; body?: unknown }) => api.post<MaintenanceOrder>(`/maintenance/orders/${id}/${action}`, body), { success: "Intervention mise à jour", ...inv });
  const close = () => setDialog(null);
  const userOptions = toOptions(users, (u) => u.user_id, (u) => u.full_name);
  const partItems = items && items.length > 0 ? items : allItems;

  const createFields: FieldDef[] = [
    { name: "machine_id", label: "Machine", type: "select", required: true, options: toOptions(machines, (m) => m.id, (m) => `${m.code} — ${m.name}`) },
    { name: "order_type", label: "Type", type: "select", required: true, options: enumOptions(ENUMS.maintenanceType) },
    { name: "priority", label: "Priorité", type: "select", required: true, options: enumOptions(ENUMS.maintenancePriority) },
    { name: "planned_for", label: "Prévue le", type: "date" },
    { name: "title", label: "Intitulé", required: true, wide: true },
    { name: "failure_mode", label: "Mode de défaillance" },
    ...(userOptions.length ? [{ name: "assigned_to", label: "Assignée à", type: "select" as const, options: userOptions }] : []),
    { name: "machine_down", label: "Machine à l'arrêt", type: "checkbox" },
    { name: "description", label: "Description", type: "textarea", wide: true },
  ];

  return (
    <>
      <DataTable
        columns={[
          { key: "n", header: "N°", cell: (o) => <span className="font-medium">{o.number}</span>, csv: (o) => o.number },
          { key: "m", header: "Machine", cell: (o) => machineMap.get(o.machine_id)?.name ?? "—", csv: (o) => machineMap.get(o.machine_id)?.name },
          { key: "t", header: "Intitulé", cell: (o) => <div><p>{o.title}</p><p className="text-xs text-slate-500">{label(o.order_type)}{o.failure_mode ? ` · ${o.failure_mode}` : ""}</p></div>, csv: (o) => o.title },
          { key: "p", header: "Priorité", cell: (o) => <StatusBadge status={o.priority} />, csv: (o) => label(o.priority) },
          { key: "d", header: "Demandée / prévue", cell: (o) => <div className="text-xs"><p>{formatDateTime(o.requested_at)}</p><p className="text-slate-500">{o.planned_for ? `Prévue ${formatDate(o.planned_for)}` : ""}</p></div>, csv: (o) => o.requested_at },
          { key: "dt", header: "Arrêt (min)", cell: (o) => o.downtime_minutes, align: "right", csv: (o) => o.downtime_minutes },
          { key: "c", header: "Coût", cell: (o) => formatMoney(toNumber(o.labor_cost) + toNumber(o.parts_cost) + toNumber(o.external_cost), currency), align: "right", csv: (o) => toNumber(o.labor_cost) + toNumber(o.parts_cost) + toNumber(o.external_cost) },
          { key: "s", header: "Statut", cell: (o) => <StatusBadge status={o.status} />, csv: (o) => label(o.status) },
          {
            key: "a",
            header: "Actions",
            cell: (o) =>
              writable && (
                <div className="flex flex-wrap gap-1">
                  {(o.status === "requested" || o.status === "planned") && <Button size="sm" variant="ghost" onClick={() => setDialog({ kind: "start", order: o })}>Démarrer</Button>}
                  {o.status === "in_progress" && <Button size="sm" variant="ghost" onClick={() => setDialog({ kind: "parts", order: o })}>Pièces</Button>}
                  {o.status === "in_progress" && <Button size="sm" variant="ghost" onClick={() => setDialog({ kind: "complete", order: o })}>Clôturer</Button>}
                  {o.status !== "completed" && o.status !== "cancelled" && <Button size="sm" variant="ghost" className="text-danger" onClick={() => setDialog({ kind: "cancel", order: o })}>Annuler</Button>}
                </div>
              ),
          },
        ]}
        rows={q.data?.items}
        rowKey={(o) => o.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        exportName="interventions"
        pagination={q.data ? { page: paging.page, pageSize: paging.pageSize, total: q.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={
          <>
            <div><label htmlFor="mo-st" className="sr-only">Statut</label><Select id="mo-st" options={enumOptions(ENUMS.maintenanceStatus)} placeholder="Tous les statuts" value={status} onChange={(e) => { setStatus(e.target.value); paging.reset(); }} className="w-48" /></div>
            <div><label htmlFor="mo-m" className="sr-only">Machine</label><Select id="mo-m" options={namedOptions(machines)} placeholder="Toutes les machines" value={machineId} onChange={(e) => { setMachineId(e.target.value); paging.reset(); }} className="w-52" /></div>
            {writable && <Button onClick={() => setCreating(true)} disabled={!machines?.length} title={machines?.length ? undefined : "Enregistrez d'abord une machine"}><Plus className="h-4 w-4" aria-hidden /> Nouvelle intervention</Button>}
          </>
        }
        empty={{ title: "Aucune intervention", description: "Déclarez une panne ou générez les interventions préventives depuis les plans." }}
      />
      <FormDialog open={creating} onOpenChange={setCreating} title="Nouvelle intervention" size="lg" fields={createFields} initial={{ order_type: "corrective", priority: "normal" }} submitLabel="Créer"
        onSubmit={async (v) => {
          const r = reader(v);
          await create.mutateAsync({ machine_id: r.str("machine_id"), order_type: r.str("order_type"), priority: r.str("priority"), title: r.str("title"), description: r.opt("description"), failure_mode: r.opt("failure_mode"), planned_for: r.opt("planned_for"), assigned_to: r.opt("assigned_to"), machine_down: r.bool("machine_down") });
        }} />
      <ConfirmDialog open={dialog?.kind === "start"} onOpenChange={(o) => !o && close()} title={`Démarrer ${dialog?.order.number ?? ""}`} description="L'intervention passe en cours ; la machine est marquée en maintenance." confirmLabel="Démarrer" loading={act.isPending}
        onConfirm={async () => { if (dialog) { await act.mutateAsync({ id: dialog.order.id, action: "start" }); close(); } }} />
      <ConfirmDialog open={dialog?.kind === "cancel"} onOpenChange={(o) => !o && close()} title={`Annuler ${dialog?.order.number ?? ""}`} description="Cette intervention sera annulée." confirmLabel="Annuler l'intervention" tone="danger" loading={act.isPending}
        onConfirm={async () => { if (dialog) { await act.mutateAsync({ id: dialog.order.id, action: "cancel" }); close(); } }} />
      <FormDialog open={dialog?.kind === "complete"} onOpenChange={(o) => !o && close()} title={`Clôturer ${dialog?.order.number ?? ""}`} submitLabel="Clôturer l'intervention"
        fields={[
          { name: "downtime_minutes", label: "Durée d'arrêt (min)", type: "integer", min: 0 },
          { name: "labor_hours", label: "Heures de main-d'œuvre", type: "number" },
          { name: "labor_cost", label: `Coût main-d'œuvre (${currency})`, type: "number" },
          { name: "external_cost", label: `Coût externe (${currency})`, type: "number" },
          { name: "resolution_notes", label: "Compte rendu", type: "textarea", wide: true },
        ]}
        onSubmit={async (v) => {
          if (!dialog) return;
          const r = reader(v);
          await act.mutateAsync({ id: dialog.order.id, action: "complete", body: { downtime_minutes: r.int("downtime_minutes") ?? 0, labor_hours: r.numOr("labor_hours", "0"), labor_cost: r.numOr("labor_cost", "0"), external_cost: r.numOr("external_cost", "0"), resolution_notes: r.opt("resolution_notes") } });
          close();
        }} />
      <FormDialog open={dialog?.kind === "parts"} onOpenChange={(o) => !o && close()} title={`Pièces consommées — ${dialog?.order.number ?? ""}`} description="La sortie de stock est enregistrée comme mouvement et valorisée sur l'intervention." submitLabel="Enregistrer la sortie"
        fields={[
          { name: "item_id", label: "Pièce / article", type: "select", required: true, options: itemOptions(partItems), wide: true },
          { name: "warehouse_id", label: "Magasin", type: "select", required: true, options: namedOptions(warehouses) },
          { name: "quantity", label: "Quantité (unité de stock)", type: "number", required: true, positive: true },
        ]}
        onSubmit={async (v) => {
          if (!dialog) return;
          const r = reader(v);
          await act.mutateAsync({ id: dialog.order.id, action: "parts", body: { item_id: r.str("item_id"), warehouse_id: r.str("warehouse_id"), quantity: r.num("quantity") } });
          close();
        }} />
    </>
  );
}
