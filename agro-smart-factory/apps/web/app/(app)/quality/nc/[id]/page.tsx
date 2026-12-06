"use client";

import Link from "next/link";
import { use, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, Card, CardContent, CardHeader, ConfirmDialog, ErrorState, PageSkeleton, Select, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { PageHeader } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { activeUserOptions, useAction, useById, useCompanyUsers, useItems } from "@/lib/hooks";
import type { ActionOut, NCOut } from "@/lib/schemas";
import { formatDate, formatDateTime } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

export default function NcDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useAuth();
  const q = useQuery({ queryKey: ["quality", "nc", id], queryFn: () => api.get<NCOut>(`/quality/non-conformities/${id}`) });
  const items = useById(useItems().data);
  const users = useCompanyUsers();
  const userById = useMemo(() => new Map((users.data ?? []).map((u) => [u.user_id, u.full_name])), [users.data]);
  const [dialog, setDialog] = useState<null | "edit" | "action" | "close">(null);
  const keys = [["quality", "nc"]];
  const update = useAction((b: Record<string, unknown>) => api.patch(`/quality/non-conformities/${id}`, b), { success: "Non-conformité mise à jour", invalidate: keys });
  const addAction = useAction((b: Record<string, unknown>) => api.post(`/quality/non-conformities/${id}/actions`, b), { success: "Action ajoutée", invalidate: keys });
  const setAction = useAction(({ a, status }: { a: ActionOut; status: string }) => api.patch(`/quality/actions/${a.id}`, { status }), { success: "Action mise à jour", invalidate: keys });
  const close = useAction((notes: string) => api.post(`/quality/non-conformities/${id}/close`, { verification_notes: notes }), { success: "Non-conformité clôturée", invalidate: keys });
  if (q.isLoading) return <PageSkeleton />;
  if (q.error || !q.data) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const n = q.data;
  const writable = can("quality.write") && n.status !== "closed";
  const canGrade = can("quality.manage");
  const editFields: FieldDef[] = [
    { name: "status", label: "Statut", type: "select", required: true, options: enumOptions(["open", "investigating", "action_pending"]) },
    // Re-grading severity is reserved to quality managers (API returns 403 otherwise).
    ...(canGrade ? [{ name: "severity", label: "Gravité", type: "select" as const, required: true, options: enumOptions(ENUMS.severity) }] : []),
    { name: "root_cause", label: "Cause racine (5M, 5 pourquoi…)", type: "textarea" },
    { name: "description", label: "Description", type: "textarea" },
  ];
  const actionFields: FieldDef[] = [
    { name: "action_type", label: "Type", type: "select", required: true, options: enumOptions(ENUMS.actionType) },
    { name: "due_date", label: "Échéance", type: "date" },
    { name: "responsible_user_id", label: "Responsable", type: "select", options: activeUserOptions(users.data), wide: true },
    { name: "description", label: "Description", type: "textarea", required: true },
  ];
  return (
    <>
      <PageHeader title={`${n.number} — ${n.title}`} back={{ href: "/quality/nc", label: "Non-conformités" }}
        actions={<><StatusBadge status={n.severity} /><StatusBadge status={n.status} />{writable && <Button variant="outline" onClick={() => setDialog("edit")}>Analyser / modifier</Button>}{can("quality.manage") && n.status !== "closed" && <Button onClick={() => setDialog("close")}>Clôturer</Button>}</>} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Description et analyse" />
          <CardContent className="space-y-3 text-sm">
            <p className="whitespace-pre-wrap">{n.description || "Aucune description."}</p>
            <div><p className="font-medium">Cause racine</p><p className="whitespace-pre-wrap text-slate-700">{n.root_cause || "À déterminer."}</p></div>
            {n.verification_notes && <div><p className="font-medium">Vérification de clôture</p><p className="text-slate-700">{n.verification_notes}</p></div>}
          </CardContent>
        </Card>
        <Card>
          <CardHeader title="Informations" />
          <CardContent>
            <dl className="space-y-1 text-sm">
              <div className="flex justify-between"><dt className="text-slate-500">Origine</dt><dd>{label(n.source)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Détectée le</dt><dd>{formatDateTime(n.detected_at)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Article</dt><dd>{n.item_id ? (items.get(n.item_id)?.name ?? "—") : "—"}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Lot</dt><dd>{n.lot_id ? <Link className="text-brand-green hover:underline" href={`/quality/lots/${n.lot_id}`}>Voir le lot</Link> : "—"}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">OF</dt><dd>{n.production_order_id ? <Link className="text-brand-green hover:underline" href={`/production/${n.production_order_id}`}>Voir l&apos;OF</Link> : "—"}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Clôturée le</dt><dd>{formatDateTime(n.closed_at)}</dd></div>
            </dl>
          </CardContent>
        </Card>
      </div>
      <Card className="mt-4">
        <CardHeader title="Actions correctives et préventives (CAPA)" actions={writable && <Button size="sm" onClick={() => setDialog("action")}>Ajouter une action</Button>} />
        <Table>
          <THead><tr><TH>Type</TH><TH>Description</TH><TH>Responsable</TH><TH>Échéance</TH><TH>Statut</TH><TH>Suivi</TH></tr></THead>
          <TBody>
            {n.actions.map((a) => (
              <TR key={a.id}>
                <TD>{label(a.action_type)}</TD>
                <TD className="max-w-md">{a.description}</TD>
                <TD>{a.responsible_user_id ? (userById.get(a.responsible_user_id) ?? "—") : "—"}</TD>
                <TD>{formatDate(a.due_date)}</TD>
                <TD><StatusBadge status={a.status} /></TD>
                <TD>
                  {can("quality.write") && a.status !== "verified" ? (
                    <><label htmlFor={`act-${a.id}`} className="sr-only">Changer le statut</label>
                    <Select id={`act-${a.id}`} value={a.status} onChange={(e) => setAction.mutate({ a, status: e.target.value })} options={enumOptions(ENUMS.actionStatus)} className="h-8 w-36" /></>
                  ) : (
                    formatDateTime(a.verified_at ?? a.completed_at)
                  )}
                </TD>
              </TR>
            ))}
          </TBody>
        </Table>
        {n.actions.length === 0 && <p className="p-4 text-sm text-slate-500">Aucune action définie.</p>}
      </Card>
      <FormDialog open={dialog === "edit"} onOpenChange={(o) => setDialog(o ? "edit" : null)} title="Analyse de la non-conformité" description={canGrade ? undefined : `Gravité : ${label(n.severity)} — seule la direction qualité (quality.manage) peut la modifier.`} fields={editFields} initial={n}
        onSubmit={async (v) => { const r = reader(v); await update.mutateAsync({ status: r.str("status"), ...(canGrade && r.str("severity") !== n.severity ? { severity: r.str("severity") } : {}), root_cause: r.opt("root_cause"), description: r.opt("description") }); }} />
      <FormDialog open={dialog === "action"} onOpenChange={(o) => setDialog(o ? "action" : null)} title="Nouvelle action" fields={actionFields} initial={{ action_type: "corrective" }}
        onSubmit={async (v) => { const r = reader(v); await addAction.mutateAsync({ action_type: r.str("action_type"), description: r.str("description"), due_date: r.opt("due_date"), responsible_user_id: r.opt("responsible_user_id") }); }} />
      <ConfirmDialog open={dialog === "close"} onOpenChange={(o) => setDialog(o ? "close" : null)} title={`Clôturer ${n.number}`} description="Vérifiez l'efficacité des actions avant clôture. Les actions doivent être réalisées." reason="required" reasonLabel="Notes de vérification" confirmLabel="Clôturer" loading={close.isPending}
        onConfirm={async (notes) => { await close.mutateAsync(notes); setDialog(null); }} />
    </>
  );
}
