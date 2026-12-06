"use client";

import { useState } from "react";
import { Plus } from "lucide-react";
import { Badge, Button, ConfirmDialog, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { PlanDialog } from "@/components/quality-plan-dialog";
import { usePlans } from "@/components/quality-hooks";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useById, useItems } from "@/lib/hooks";
import { useOnline } from "@/lib/offline/hooks";
import type { PlanOut } from "@/lib/schemas";
import { formatNumber } from "@/lib/format";
import { label } from "@/lib/i18n/fr";

export default function PlansPage() {
  const { can } = useAuth();
  const online = useOnline();
  const q = usePlans();
  const items = useById(useItems().data);
  const [editing, setEditing] = useState<PlanOut | null>(null);
  const [open, setOpen] = useState(false);
  const [validating, setValidating] = useState<PlanOut | null>(null);
  const validate = useAction((id: string) => api.post(`/quality/plans/${id}/validate`), { success: "Plan validé", invalidate: [["quality", "plans"]] });
  const manage = can("quality.manage");
  const btn = manage ? <Button onClick={() => { setEditing(null); setOpen(true); }}><Plus className="h-4 w-4" aria-hidden /> Nouveau plan</Button> : null;
  return (
    <>
      <DataTable
        columns={[
          { key: "code", header: "Code", cell: (p) => <span className="font-medium">{p.code}</span>, csv: (p) => p.code },
          { key: "name", header: "Plan", cell: (p) => p.name, csv: (p) => p.name },
          { key: "stage", header: "Étape", cell: (p) => label(p.stage), csv: (p) => label(p.stage) },
          { key: "item", header: "Article", cell: (p) => (p.item_id ? (items.get(p.item_id)?.name ?? "—") : "Tous"), csv: (p) => (p.item_id ? items.get(p.item_id)?.name : "Tous") },
          { key: "cps", header: "Points de contrôle", cell: (p) => <ul className="text-xs">{p.checkpoints.map((c) => <li key={c.id}>{c.name}{c.value_type === "numeric" && (c.min_value || c.max_value) ? ` (${formatNumber(c.min_value)}–${formatNumber(c.max_value)} ${c.unit ?? ""})` : ""} {c.is_critical && <Badge tone="red">critique</Badge>}</li>)}</ul> },
          { key: "active", header: "Actif", cell: (p) => (p.is_active ? "Oui" : "Non") },
          { key: "status", header: "Statut", cell: (p) => <StatusBadge status={p.status} />, csv: (p) => label(p.status) },
          { key: "actions", header: "Actions", cell: (p) => manage && <div className="flex gap-1"><Button size="sm" variant="ghost" onClick={() => { setEditing(p); setOpen(true); }}>Modifier</Button>{p.status !== "validated" && <Button size="sm" variant="ghost" disabled={!online} onClick={() => setValidating(p)}>Valider</Button>}</div> },
        ]}
        rows={q.data}
        rowKey={(p) => p.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        exportName="plans-controle"
        toolbar={btn}
        empty={{ title: "Aucun plan de contrôle", description: "Les plans définissent les contrôles à réaliser à réception, en cours de fabrication et sur produit fini.", action: btn }}
      />
      <PlanDialog open={open} onOpenChange={setOpen} plan={editing} />
      <ConfirmDialog open={Boolean(validating)} onOpenChange={(o) => !o && setValidating(null)} title={`Valider le plan ${validating?.code ?? ""}`} description="Seuls les plans validés sont utilisables pour les contrôles et la libération des lots." confirmLabel="Valider" loading={validate.isPending}
        onConfirm={async () => { if (validating) { await validate.mutateAsync(validating.id); setValidating(null); } }} />
    </>
  );
}
