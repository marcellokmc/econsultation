"use client";

import { use, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, Card, CardContent, CardHeader, ConfirmDialog, ErrorState, Input, PageSkeleton, StatCard, StatusBadge, Table, TBody, TD, TH, THead, TR, Tabs } from "@/components/ui";
import { PageHeader, RequirePermission } from "@/components/layout/page-header";
import { RecipeVersionDialog, type RecipeVersionBody } from "@/components/recipes/recipe-version-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useById, useItems, useUnits } from "@/lib/hooks";
import { useOnline } from "@/lib/offline/hooks";
import type { RecipeOut, RecipeVersionOut } from "@/lib/schemas";
import type { RecipeCost, RecipeScale } from "@/lib/types";
import { formatDateTime, formatMoney, formatPct, formatQty } from "@/lib/format";
import { label, t } from "@/lib/i18n/fr";
import { normDecimal } from "@/lib/validation";

function VersionPanel({ v, productUnit }: { v: RecipeVersionOut; productUnit?: string }) {
  const { can } = useAuth();
  const online = useOnline();
  const items = useById(useItems().data);
  const units = useById(useUnits().data);
  const cost = useQuery({ queryKey: ["recipes", "cost", v.id], queryFn: () => api.get<RecipeCost>(`/recipe-versions/${v.id}/cost`) });
  const [qty, setQty] = useState("");
  const [scaleQty, setScaleQty] = useState<string | null>(null);
  const scale = useQuery({ queryKey: ["recipes", "scale", v.id, scaleQty], queryFn: () => api.get<RecipeScale>(`/recipe-versions/${v.id}/scale`, { quantity: scaleQty }), enabled: Boolean(scaleQty) });
  const [approve, setApprove] = useState(false);
  const [edit, setEdit] = useState(false);
  const approveA = useAction(() => api.post(`/recipe-versions/${v.id}/approve`), { success: `Version ${v.version} approuvée`, invalidate: [["recipes"]] });
  const update = useAction((b: RecipeVersionBody) => api.put(`/recipe-versions/${v.id}`, b), { success: "Version mise à jour", invalidate: [["recipes"]] });
  const validQty = /^\d+([.,]\d+)?$/.test(qty.trim()) && Number(normDecimal(qty)) > 0;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={v.status} />
        <span className="text-sm text-slate-500">Créée le {formatDateTime(v.created_at)}{v.approved_at && ` · approuvée le ${formatDateTime(v.approved_at)}`}</span>
        <div className="ml-auto flex gap-2">
          {v.status === "draft" && can("recipes.write") && <Button variant="outline" size="sm" onClick={() => setEdit(true)}>Modifier le brouillon</Button>}
          {v.status === "draft" && can("recipes.approve") && <Button size="sm" onClick={() => setApprove(true)} disabled={!online} title={!online ? t.common.offlineDisabled : undefined}>Approuver</Button>}
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard label="Quantité de lot" value={formatQty(v.batch_quantity, productUnit)} tone="blue" />
        <StatCard label="Rendement attendu" value={formatPct(v.expected_yield_pct)} tone="green" />
        <StatCard label="Coût théorique unitaire" value={cost.data ? formatMoney(cost.data.unit_cost, cost.data.currency) : "—"} hint={cost.data ? `Lot : ${formatMoney(cost.data.batch_cost, cost.data.currency)}` : undefined} tone="orange" />
      </div>
      <Card>
        <CardHeader title="Composition et coût théorique" description="Quantités en unité de base, pertes prévues incluses, valorisées au coût standard." />
        <Table>
          <THead><tr><TH>Article</TH><TH className="text-right">Quantité saisie</TH><TH className="text-right">Perte</TH><TH className="text-right">Qté base (avec pertes)</TH><TH className="text-right">Coût std.</TH><TH className="text-right">Coût</TH></tr></THead>
          <TBody>
            {v.lines.map((l) => {
              const c = cost.data?.lines.find((x) => x.item_id === l.item_id);
              return (
                <TR key={l.id}>
                  <TD><p className="font-medium">{items.get(l.item_id)?.name ?? "—"}</p>{l.notes && <p className="text-xs text-slate-500">{l.notes}</p>}</TD>
                  <TD className="text-right">{formatQty(l.quantity, units.get(l.unit_id)?.code)}</TD>
                  <TD className="text-right">{formatPct(l.loss_pct)}</TD>
                  <TD className="text-right">{c ? formatQty(c.quantity_base, c.unit) : "—"}</TD>
                  <TD className="text-right">{c ? formatMoney(c.standard_cost, cost.data?.currency) : "—"}</TD>
                  <TD className="text-right font-medium">{c ? formatMoney(c.cost, cost.data?.currency) : "—"}</TD>
                </TR>
              );
            })}
          </TBody>
        </Table>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Calculateur de besoins" description="Quantités nécessaires pour produire une quantité donnée." />
          <CardContent>
            <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (validQty) setScaleQty(normDecimal(qty)); }}>
              <div className="flex-1"><label htmlFor={`scale-${v.id}`} className="mb-1 block text-sm font-medium">Quantité à produire {productUnit && `(${productUnit})`}</label><Input id={`scale-${v.id}`} inputMode="decimal" value={qty} onChange={(e) => setQty(e.target.value)} /></div>
              <Button type="submit" disabled={!validQty} loading={scale.isFetching}>Calculer</Button>
            </form>
            {scale.data && (
              <Table className="mt-3">
                <THead><tr><TH>Article</TH><TH className="text-right">Besoin</TH></tr></THead>
                <TBody>{scale.data.lines.map((l) => <TR key={l.item_id}><TD>{l.item_name}</TD><TD className="text-right font-medium">{formatQty(l.quantity, l.unit)}</TD></TR>)}</TBody>
              </Table>
            )}
            {scale.error && <ErrorState error={scale.error} />}
          </CardContent>
        </Card>
        <Card>
          <CardHeader title="Mode opératoire" />
          <CardContent><p className="text-sm whitespace-pre-wrap text-slate-700">{v.instructions || "Aucune instruction saisie."}</p>{v.change_notes && <p className="mt-3 text-xs text-slate-500">Notes de version : {v.change_notes}</p>}</CardContent>
        </Card>
      </div>
      <ConfirmDialog open={approve} onOpenChange={setApprove} title={`Approuver la version ${v.version}`} description="La version approuvée devient la référence pour les nouveaux ordres de fabrication ; l'ancienne version approuvée sera archivée. Une version approuvée est figée." confirmLabel="Approuver" loading={approveA.isPending}
        onConfirm={async () => { await approveA.mutateAsync(undefined); setApprove(false); }} />
      <RecipeVersionDialog open={edit} onOpenChange={setEdit} mode={{ kind: "edit", base: v }} onSubmit={async (b) => { await update.mutateAsync(b as RecipeVersionBody); }} />
    </div>
  );
}

function RecipeDetail({ id }: { id: string }) {
  const { can } = useAuth();
  const q = useQuery({ queryKey: ["recipes", id], queryFn: () => api.get<RecipeOut>(`/recipes/${id}`) });
  const items = useById(useItems().data);
  const [tab, setTab] = useState<string>("");
  const [newVersion, setNewVersion] = useState(false);
  const add = useAction((b: RecipeVersionBody) => api.post<RecipeVersionOut>(`/recipes/${id}/versions`, b), { success: (v) => `Version ${v.version} créée en brouillon`, invalidate: [["recipes"]], onSuccess: (v) => setTab(v.id) });
  const versions = [...(q.data?.versions ?? [])].sort((a, b) => b.version - a.version);
  useEffect(() => {
    if (!tab && versions.length) setTab((versions.find((v) => v.status === "approved") ?? versions[0]).id);
  }, [versions, tab]);
  if (q.isLoading) return <PageSkeleton />;
  if (q.error || !q.data) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const r = q.data;
  const product = items.get(r.product_item_id);
  const current = versions.find((v) => v.id === tab) ?? versions[0];
  return (
    <>
      <PageHeader title={r.name} description={`${r.code} · Produit : ${product?.name ?? "—"}${r.description ? ` · ${r.description}` : ""}`} back={{ href: "/recipes", label: t.nav.recipes }}
        actions={can("recipes.write") && <Button onClick={() => setNewVersion(true)}>Nouvelle version</Button>} />
      <Tabs className="mb-4" value={current?.id ?? ""} onChange={setTab} items={versions.map((v) => ({ value: v.id, label: `v${v.version} · ${label(v.status)}` }))} />
      {current && <VersionPanel key={current.id} v={current} productUnit={product?.base_unit_code} />}
      <RecipeVersionDialog open={newVersion} onOpenChange={setNewVersion} mode={{ kind: "version", base: current }} onSubmit={async (b) => { await add.mutateAsync(b as RecipeVersionBody); }} />
    </>
  );
}

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <RequirePermission anyOf={["recipes.read"]}>
      <RecipeDetail id={id} />
    </RequirePermission>
  );
}
