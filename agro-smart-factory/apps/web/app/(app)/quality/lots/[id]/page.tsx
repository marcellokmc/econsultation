"use client";

import Link from "next/link";
import { use, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, XCircle } from "lucide-react";
import { Button, Card, CardContent, CardHeader, ConfirmDialog, ErrorState, InlineAlert, PageSkeleton, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { PageHeader } from "@/components/layout/page-header";
import { CheckDialog } from "@/components/quality-check-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useById, useItems, useSuppliers } from "@/lib/hooks";
import { useOnline } from "@/lib/offline/hooks";
import type { LotDecisionOut, LotOut } from "@/lib/schemas";
import type { ReleaseReadiness } from "@/lib/types";
import { formatDate, formatDateTime } from "@/lib/format";
import { label, t } from "@/lib/i18n/fr";

type Decision = "released" | "rejected" | "blocked" | "quarantine";

const DECISION_TEXT: Record<Decision, { title: string; desc: string; tone: "primary" | "danger" | "warning"; button: string }> = {
  released: { title: "Libérer le lot", desc: "Le lot devient disponible pour la production et la vente. Décision humaine engageant votre responsabilité.", tone: "primary", button: "Libérer" },
  rejected: { title: "Rejeter le lot", desc: "Décision définitive : le lot ne pourra plus changer de statut.", tone: "danger", button: "Rejeter" },
  blocked: { title: "Bloquer le lot", desc: "Le lot est immobilisé dans l'attente d'une investigation.", tone: "warning", button: "Bloquer" },
  quarantine: { title: "Remettre en quarantaine", desc: "Le lot n'est plus disponible jusqu'à nouvelle décision.", tone: "warning", button: "Mettre en quarantaine" },
};

export default function LotDecisionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useAuth();
  const online = useOnline();
  const lot = useQuery({ queryKey: ["stock", "lots", id], queryFn: () => api.get<LotOut>(`/stock/lots/${id}`) });
  const readiness = useQuery({ queryKey: ["quality", "readiness", id], queryFn: () => api.get<ReleaseReadiness>(`/quality/lots/${id}/release-readiness`) });
  const decisions = useQuery({ queryKey: ["quality", "decisions", id], queryFn: () => api.get<LotDecisionOut[]>(`/quality/lots/${id}/decisions`) });
  const items = useById(useItems().data);
  const suppliers = useById(useSuppliers().data);
  const [decision, setDecision] = useState<Decision | null>(null);
  const [check, setCheck] = useState(false);
  const decide = useAction(({ d, reason }: { d: Decision; reason: string }) => api.post<LotDecisionOut>(`/quality/lots/${id}/decision`, { decision: d, reason: reason || null }), { success: (r) => `Lot : ${label(r.decision)}`, invalidate: [["stock"], ["quality"]] });
  if (lot.isLoading) return <PageSkeleton />;
  if (lot.error || !lot.data) return <ErrorState error={lot.error} onRetry={() => lot.refetch()} />;
  const l = lot.data;
  const rd = readiness.data;
  const canRelease = can("quality.release");
  const final = l.quality_status === "rejected";
  const disabledReason = !online ? t.common.offlineDisabled : undefined;
  return (
    <>
      <PageHeader title={`Lot ${l.lot_number}`} description={`${items.get(l.item_id)?.name ?? "—"} · ${label(l.origin)}`} back={{ href: "/quality/lots", label: "Décision lots" }}
        actions={<><StatusBadge status={l.quality_status} />{can("quality.write") && <Button variant="outline" onClick={() => setCheck(true)}>Saisir un contrôle</Button>}{can("traceability.read") && <Link href={`/traceability?lot=${l.id}`}><Button variant="ghost">Traçabilité</Button></Link>}</>} />
      {!online && <div className="mb-3"><InlineAlert tone="warning">{t.common.offlineDisabled}</InlineAlert></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Conditions de libération" description="Vérifiées par le serveur avant toute libération." />
          <CardContent>
            {readiness.isLoading && <p className="text-sm text-slate-500">Vérification…</p>}
            {readiness.error && <ErrorState error={readiness.error} onRetry={() => readiness.refetch()} />}
            {rd && (rd.can_release ? (
              <div className="flex items-center gap-2 text-brand-green"><CheckCircle2 className="h-5 w-5" aria-hidden /><span className="font-medium">Aucun blocage : le lot peut être libéré.</span></div>
            ) : (
              <div role="alert">
                <p className="mb-2 flex items-center gap-2 font-medium text-danger"><XCircle className="h-5 w-5" aria-hidden /> Libération impossible :</p>
                <ul className="list-disc space-y-1 pl-6 text-sm">{rd.blockers.map((b) => <li key={b}>{b}</li>)}</ul>
              </div>
            ))}
            {rd?.last_check && <p className="mt-3 text-sm text-slate-600">Dernier contrôle : <StatusBadge status={rd.last_check.result} /> le {formatDateTime(rd.last_check.performed_at)}</p>}
            {canRelease && !final && (
              <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
                {l.quality_status !== "released" && <Button onClick={() => setDecision("released")} disabled={!online || !rd?.can_release} title={disabledReason ?? (!rd?.can_release ? "Levez d'abord les blocages" : undefined)}>Libérer</Button>}
                <Button variant="danger" onClick={() => setDecision("rejected")} disabled={!online} title={disabledReason}>Rejeter</Button>
                {l.quality_status !== "blocked" && <Button variant="warning" onClick={() => setDecision("blocked")} disabled={!online} title={disabledReason}>Bloquer</Button>}
                {l.quality_status !== "quarantine" && <Button variant="outline" onClick={() => setDecision("quarantine")} disabled={!online} title={disabledReason}>Remettre en quarantaine</Button>}
              </div>
            )}
            {!canRelease && <p className="mt-4 text-sm text-slate-500">La décision sur le lot est réservée aux personnes habilitées (libération qualité).</p>}
            {final && <p className="mt-4 text-sm text-slate-500">Lot rejeté : décision définitive.</p>}
          </CardContent>
        </Card>
        <Card>
          <CardHeader title="Lot" />
          <CardContent>
            <dl className="space-y-1 text-sm">
              <div className="flex justify-between"><dt className="text-slate-500">Entrée</dt><dd>{formatDateTime(l.received_at)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Fabrication</dt><dd>{formatDate(l.manufactured_at)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Péremption</dt><dd>{formatDate(l.expiry_date)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Fournisseur</dt><dd>{l.supplier_id ? (suppliers.get(l.supplier_id)?.name ?? "—") : "—"}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Lot fournisseur</dt><dd>{l.supplier_lot_number ?? "—"}</dd></div>
            </dl>
          </CardContent>
        </Card>
      </div>
      <Card className="mt-4">
        <CardHeader title="Historique des décisions" />
        <Table>
          <THead><tr><TH>Date</TH><TH>Statut précédent</TH><TH>Décision</TH><TH>Motif</TH></tr></THead>
          <TBody>{(decisions.data ?? []).map((d) => <TR key={d.id}><TD>{formatDateTime(d.decided_at)}</TD><TD><StatusBadge status={d.previous_status} /></TD><TD><StatusBadge status={d.decision} /></TD><TD>{d.reason ?? "—"}</TD></TR>)}</TBody>
        </Table>
        {decisions.data?.length === 0 && <p className="p-4 text-sm text-slate-500">Aucune décision enregistrée.</p>}
      </Card>
      {decision && (
        <ConfirmDialog open onOpenChange={(o) => !o && setDecision(null)} title={`${DECISION_TEXT[decision].title} ${l.lot_number}`} description={DECISION_TEXT[decision].desc} tone={DECISION_TEXT[decision].tone} confirmLabel={DECISION_TEXT[decision].button} reason={decision === "released" ? "optional" : "required"} loading={decide.isPending}
          onConfirm={async (reason) => { await decide.mutateAsync({ d: decision, reason }); setDecision(null); }} />
      )}
      <CheckDialog open={check} onOpenChange={setCheck} presetLotId={l.id} />
    </>
  );
}
