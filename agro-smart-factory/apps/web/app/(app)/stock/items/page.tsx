"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Badge, Button, ConfirmDialog, Input, Select } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader, type FieldDef, type FormValues } from "@/components/forms/form-dialog";
import { RequirePermission } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { toOptions, useAction, usePaging, useUnits } from "@/lib/hooks";
import type { CategoryOut, ItemOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatMoney, formatQty } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

const KEY = ["catalog", "items"];

function ItemsPage() {
  const { can, currency } = useAuth();
  const paging = usePaging(25);
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("");
  const list = useQuery({ queryKey: [...KEY, paging.page, q, kind], queryFn: () => api.get<Page<ItemOut>>("/catalog/items", { page: paging.page, page_size: paging.pageSize, q, kind }) });
  const units = useUnits();
  const cats = useQuery({ queryKey: ["catalog", "categories"], queryFn: () => api.get<CategoryOut[]>("/catalog/categories") });
  const [editing, setEditing] = useState<ItemOut | null>(null);
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState<ItemOut | null>(null);
  const save = useAction(({ id, body }: { id?: string; body: unknown }) => (id ? api.patch(`/catalog/items/${id}`, body) : api.post("/catalog/items", body)), { success: "Article enregistré", invalidate: [KEY] });
  const del = useAction((id: string) => api.del(`/catalog/items/${id}`), { success: "Article supprimé", invalidate: [KEY] });
  const writable = can("catalog.write");

  const common = useMemo<FieldDef[]>(
    () => [
      { name: "name", label: "Désignation", required: true, wide: true },
      { name: "category_id", label: "Catégorie", type: "select", options: toOptions(cats.data, (c) => c.id, (c) => c.name) },
      { name: "standard_cost", label: "Coût standard (par unité de base)", type: "number", min: 0 },
      { name: "sale_price", label: "Prix de vente", type: "number", min: 0 },
      { name: "min_stock", label: "Stock minimum", type: "number", min: 0 },
      { name: "reorder_quantity", label: "Quantité de réapprovisionnement", type: "number", min: 0 },
      { name: "shelf_life_days", label: "Durée de vie (jours)", type: "integer", min: 1 },
      { name: "stock_strategy", label: "Stratégie de sortie", type: "select", options: [{ value: "FEFO", label: "FEFO (premier périmé, premier sorti)" }, { value: "FIFO", label: "FIFO (premier entré, premier sorti)" }] },
      { name: "barcode", label: "Code-barres" },
      { name: "requires_quality_release", label: "Libération qualité requise (quarantaine à l'entrée)", type: "checkbox", wide: true },
      { name: "is_active", label: "Actif", type: "checkbox" },
      { name: "description", label: "Description", type: "textarea" },
    ],
    [cats.data],
  );
  const createFields = useMemo<FieldDef[]>(
    () => [
      { name: "code", label: "Code", required: true },
      { name: "kind", label: "Type", type: "select", required: true, options: enumOptions(ENUMS.itemKind) },
      { name: "base_unit_id", label: "Unité de base", type: "select", required: true, options: toOptions(units.data, (u) => u.id, (u) => `${u.code} — ${u.name}`) },
      ...common,
    ],
    [common, units.data],
  );
  // Lifting the quality-release requirement is reserved to quality managers (API returns 403 otherwise).
  const lockRelease = Boolean(editing?.requires_quality_release) && !can("quality.manage");
  const editFields = lockRelease
    ? common.map((f) => (f.name === "requires_quality_release" ? { ...f, disabled: true, label: `${f.label} — seule la direction qualité peut lever cette exigence` } : f))
    : common;
  const toBody = (v: FormValues, isCreate: boolean) => {
    const r = reader(v);
    const base = {
      name: r.str("name"),
      category_id: r.opt("category_id"),
      standard_cost: r.numOr("standard_cost", "0"),
      sale_price: r.num("sale_price"),
      min_stock: r.numOr("min_stock", "0"),
      reorder_quantity: r.numOr("reorder_quantity", "0"),
      shelf_life_days: r.int("shelf_life_days"),
      stock_strategy: r.opt("stock_strategy"),
      barcode: r.opt("barcode"),
      requires_quality_release: r.bool("requires_quality_release"),
      is_active: r.bool("is_active"),
      description: r.opt("description"),
    };
    if (!isCreate && lockRelease) {
      const { requires_quality_release: _locked, ...rest } = base;
      void _locked;
      return rest;
    }
    return isCreate ? { ...base, code: r.str("code"), kind: r.str("kind"), base_unit_id: r.str("base_unit_id") } : base;
  };
  const btn = writable ? <Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" aria-hidden /> Nouvel article</Button> : null;
  return (
    <>
      <DataTable
        columns={[
          { key: "code", header: "Code", cell: (i) => <code className="text-xs">{i.code}</code>, csv: (i) => i.code },
          { key: "name", header: "Désignation", cell: (i) => <span className="font-medium">{i.name}</span>, csv: (i) => i.name },
          { key: "kind", header: "Type", cell: (i) => label(i.kind), csv: (i) => label(i.kind) },
          { key: "unit", header: "Unité", cell: (i) => i.base_unit_code, csv: (i) => i.base_unit_code },
          { key: "cost", header: "Coût std.", cell: (i) => formatMoney(i.standard_cost, currency), align: "right", csv: (i) => i.standard_cost },
          { key: "price", header: "Prix vente", cell: (i) => formatMoney(i.sale_price, currency), align: "right", csv: (i) => i.sale_price },
          { key: "min", header: "Stock min.", cell: (i) => formatQty(i.min_stock, i.base_unit_code), align: "right", csv: (i) => i.min_stock },
          { key: "flags", header: "Paramètres", cell: (i) => <div className="flex flex-wrap gap-1"><Badge tone="blue">{i.stock_strategy}</Badge>{i.requires_quality_release && <Badge tone="orange">Libération QA</Badge>}{!i.is_active && <Badge>Inactif</Badge>}</div> },
          {
            key: "actions",
            header: "Actions",
            cell: (i) =>
              writable && (
                <div className="flex gap-1">
                  <Button size="sm" variant="ghost" onClick={() => setEditing(i)}>Modifier</Button>
                  <Button size="sm" variant="ghost" className="text-danger" onClick={() => setDeleting(i)}>Supprimer</Button>
                </div>
              ),
          },
        ]}
        rows={list.data?.items}
        rowKey={(i) => i.id}
        isLoading={list.isLoading}
        error={list.error}
        onRetry={() => list.refetch()}
        exportName="articles"
        pagination={list.data ? { page: paging.page, pageSize: paging.pageSize, total: list.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={
          <>
            {btn}
            <div><label htmlFor="it-q" className="sr-only">Rechercher</label><Input id="it-q" placeholder="Code ou désignation" value={q} onChange={(e) => { setQ(e.target.value); paging.reset(); }} className="w-56" /></div>
            <div><label htmlFor="it-kind" className="sr-only">Type</label><Select id="it-kind" options={enumOptions(ENUMS.itemKind)} placeholder="Tous les types" value={kind} onChange={(e) => { setKind(e.target.value); paging.reset(); }} className="w-48" /></div>
          </>
        }
        empty={{ title: "Aucun article", description: "Créez vos matières premières, emballages et produits finis.", action: btn }}
      />
      <FormDialog open={creating} onOpenChange={setCreating} title="Nouvel article" fields={createFields} size="lg" initial={{ is_active: true, stock_strategy: "FEFO", standard_cost: "0", min_stock: "0", reorder_quantity: "0" }}
        onSubmit={async (v) => { await save.mutateAsync({ body: toBody(v, true) }); }} />
      <FormDialog open={Boolean(editing)} onOpenChange={(o) => !o && setEditing(null)} title={`Modifier ${editing?.code ?? ""}`} fields={editFields} size="lg" initial={editing ?? undefined}
        onSubmit={async (v) => { if (editing) await save.mutateAsync({ id: editing.id, body: toBody(v, false) }); }} />
      <ConfirmDialog open={Boolean(deleting)} onOpenChange={(o) => !o && setDeleting(null)} title={`Supprimer ${deleting?.name ?? ""}`} description="L'article sera archivé. L'historique (lots, mouvements) est conservé." tone="danger" confirmLabel="Supprimer" loading={del.isPending}
        onConfirm={async () => { if (deleting) { await del.mutateAsync(deleting.id); setDeleting(null); } }} />
    </>
  );
}

export default function Page() {
  return (
    <RequirePermission anyOf={["catalog.read"]}>
      <ItemsPage />
    </RequirePermission>
  );
}
