"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { itemOptions, namedOptions, useAction, useById, useCustomers, useItems } from "@/lib/hooks";
import type { ComplaintOut } from "@/lib/schemas";
import { formatDateTime } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

export default function ComplaintsPage() {
  const { can } = useAuth();
  const q = useQuery({ queryKey: ["quality", "complaints"], queryFn: () => api.get<ComplaintOut[]>("/quality/complaints") });
  const customersQ = useCustomers();
  const customers = useById(customersQ.data);
  const itemsQ = useItems();
  const items = useById(itemsQ.data);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<ComplaintOut | null>(null);
  const keys = [["quality", "complaints"]];
  const create = useAction((b: Record<string, unknown>) => api.post("/quality/complaints", b), { success: "Réclamation enregistrée", invalidate: keys });
  const update = useAction(({ id, b }: { id: string; b: Record<string, unknown> }) => api.patch(`/quality/complaints/${id}`, b), { success: "Réclamation mise à jour", invalidate: keys });
  const fields = useMemo<FieldDef[]>(
    () => [
      { name: "customer_id", label: "Client", type: "select", options: namedOptions(customersQ.data) },
      { name: "item_id", label: "Produit", type: "select", options: itemOptions(itemsQ.data) },
      { name: "severity", label: "Gravité", type: "select", required: true, options: enumOptions(ENUMS.severity) },
      { name: "received_at", label: "Reçue le", type: "datetime" },
      { name: "description", label: "Description", type: "textarea", required: true },
    ],
    [customersQ.data, itemsQ.data],
  );
  const btn = can("quality.write") ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" aria-hidden /> Nouvelle réclamation</Button> : null;
  return (
    <>
      <DataTable
        columns={[
          { key: "number", header: "N°", cell: (c) => <span className="font-medium">{c.number}</span>, csv: (c) => c.number },
          { key: "date", header: "Reçue le", cell: (c) => formatDateTime(c.received_at), csv: (c) => c.received_at },
          { key: "customer", header: "Client", cell: (c) => (c.customer_id ? (customers.get(c.customer_id)?.name ?? "—") : "—"), csv: (c) => (c.customer_id ? customers.get(c.customer_id)?.name : "") },
          { key: "item", header: "Produit", cell: (c) => (c.item_id ? (items.get(c.item_id)?.name ?? "—") : "—") },
          { key: "desc", header: "Description", cell: (c) => <span className="line-clamp-2 max-w-md">{c.description}</span>, csv: (c) => c.description },
          { key: "sev", header: "Gravité", cell: (c) => <StatusBadge status={c.severity} />, csv: (c) => label(c.severity) },
          { key: "status", header: "Statut", cell: (c) => <StatusBadge status={c.status} />, csv: (c) => label(c.status) },
          { key: "nc", header: "NC", cell: (c) => (c.non_conformity_id ? <a className="text-brand-green hover:underline" href={`/quality/nc/${c.non_conformity_id}`}>Voir</a> : "—") },
          { key: "a", header: "Actions", cell: (c) => can("quality.write") && c.status !== "closed" && <Button size="sm" variant="ghost" onClick={() => setEditing(c)}>Traiter</Button> },
        ]}
        rows={q.data}
        rowKey={(c) => c.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        exportName="reclamations"
        toolbar={btn}
        empty={{ title: "Aucune réclamation client", description: "Une réclamation majeure ou critique ouvre automatiquement une non-conformité.", action: btn }}
      />
      <FormDialog open={open} onOpenChange={setOpen} title="Nouvelle réclamation" fields={fields} initial={{ severity: "minor" }}
        onSubmit={async (v) => { const r = reader(v); await create.mutateAsync({ customer_id: r.opt("customer_id"), item_id: r.opt("item_id"), severity: r.str("severity"), received_at: r.dt("received_at"), description: r.str("description") }); }} />
      <FormDialog open={Boolean(editing)} onOpenChange={(o) => !o && setEditing(null)} title={`Traiter ${editing?.number ?? ""}`} initial={editing ?? undefined}
        fields={[{ name: "status", label: "Statut", type: "select", required: true, options: enumOptions(ENUMS.complaintStatus), wide: true }, { name: "response", label: "Réponse au client", type: "textarea" }]}
        onSubmit={async (v) => { if (editing) { const r = reader(v); await update.mutateAsync({ id: editing.id, b: { status: r.str("status"), response: r.opt("response") } }); } }} />
    </>
  );
}
