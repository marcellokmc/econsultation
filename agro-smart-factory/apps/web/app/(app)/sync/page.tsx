"use client";

import { useCallback, useEffect, useState } from "react";
import { CloudDownload, RefreshCw, RotateCcw, Trash2, Wifi, WifiOff } from "lucide-react";
import { Button, Card, CardContent, CardHeader, ConfirmDialog, StatCard, StatusBadge, useToast } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { PageHeader } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { readSnapshot, saveSnapshot, type OutboxOp } from "@/lib/offline/db";
import { clearDone, flush, listOps, removeOp, retryOp, subscribeOutbox } from "@/lib/offline/outbox";
import { useOnline } from "@/lib/offline/hooks";
import { formatDateTime } from "@/lib/format";
import { label, t } from "@/lib/i18n/fr";

interface SnapshotInfo {
  generated_at: string;
  allowed_op_types: string[];
  forbidden_offline: string[];
  counts: Record<string, number>;
}

const COUNT_LABELS: Record<string, string> = { units: "Unités", items: "Articles", warehouses: "Magasins", lots: "Lots en stock", open_orders: "OF ouverts", quality_plans: "Plans de contrôle", haccp_points: "Points HACCP", employees: "Employés", machines: "Machines" };

function summarize(raw: Record<string, unknown>): SnapshotInfo {
  const counts: Record<string, number> = {};
  for (const [k, v] of Object.entries(raw)) if (Array.isArray(v) && k in COUNT_LABELS) counts[k] = v.length;
  const strings = (v: unknown) => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);
  return { generated_at: String(raw.generated_at ?? ""), allowed_op_types: strings(raw.allowed_op_types), forbidden_offline: strings(raw.forbidden_offline), counts };
}

export default function SyncPage() {
  const online = useOnline();
  const toast = useToast();
  const { me } = useAuth();
  const tenant = me?.active_company_id ?? "none";
  const [ops, setOps] = useState<OutboxOp[] | undefined>(undefined);
  const [busy, setBusy] = useState<string | null>(null);
  const [snapshot, setSnapshot] = useState<SnapshotInfo | null>(null);
  const [confirmRemove, setConfirmRemove] = useState<OutboxOp | null>(null);
  const reload = useCallback(() => {
    listOps().then(setOps).catch(() => setOps([]));
  }, []);
  useEffect(() => {
    reload();
    return subscribeOutbox(reload);
  }, [reload]);
  useEffect(() => {
    readSnapshot<SnapshotInfo>(`server-snapshot:${tenant}`).then((r) => setSnapshot(r?.data ?? null)).catch(() => undefined);
  }, [tenant]);

  const run = async (key: string, fn: () => Promise<void>) => {
    setBusy(key);
    try {
      await fn();
    } catch (e) {
      toast.error(e);
    } finally {
      setBusy(null);
      reload();
    }
  };
  const syncNow = () =>
    run("flush", async () => {
      const r = await flush({ force: true });
      if (r.failed) toast.error(r.error ?? "Synchronisation impossible : réseau indisponible.");
      else if (r.sent === 0) toast.success("Rien à synchroniser.");
      else toast.success(`${r.applied} appliquée(s), ${r.duplicate} doublon(s) ignoré(s), ${r.rejected} rejetée(s)`);
    });
  const prepare = () =>
    run("snapshot", async () => {
      const raw = await api.get<Record<string, unknown>>("/sync/snapshot");
      const info = summarize(raw);
      await saveSnapshot(`server-snapshot:${tenant}`, info);
      setSnapshot(info);
      toast.success("Données de référence téléchargées pour le mode hors ligne.");
    });

  const pending = ops?.filter((o) => o.status === "pending") ?? [];
  const rejected = ops?.filter((o) => o.status === "rejected") ?? [];
  const done = ops?.filter((o) => o.status === "done") ?? [];

  return (
    <>
      <PageHeader
        title={t.nav.sync}
        description="Saisies effectuées hors ligne et état de leur synchronisation avec le serveur."
        actions={
          <>
            <Button variant="outline" onClick={prepare} loading={busy === "snapshot"} disabled={!online}><CloudDownload className="h-4 w-4" aria-hidden /> Préparer le mode hors ligne</Button>
            <Button onClick={syncNow} loading={busy === "flush"} disabled={!online || pending.length === 0}><RefreshCw className="h-4 w-4" aria-hidden /> Synchroniser maintenant</Button>
          </>
        }
      />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Connexion" value={online ? <span className="inline-flex items-center gap-2"><Wifi className="h-5 w-5" aria-hidden /> En ligne</span> : <span className="inline-flex items-center gap-2"><WifiOff className="h-5 w-5" aria-hidden /> Hors ligne</span>} tone={online ? "green" : "orange"} />
        <StatCard label="En attente" value={pending.length} hint="Envoyées automatiquement au retour du réseau" tone="blue" />
        <StatCard label="Rejetées" value={rejected.length} hint="À corriger, relancer ou supprimer" tone="red" />
        <StatCard label="Synchronisées" value={done.length} tone="green" />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <DataTable
            caption="File de synchronisation"
            columns={[
              { key: "d", header: "Saisie le", cell: (o) => formatDateTime(o.client_timestamp), csv: (o) => o.client_timestamp },
              { key: "t", header: "Opération", cell: (o) => <div><p className="font-medium">{o.label ?? label(o.op_type)}</p><p className="text-xs text-slate-500">{label(o.op_type)}</p></div>, csv: (o) => o.label ?? o.op_type },
              { key: "s", header: "Statut", cell: (o) => <StatusBadge status={o.status === "done" ? "synced" : o.status} />, csv: (o) => o.status },
              {
                key: "e",
                header: "Détail",
                cell: (o) =>
                  o.status === "rejected" ? <span className="text-xs text-danger">{o.error_message ?? o.error_code}</span>
                  : o.status === "done" ? <span className="text-xs text-slate-500">{o.synced_at ? formatDateTime(o.synced_at) : ""}</span>
                  : o.attempts > 0 ? <span className="text-xs text-warning">{o.attempts} tentative(s){o.error_message ? ` · ${o.error_message}` : ""}</span>
                  : <span className="text-xs text-slate-500">En file</span>,
                csv: (o) => o.error_message,
              },
              {
                key: "a",
                header: "Actions",
                cell: (o) =>
                  o.status !== "done" && (
                    <div className="flex gap-1">
                      <Button size="sm" variant="ghost" onClick={() => run(`retry-${o.client_op_id}`, async () => { await retryOp(o.client_op_id); if (online) await flush({ force: true }); })} loading={busy === `retry-${o.client_op_id}`} aria-label="Relancer"><RotateCcw className="h-4 w-4" aria-hidden /></Button>
                      <Button size="sm" variant="ghost" className="text-danger" onClick={() => setConfirmRemove(o)} aria-label="Supprimer"><Trash2 className="h-4 w-4" aria-hidden /></Button>
                    </div>
                  ),
              },
            ]}
            rows={ops ? [...rejected, ...pending, ...done] : undefined}
            rowKey={(o) => o.client_op_id}
            isLoading={ops === undefined}
            exportName="file-synchronisation"
            toolbar={done.length > 0 && <Button variant="outline" size="sm" onClick={() => run("clear", clearDone)} loading={busy === "clear"}>Effacer les synchronisées</Button>}
            empty={{ title: "Aucune saisie hors ligne", description: "Les réceptions, consommations, contrôles, relevés et pointages saisis sans réseau apparaîtront ici." }}
          />
        </div>
        <Card>
          <CardHeader title="Mode hors ligne" description={snapshot ? `Données préparées le ${formatDateTime(snapshot.generated_at)}` : "Aucune donnée de référence préparée sur cet appareil."} />
          <CardContent className="space-y-3 text-sm">
            {snapshot && (
              <>
                <ul className="grid grid-cols-2 gap-1">{Object.entries(snapshot.counts).map(([k, n]) => <li key={k} className="flex justify-between rounded bg-brand-grey px-2 py-1"><span>{COUNT_LABELS[k]}</span><span className="font-medium tabular-nums">{n}</span></li>)}</ul>
                <div>
                  <p className="font-medium">Saisies autorisées hors ligne</p>
                  <p className="text-slate-600">{snapshot.allowed_op_types.map((o) => label(o)).join(", ") || "Aucune"}</p>
                </div>
              </>
            )}
            <p className="text-xs text-slate-500">Les libérations de lots, approbations de recettes, clôtures d&apos;OF et validations d&apos;inventaire exigent une connexion : elles ne sont jamais réalisées hors ligne.</p>
          </CardContent>
        </Card>
      </div>
      <ConfirmDialog open={Boolean(confirmRemove)} onOpenChange={(o) => !o && setConfirmRemove(null)} title="Supprimer cette saisie ?" description="La saisie sera définitivement retirée de cet appareil sans être envoyée au serveur." confirmLabel="Supprimer" tone="danger"
        onConfirm={async () => { if (confirmRemove) { await removeOp(confirmRemove.client_op_id); setConfirmRemove(null); reload(); } }} />
    </>
  );
}
