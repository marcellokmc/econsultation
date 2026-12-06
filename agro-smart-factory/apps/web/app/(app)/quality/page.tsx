"use client";

import { useMemo, useState } from "react";
import { Plus } from "lucide-react";
import { Badge, Button, ConfirmDialog, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { PageHeader } from "@/components/layout/page-header";
import { limitsText, useHaccpPoints } from "@/components/quality-hooks";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { itemOptions, namedOptions, useAction, useItems, useLines } from "@/lib/hooks";
import { useOnline } from "@/lib/offline/hooks";
import type { HACCPPointOut } from "@/lib/schemas";
import { ENUMS, enumOptions, label, t } from "@/lib/i18n/fr";

export default function HaccpPage() {
  const { can } = useAuth();
  const online = useOnline();
  const q = useHaccpPoints();
  const items = useItems();
  const lines = useLines();
  const [editing, setEditing] = useState<HACCPPointOut | null>(null);
  const [open, setOpen] = useState(false);
  const [validating, setValidating] = useState<HACCPPointOut | null>(null);
  const save = useAction(({ id, body }: { id?: string; body: unknown }) => (id ? api.put(`/quality/haccp-points/${id}`, body) : api.post("/quality/haccp-points", body)), { success: "Point HACCP enregistré", invalidate: [["quality", "haccp"]] });
  const validate = useAction((id: string) => api.post(`/quality/haccp-points/${id}/validate`), { success: "Point HACCP validé", invalidate: [["quality", "haccp"]] });
  const manage = can("quality.manage");
  const fields = useMemo<FieldDef[]>(
    () => [
      { name: "code", label: "Code", required: true },
      { name: "name", label: "Nom", required: true },
      { name: "point_type", label: "Type", type: "select", required: true, options: enumOptions(ENUMS.haccpType) },
      { name: "process_step", label: "Étape du procédé", required: true },
      { name: "hazard_type", label: "Type de danger", type: "select", required: true, options: enumOptions(ENUMS.hazardType) },
      { name: "parameter", label: "Paramètre surveillé", required: true, placeholder: "Température, humidité…" },
      { name: "unit", label: "Unité", placeholder: "°C, %, min…" },
      { name: "target_value", label: "Valeur cible", type: "number" },
      { name: "critical_min", label: "Limite critique min.", type: "number" },
      { name: "critical_max", label: "Limite critique max.", type: "number" },
      { name: "monitoring_frequency", label: "Fréquence de surveillance" },
      { name: "monitoring_method", label: "Méthode de surveillance" },
      { name: "item_id", label: "Article concerné", type: "select", options: itemOptions(items.data) },
      { name: "line_id", label: "Ligne", type: "select", options: namedOptions(lines.data) },
      { name: "hazard_description", label: "Description du danger", type: "textarea" },
      { name: "corrective_action", label: "Action corrective", type: "textarea" },
      { name: "verification_method", label: "Méthode de vérification", type: "textarea" },
    ],
    [items.data, lines.data],
  );
  const btn = manage ? <Button onClick={() => { setEditing(null); setOpen(true); }}><Plus className="h-4 w-4" aria-hidden /> Nouveau point</Button> : null;
  return (
    <>
      <PageHeader title={t.nav.quality} description="Points critiques (CCP) et programmes prérequis opérationnels (PRPo), limites critiques et validation." actions={btn} />
      <DataTable
        columns={[
          { key: "code", header: "Code", cell: (p) => <span className="font-medium">{p.code}</span>, csv: (p) => p.code },
          { key: "name", header: "Point", cell: (p) => <div><p>{p.name}</p><p className="text-xs text-slate-500">{p.process_step}</p></div>, csv: (p) => p.name },
          { key: "type", header: "Type", cell: (p) => <Badge tone={p.point_type === "CCP" ? "red" : "blue"}>{p.point_type}</Badge>, csv: (p) => p.point_type },
          { key: "hazard", header: "Danger", cell: (p) => label(p.hazard_type), csv: (p) => label(p.hazard_type) },
          { key: "param", header: "Paramètre", cell: (p) => p.parameter, csv: (p) => p.parameter },
          { key: "limits", header: "Limites critiques", cell: (p) => <span className="font-medium">{limitsText(p.critical_min, p.critical_max, p.unit)}</span>, csv: (p) => limitsText(p.critical_min, p.critical_max, p.unit) },
          { key: "freq", header: "Fréquence", cell: (p) => p.monitoring_frequency ?? "—", csv: (p) => p.monitoring_frequency },
          { key: "status", header: "Statut", cell: (p) => <StatusBadge status={p.status} />, csv: (p) => label(p.status) },
          {
            key: "actions",
            header: "Actions",
            cell: (p) =>
              manage && (
                <div className="flex gap-1">
                  <Button size="sm" variant="ghost" onClick={() => { setEditing(p); setOpen(true); }}>Modifier</Button>
                  {p.status !== "validated" && <Button size="sm" variant="ghost" onClick={() => setValidating(p)} disabled={!online}>Valider</Button>}
                </div>
              ),
          },
        ]}
        rows={q.data}
        rowKey={(p) => p.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        exportName="points-haccp"
        empty={{ title: "Aucun point HACCP", description: "Définissez vos CCP et PRPo avec leurs limites critiques.", action: btn }}
      />
      <FormDialog open={open} onOpenChange={setOpen} title={editing ? `Modifier ${editing.code}` : "Nouveau point HACCP"} description={editing?.status === "validated" ? "Toute modification repasse le point en brouillon jusqu'à nouvelle validation." : undefined} fields={fields} size="lg" initial={editing ?? { point_type: "CCP", hazard_type: "biological" }}
        onSubmit={async (v) => {
          const r = reader(v);
          await save.mutateAsync({ id: editing?.id, body: { code: r.str("code"), name: r.str("name"), point_type: r.str("point_type"), process_step: r.str("process_step"), hazard_type: r.str("hazard_type"), hazard_description: r.opt("hazard_description"), parameter: r.str("parameter"), unit: r.opt("unit"), critical_min: r.num("critical_min"), critical_max: r.num("critical_max"), target_value: r.num("target_value"), monitoring_frequency: r.opt("monitoring_frequency"), monitoring_method: r.opt("monitoring_method"), corrective_action: r.opt("corrective_action"), verification_method: r.opt("verification_method"), item_id: r.opt("item_id"), line_id: r.opt("line_id") } });
        }} />
      <ConfirmDialog open={Boolean(validating)} onOpenChange={(o) => !o && setValidating(null)} title={`Valider le point ${validating?.code ?? ""}`} description={`Limites critiques : ${validating ? limitsText(validating.critical_min, validating.critical_max, validating.unit) : ""}. La validation engage le responsable qualité.`} confirmLabel="Valider" loading={validate.isPending}
        onConfirm={async () => { if (validating) { await validate.mutateAsync(validating.id); setValidating(null); } }} />
    </>
  );
}
