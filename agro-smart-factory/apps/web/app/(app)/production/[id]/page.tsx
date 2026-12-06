"use client";

import { use, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button, Card, CardContent, CardHeader, ConfirmDialog, ErrorState, InlineAlert, PageSkeleton, StatCard, StatusBadge, Table, TBody, TD, TH, THead, TR, Tabs, Badge, useToast } from "@/components/ui";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { PageHeader } from "@/components/layout/page-header";
import { balanceLabel, useBalances } from "@/components/stock/stock-dialogs";
import { cachedFetch } from "@/lib/offline/cache";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { itemOptions, toOptions, useAction, useById, useEmployees, useItems, useLines, useWarehouses } from "@/lib/hooks";
import { useOfflineSubmit, useOnline } from "@/lib/offline/hooks";
import type { OrderOut } from "@/lib/schemas";
import type { ProductionReport } from "@/lib/types";
import { formatDateTime, formatMoney, formatNumber, formatPct, formatQty, toNumber } from "@/lib/format";
import { ENUMS, enumOptions, label, t } from "@/lib/i18n/fr";

const OPEN = ["planned", "released", "in_progress"];

export default function OrderDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useAuth();
  const online = useOnline();
  const submitOffline = useOfflineSubmit();
  const order = useQuery({ queryKey: ["production", "orders", id], queryFn: () => cachedFetch(`order:${id}`, () => api.get<OrderOut>(`/production/orders/${id}`)) });
  const report = useQuery({ queryKey: ["production", "orders", id, "report"], queryFn: () => api.get<ProductionReport>(`/production/orders/${id}/report`) });
  const itemsQ = useItems();
  const items = useById(itemsQ.data);
  const whs = useById(useWarehouses().data);
  const lines = useById(useLines().data);
  const employeesQ = useEmployees();
  const employees = useById(employeesQ.data);
  const [tab, setTab] = useState("consumptions");
  const [dialog, setDialog] = useState<null | "consume" | "backflush" | "output" | "loss" | "times" | "operator" | "start" | "complete" | "close" | "cancel">(null);
  const o = order.data;
  const balances = useBalances({ warehouse_id: o?.source_warehouse_id }, dialog === "consume" && Boolean(o));
  const keys = [["production", "orders"], ["stock"]];
  const toast = useToast();
  const post = useAction(({ path, body }: { path: string; body?: unknown }) => api.post(`/production/orders/${id}/${path}`, body ?? {}), { invalidate: keys });
  const put = useAction(({ path, body }: { path: string; body: unknown }) => api.put(`/production/orders/${id}/${path}`, body), { invalidate: keys, success: "Enregistré" });

  const consumeFields = useMemo<FieldDef[]>(() => {
    const recipeItems = new Set((report.data?.materials ?? []).map((m) => m.item_id));
    const opts = itemOptions((itemsQ.data ?? []).filter((i) => recipeItems.size === 0 || recipeItems.has(i.id) || i.kind !== "finished_product"));
    return [
      { name: "item_id", label: "Matière / emballage", type: "select", required: true, options: opts, wide: true },
      { name: "quantity", label: "Quantité (unité de base)", type: "number", required: true, positive: true },
      { name: "lot_id", label: "Lot (facultatif, sinon FEFO)", type: "select", options: (balances.data ?? []).filter((b) => b.quality_status === "released").map((b) => ({ value: b.lot_id, label: balanceLabel(b) })), wide: true },
    ];
  }, [report.data, itemsQ.data, balances.data]);

  if (order.isLoading) return <PageSkeleton />;
  if (order.error || !o) return <ErrorState error={order.error} onRetry={() => order.refetch()} />;
  const product = items.get(o.product_item_id);
  const unit = product?.base_unit_code;
  const isOpen = OPEN.includes(o.status);
  const canExec = can("production.execute") && isOpen;
  const r = report.data;

  const run = async (path: string, success: string, body?: unknown) => {
    await post.mutateAsync({ path, body });
    toast.success(success);
  };

  const offline = async (opType: "production.consume" | "production.output" | "production.loss", path: string, body: Record<string, unknown>, success: string, labelText: string) => {
    const res = await submitOffline(opType, { order_id: id, ...body }, () => post.mutateAsync({ path, body }), labelText);
    if (!res.queued) toast.success(success);
  };

  return (
    <>
      <PageHeader
        title={`OF ${o.number}`}
        description={`${product?.name ?? "—"} · ${formatQty(o.planned_quantity, unit)} planifiés · ${o.line_id ? (lines.get(o.line_id)?.name ?? "") : "sans ligne"}`}
        back={{ href: "/production", label: "Ordres de fabrication" }}
        actions={
          <>
            <StatusBadge status={o.status} />
            {can("production.execute") && ["planned", "released"].includes(o.status) && <Button onClick={() => setDialog("start")}>Démarrer</Button>}
            {can("production.execute") && o.status === "in_progress" && <Button onClick={() => setDialog("complete")}>Terminer</Button>}
            {can("production.close") && o.status === "completed" && (
              <Button variant="secondary" onClick={() => setDialog("close")} disabled={!online} title={!online ? t.common.offlineDisabled : undefined}>Clôturer</Button>
            )}
            {can("production.write") && isOpen && <Button variant="outline" className="text-danger" onClick={() => setDialog("cancel")}>Annuler l&apos;OF</Button>}
          </>
        }
      />
      {!online && o.status === "completed" && <div className="mb-3"><InlineAlert tone="warning">{t.common.offlineDisabled}</InlineAlert></div>}
      <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Produit" value={formatQty(r?.quantities.produced, unit)} hint={`sur ${formatQty(o.planned_quantity, unit)} planifiés`} tone="green" />
        <StatCard label="Rendement vs plan" value={formatPct(r?.quantities.yield_vs_plan_pct)} hint={`Attendu : ${formatPct(r?.quantities.expected_yield_pct)}`} tone="blue" />
        <StatCard label="Pertes" value={formatQty(r?.quantities.losses, unit)} tone="orange" />
        <StatCard label="Coût réel unitaire" value={r?.costs ? formatMoney(r.costs.actual_unit_cost, r.costs.currency) : "—"} hint={r?.costs ? `Théorique : ${formatMoney(r.costs.theoretical_unit_cost, r.costs.currency)}` : "Accès coûts restreint"} tone="red" />
      </div>
      <Card className="mb-4">
        <CardContent className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <p><span className="text-slate-500">Entrepôt matières : </span>{whs.get(o.source_warehouse_id)?.name ?? "—"}</p>
          <p><span className="text-slate-500">Entrepôt produits : </span>{whs.get(o.output_warehouse_id)?.name ?? "—"}</p>
          <p><span className="text-slate-500">Début réel : </span>{formatDateTime(o.actual_start)}</p>
          <p><span className="text-slate-500">Fin réelle : </span>{formatDateTime(o.actual_end)}</p>
        </CardContent>
      </Card>
      <Tabs className="mb-4" value={tab} onChange={setTab} items={[{ value: "consumptions", label: "Consommations" }, { value: "outputs", label: "Production" }, { value: "losses", label: "Pertes" }, { value: "time", label: "Temps & opérateurs" }, { value: "report", label: "Rapport" }]} />
      {report.error && <ErrorState error={report.error} onRetry={() => report.refetch()} />}

      {tab === "consumptions" && (
        <Card>
          <CardHeader title="Consommations de matières" description="Théorique (recette × quantité produite) comparé au réel consommé." actions={canExec && <><Button size="sm" onClick={() => setDialog("consume")}>Consommer</Button><Button size="sm" variant="outline" onClick={() => setDialog("backflush")}>Consommation automatique (backflush)</Button></>} />
          <Table>
            <THead><tr><TH>Article</TH><TH className="text-right">Théorique (plan)</TH><TH className="text-right">Théorique (produit)</TH><TH className="text-right">Réel</TH><TH className="text-right">Écart</TH></tr></THead>
            <TBody>
              {(r?.materials ?? []).map((m) => (
                <TR key={m.item_id}>
                  <TD><span className="font-medium">{m.item_name}</span> {!m.in_recipe && <Badge tone="orange">Hors recette</Badge>}</TD>
                  <TD className="text-right">{formatQty(m.theoretical_for_plan, m.unit)}</TD>
                  <TD className="text-right">{formatQty(m.theoretical_for_actual_output, m.unit)}</TD>
                  <TD className="text-right font-medium">{formatQty(m.actual, m.unit)}</TD>
                  <TD className={`text-right ${toNumber(m.variance) > 0 ? "text-danger" : ""}`}>{formatQty(m.variance, m.unit)} {m.variance_pct !== null && `(${formatPct(m.variance_pct)})`}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </Card>
      )}

      {tab === "outputs" && (
        <Card>
          <CardHeader title="Production déclarée" description="Chaque déclaration crée un lot de produit fini (en quarantaine si une libération qualité est requise)." actions={canExec && <Button size="sm" onClick={() => setDialog("output")}>Déclarer une production</Button>} />
          <Table>
            <THead><tr><TH>Lot</TH><TH className="text-right">Quantité</TH><TH>Date</TH><TH>Statut qualité</TH></tr></THead>
            <TBody>
              {(r?.outputs ?? []).map((x) => (
                <TR key={x.lot_id + x.recorded_at}><TD className="font-medium">{x.lot_number}</TD><TD className="text-right">{formatQty(x.quantity, unit)}</TD><TD>{formatDateTime(x.recorded_at)}</TD><TD><StatusBadge status={x.quality_status} /></TD></TR>
              ))}
            </TBody>
          </Table>
          {r && r.outputs.length === 0 && <p className="p-4 text-sm text-slate-500">Aucune production déclarée.</p>}
        </Card>
      )}

      {tab === "losses" && (
        <Card>
          <CardHeader title="Pertes" actions={canExec && <Button size="sm" onClick={() => setDialog("loss")}>Déclarer une perte</Button>} />
          <Table>
            <THead><tr><TH>Date</TH><TH>Type</TH><TH>Article</TH><TH className="text-right">Quantité</TH><TH>Motif</TH></tr></THead>
            <TBody>
              {(r?.losses ?? []).map((l) => (
                <TR key={l.id}><TD>{formatDateTime(l.recorded_at)}</TD><TD>{label(l.loss_type)}</TD><TD>{l.item_id ? (items.get(l.item_id)?.name ?? "—") : (product?.name ?? "Produit")}</TD><TD className="text-right">{formatNumber(l.quantity)}</TD><TD>{l.reason ?? "—"}</TD></TR>
              ))}
            </TBody>
          </Table>
          {r && r.losses.length === 0 && <p className="p-4 text-sm text-slate-500">Aucune perte déclarée.</p>}
        </Card>
      )}

      {tab === "time" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader title="Temps et énergie" actions={canExec && <Button size="sm" variant="outline" onClick={() => setDialog("times")}>Saisir</Button>} />
            <CardContent>
              <dl className="grid grid-cols-2 gap-2 text-sm">
                <dt className="text-slate-500">Heures main-d&apos;œuvre</dt><dd>{formatNumber(r?.time.labor_hours)} h</dd>
                <dt className="text-slate-500">Heures machine</dt><dd>{formatNumber(r?.time.machine_hours)} h</dd>
                <dt className="text-slate-500">Énergie</dt><dd>{formatNumber(r?.time.energy_kwh)} kWh</dd>
                <dt className="text-slate-500">Arrêts</dt><dd>{formatNumber(r?.time.downtime_minutes)} min</dd>
                <dt className="text-slate-500">Durée réelle</dt><dd>{r?.time.duration_hours !== null && r?.time.duration_hours !== undefined ? `${formatNumber(r.time.duration_hours)} h` : "—"}</dd>
              </dl>
            </CardContent>
          </Card>
          <Card>
            <CardHeader title="Opérateurs" actions={canExec && <Button size="sm" variant="outline" onClick={() => setDialog("operator")} disabled={!employeesQ.data?.length} title={!employeesQ.data?.length ? "Créez d'abord des employés (module RH)" : undefined}>Affecter</Button>} />
            <Table>
              <THead><tr><TH>Employé</TH><TH>Rôle</TH><TH className="text-right">Heures</TH></tr></THead>
              <TBody>
                {(r?.time.operators ?? []).map((op) => {
                  const e = employees.get(op.employee_id);
                  return <TR key={op.employee_id}><TD>{e ? `${e.first_name} ${e.last_name}` : op.employee_id.slice(0, 8)}</TD><TD>{op.role ?? "—"}</TD><TD className="text-right">{formatNumber(op.hours)}</TD></TR>;
                })}
              </TBody>
            </Table>
            {r && r.time.operators.length === 0 && <p className="p-4 text-sm text-slate-500">Aucun opérateur affecté.</p>}
          </Card>
        </div>
      )}

      {tab === "report" && r && <ReportTab r={r} unit={unit} />}

      {/* ---------------------------------------------------------------- dialogs */}
      <FormDialog open={dialog === "consume"} onOpenChange={(v) => setDialog(v ? "consume" : null)} title="Consommer une matière" description="Seuls les lots libérés peuvent être consommés." fields={consumeFields}
        onSubmit={async (v) => { const x = reader(v); await offline("production.consume", "consumptions", { item_id: x.str("item_id"), quantity: x.num("quantity"), lot_id: x.opt("lot_id") }, "Consommation enregistrée", `Consommation OF ${o.number}`); }} />
      <FormDialog open={dialog === "backflush"} onOpenChange={(v) => setDialog(v ? "backflush" : null)} title="Consommation automatique" description="Consomme toutes les matières de la recette pour la quantité produite indiquée (FEFO)." fields={[{ name: "output_quantity", label: `Quantité produite (${unit ?? ""})`, type: "number", required: true, positive: true, wide: true }]}
        onSubmit={async (v) => { await run("backflush", "Consommations enregistrées", { output_quantity: reader(v).num("output_quantity") }); }} />
      <FormDialog open={dialog === "output"} onOpenChange={(v) => setDialog(v ? "output" : null)} title="Déclarer une production" fields={[
          { name: "quantity", label: `Quantité (${unit ?? ""})`, type: "number", required: true, positive: true },
          { name: "lot_number", label: "N° de lot", placeholder: "Automatique" },
          { name: "manufactured_at", label: "Date de fabrication", type: "date" },
          { name: "expiry_date", label: "Date de péremption", type: "date", hint: "Par défaut : durée de vie de l'article" },
        ]}
        onSubmit={async (v) => { const x = reader(v); await offline("production.output", "outputs", { quantity: x.num("quantity"), lot_number: x.opt("lot_number"), manufactured_at: x.opt("manufactured_at"), expiry_date: x.opt("expiry_date") }, "Production déclarée", `Production OF ${o.number}`); }} />
      <FormDialog open={dialog === "loss"} onOpenChange={(v) => setDialog(v ? "loss" : null)} title="Déclarer une perte" fields={[
          { name: "quantity", label: "Quantité", type: "number", required: true, positive: true },
          { name: "loss_type", label: "Type de perte", type: "select", required: true, options: enumOptions(ENUMS.lossType) },
          { name: "item_id", label: "Article concerné (vide = produit fini)", type: "select", options: itemOptions(itemsQ.data), wide: true },
          { name: "reason", label: "Motif", type: "textarea" },
        ]}
        onSubmit={async (v) => { const x = reader(v); await offline("production.loss", "losses", { quantity: x.num("quantity"), loss_type: x.str("loss_type"), item_id: x.opt("item_id"), reason: x.opt("reason") }, "Perte enregistrée", `Perte OF ${o.number}`); }} />
      <FormDialog open={dialog === "times"} onOpenChange={(v) => setDialog(v ? "times" : null)} title="Temps et énergie" initial={{ labor_hours: o.labor_hours, machine_hours: o.machine_hours, energy_kwh: o.energy_kwh, downtime_minutes: o.downtime_minutes }} fields={[
          { name: "labor_hours", label: "Heures main-d'œuvre", type: "number", min: 0 },
          { name: "machine_hours", label: "Heures machine", type: "number", min: 0 },
          { name: "energy_kwh", label: "Énergie (kWh)", type: "number", min: 0 },
          { name: "downtime_minutes", label: "Arrêts (minutes)", type: "integer", min: 0 },
        ]}
        onSubmit={async (v) => { const x = reader(v); await put.mutateAsync({ path: "times", body: { labor_hours: x.num("labor_hours"), machine_hours: x.num("machine_hours"), energy_kwh: x.num("energy_kwh"), downtime_minutes: x.int("downtime_minutes") } }); }} />
      <FormDialog open={dialog === "operator"} onOpenChange={(v) => setDialog(v ? "operator" : null)} title="Affecter un opérateur" fields={[
          { name: "employee_id", label: "Employé", type: "select", required: true, options: toOptions(employeesQ.data, (e) => e.id, (e) => `${e.matricule} — ${e.first_name} ${e.last_name}`), wide: true },
          { name: "role", label: "Rôle sur l'OF" },
          { name: "hours", label: "Heures", type: "number", min: 0 },
        ]}
        onSubmit={async (v) => { const x = reader(v); await put.mutateAsync({ path: "operators", body: { employee_id: x.str("employee_id"), role: x.opt("role"), hours: x.numOr("hours", "0") } }); }} />
      <ConfirmDialog open={dialog === "start"} onOpenChange={(v) => setDialog(v ? "start" : null)} title={`Démarrer l'OF ${o.number}`} confirmLabel="Démarrer" loading={post.isPending} onConfirm={async () => { await run("start", "Ordre démarré"); setDialog(null); }} />
      <ConfirmDialog open={dialog === "complete"} onOpenChange={(v) => setDialog(v ? "complete" : null)} title={`Terminer l'OF ${o.number}`} description="Plus aucune consommation ni production ne pourra être déclarée." confirmLabel="Terminer" loading={post.isPending} onConfirm={async () => { await run("complete", "Ordre terminé"); setDialog(null); }} />
      <ConfirmDialog open={dialog === "close"} onOpenChange={(v) => setDialog(v ? "close" : null)} title={`Clôturer l'OF ${o.number}`} description="La clôture fige les coûts réels de l'ordre. Opération définitive." tone="warning" confirmLabel="Clôturer" loading={post.isPending} onConfirm={async () => { await run("close", "Ordre clôturé"); setDialog(null); }} />
      <ConfirmDialog open={dialog === "cancel"} onOpenChange={(v) => setDialog(v ? "cancel" : null)} title={`Annuler l'OF ${o.number}`} description="Possible uniquement si aucune consommation ni production n'a été déclarée." tone="danger" reason="required" confirmLabel="Annuler l'OF" loading={post.isPending} onConfirm={async (reason) => { await run("cancel", "Ordre annulé", { reason }); setDialog(null); }} />
    </>
  );
}


function ReportTab({ r, unit }: { r: ProductionReport; unit?: string }) {
  const c = r.costs;
  const chart = c
    ? [
        { name: "Matières", theorique: toNumber(c.materials_theoretical_for_actual_output), reel: toNumber(c.materials_actual) },
        { name: "Main-d'œuvre", theorique: 0, reel: toNumber(c.labor) },
        { name: "Énergie", theorique: 0, reel: toNumber(c.energy) },
        { name: "Machine", theorique: 0, reel: toNumber(c.machine) },
        { name: "Frais généraux", theorique: toNumber(c.theoretical_total_for_actual_output) - toNumber(c.materials_theoretical_for_actual_output), reel: toNumber(c.overhead) },
        { name: "Total", theorique: toNumber(c.theoretical_total_for_actual_output), reel: toNumber(c.actual_total) },
      ]
    : [];
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Prévu / réalisé" />
        <Table>
          <THead><tr><TH>Indicateur</TH><TH className="text-right">Prévu</TH><TH className="text-right">Réalisé</TH></tr></THead>
          <TBody>
            <TR><TD>Quantité</TD><TD className="text-right">{formatQty(r.quantities.planned, unit)}</TD><TD className="text-right font-medium">{formatQty(r.quantities.produced, unit)}</TD></TR>
            <TR><TD>Rendement</TD><TD className="text-right">{formatPct(r.quantities.expected_yield_pct)}</TD><TD className="text-right font-medium">{formatPct(r.quantities.yield_vs_plan_pct)}</TD></TR>
            <TR><TD>Rendement matière (masse)</TD><TD className="text-right">—</TD><TD className="text-right">{formatPct(r.quantities.material_yield_pct)}</TD></TR>
            <TR><TD>Pertes</TD><TD className="text-right">—</TD><TD className="text-right">{formatQty(r.quantities.losses, unit)}</TD></TR>
            {c && <TR><TD>Coût total</TD><TD className="text-right">{formatMoney(c.theoretical_total_for_plan, c.currency)}</TD><TD className="text-right font-medium">{formatMoney(c.actual_total, c.currency)}</TD></TR>}
            {c && <TR><TD>Coût unitaire</TD><TD className="text-right">{formatMoney(c.theoretical_unit_cost, c.currency)}</TD><TD className="text-right font-medium">{formatMoney(c.actual_unit_cost, c.currency)}</TD></TR>}
          </TBody>
        </Table>
      </Card>
      <Card>
        <CardHeader title="Écarts matières" />
        <Table>
          <THead><tr><TH>Article</TH><TH className="text-right">Théorique</TH><TH className="text-right">Réel</TH><TH className="text-right">Écart</TH>{c && <><TH className="text-right">Coût théorique</TH><TH className="text-right">Coût réel</TH></>}</tr></THead>
          <TBody>
            {r.materials.map((m) => (
              <TR key={m.item_id}>
                <TD>{m.item_name}</TD>
                <TD className="text-right">{formatQty(m.theoretical_for_actual_output, m.unit)}</TD>
                <TD className="text-right">{formatQty(m.actual, m.unit)}</TD>
                <TD className={`text-right font-medium ${toNumber(m.variance) > 0 ? "text-danger" : "text-brand-green"}`}>{formatPct(m.variance_pct)}</TD>
                {c && <><TD className="text-right">{formatMoney(m.theoretical_cost, c.currency)}</TD><TD className="text-right">{formatMoney(m.actual_cost, c.currency)}</TD></>}
              </TR>
            ))}
          </TBody>
        </Table>
      </Card>
      {c ? (
        <Card>
          <CardHeader title="Coûts théoriques et réels" description={`Écart total : ${formatMoney(c.variance, c.currency)} · Frais généraux ${formatPct(c.overhead_pct)}`} />
          <CardContent>
            <div className="h-72" role="img" aria-label="Graphique comparant les coûts théoriques et réels par poste">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chart} margin={{ left: 10, right: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                  <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 12 }} tickFormatter={(v: number) => formatNumber(v, 0)} width={80} />
                  <Tooltip formatter={(v) => formatMoney(Number(v), c.currency)} />
                  <Legend />
                  <Bar dataKey="theorique" name="Théorique" fill="#122B35" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="reel" name="Réel" fill="#25845C" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      ) : (
        <InlineAlert tone="info">Les coûts ne sont visibles qu&apos;avec les permissions Finance ou Recettes.</InlineAlert>
      )}
    </div>
  );
}
