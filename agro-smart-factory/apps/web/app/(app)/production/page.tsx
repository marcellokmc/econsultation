"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, Input, Select, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { PageHeader } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { itemOptions, namedOptions, useAction, useById, useItems, useLines, usePaging, useWarehouses } from "@/lib/hooks";
import type { OrderOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatDateTime, formatQty } from "@/lib/format";
import { ENUMS, enumOptions, t } from "@/lib/i18n/fr";

export default function OrdersPage() {
  const { can } = useAuth();
  const router = useRouter();
  const paging = usePaging(25);
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const list = useQuery({ queryKey: ["production", "orders", paging.page, status, q], queryFn: () => api.get<Page<OrderOut>>("/production/orders", { page: paging.page, page_size: paging.pageSize, status, q }) });
  const itemsQ = useItems();
  const items = useById(itemsQ.data);
  const whs = useWarehouses();
  const lines = useLines();
  const [open, setOpen] = useState(false);
  const create = useAction((b: Record<string, unknown>) => api.post<OrderOut>("/production/orders", b), { success: (o) => `Ordre ${o.number} créé`, invalidate: [["production", "orders"]], onSuccess: (o) => router.push(`/production/${o.id}`) });
  const fields = useMemo<FieldDef[]>(
    () => [
      { name: "product_item_id", label: "Produit", type: "select", required: true, options: itemOptions((itemsQ.data ?? []).filter((i) => i.kind === "finished_product" || i.kind === "semi_finished")), wide: true, hint: "La dernière version de recette approuvée est utilisée." },
      { name: "planned_quantity", label: "Quantité planifiée (unité de base)", type: "number", required: true, positive: true },
      { name: "line_id", label: "Ligne de production", type: "select", options: namedOptions(lines.data) },
      { name: "source_warehouse_id", label: "Entrepôt des matières", type: "select", required: true, options: namedOptions(whs.data) },
      { name: "output_warehouse_id", label: "Entrepôt des produits finis", type: "select", required: true, options: namedOptions(whs.data) },
      { name: "planned_start", label: "Début planifié", type: "datetime" },
      { name: "planned_end", label: "Fin planifiée", type: "datetime" },
      { name: "notes", label: "Notes", type: "textarea" },
    ],
    [itemsQ.data, whs.data, lines.data],
  );
  const btn = can("production.write") ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" aria-hidden /> Nouvel ordre</Button> : null;
  return (
    <>
      <PageHeader title={t.nav.production} description="Ordres de fabrication : planification, exécution, rendement et coûts réels." actions={btn} />
      <DataTable
        columns={[
          { key: "number", header: "N° OF", cell: (o) => <span className="font-medium">{o.number}</span>, csv: (o) => o.number },
          { key: "product", header: "Produit", cell: (o) => items.get(o.product_item_id)?.name ?? "—", csv: (o) => items.get(o.product_item_id)?.name },
          { key: "qty", header: "Qté planifiée", cell: (o) => formatQty(o.planned_quantity, items.get(o.product_item_id)?.base_unit_code), align: "right", csv: (o) => o.planned_quantity },
          { key: "start", header: "Début planifié", cell: (o) => formatDateTime(o.planned_start), csv: (o) => o.planned_start },
          { key: "actual", header: "Début réel", cell: (o) => formatDateTime(o.actual_start), csv: (o) => o.actual_start },
          { key: "status", header: "Statut", cell: (o) => <StatusBadge status={o.status} />, csv: (o) => o.status },
        ]}
        rows={list.data?.items}
        rowKey={(o) => o.id}
        isLoading={list.isLoading}
        error={list.error}
        onRetry={() => list.refetch()}
        onRowClick={(o) => router.push(`/production/${o.id}`)}
        exportName="ordres-fabrication"
        pagination={list.data ? { page: paging.page, pageSize: paging.pageSize, total: list.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={
          <>
            <div><label htmlFor="of-q" className="sr-only">Rechercher</label><Input id="of-q" placeholder="N° d'OF" value={q} onChange={(e) => { setQ(e.target.value); paging.reset(); }} className="w-44" /></div>
            <div><label htmlFor="of-status" className="sr-only">Statut</label><Select id="of-status" options={enumOptions(ENUMS.productionStatus)} placeholder="Tous les statuts" value={status} onChange={(e) => { setStatus(e.target.value); paging.reset(); }} className="w-44" /></div>
          </>
        }
        empty={{ title: status || q ? t.empty.filtered : "Aucun ordre de fabrication", description: "Un OF nécessite une recette approuvée pour le produit.", action: btn }}
      />
      <FormDialog open={open} onOpenChange={setOpen} title="Nouvel ordre de fabrication" fields={fields} size="lg"
        onSubmit={async (v) => {
          const r = reader(v);
          await create.mutateAsync({ product_item_id: r.str("product_item_id"), planned_quantity: r.num("planned_quantity"), line_id: r.opt("line_id"), source_warehouse_id: r.str("source_warehouse_id"), output_warehouse_id: r.str("output_warehouse_id"), planned_start: r.dt("planned_start"), planned_end: r.dt("planned_end"), notes: r.opt("notes") });
        }} />
    </>
  );
}
