"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Input, Select } from "@/components/ui";
import { DataTable, type Column } from "@/components/data/data-table";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { itemOptions, namedOptions, useById, useItems, usePaging, useWarehouses } from "@/lib/hooks";
import type { MovementOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatDateTime, formatMoney, formatQty, toNumber } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

export default function MovementsPage() {
  const { currency } = useAuth();
  const paging = usePaging(50);
  const [f, setF] = useState({ item_id: "", warehouse_id: "", movement_type: "", date_from: "", date_to: "" });
  const set = (k: keyof typeof f, v: string) => { setF((x) => ({ ...x, [k]: v })); paging.reset(); };
  const q = useQuery({ queryKey: ["stock", "movements", paging.page, f], queryFn: () => api.get<Page<MovementOut>>("/stock/movements", { page: paging.page, page_size: paging.pageSize, ...f }) });
  const itemsQ = useItems();
  const items = useById(itemsQ.data);
  const whsQ = useWarehouses();
  const whs = useById(whsQ.data);
  const columns: Column<MovementOut>[] = [
    { key: "date", header: "Date", cell: (m) => formatDateTime(m.occurred_at), csv: (m) => m.occurred_at },
    { key: "type", header: "Type", cell: (m) => label(m.movement_type), csv: (m) => label(m.movement_type) },
    { key: "item", header: "Article", cell: (m) => items.get(m.item_id)?.name ?? "—", csv: (m) => items.get(m.item_id)?.name },
    { key: "wh", header: "Entrepôt", cell: (m) => whs.get(m.warehouse_id)?.name ?? "—", csv: (m) => whs.get(m.warehouse_id)?.name },
    { key: "qty", header: "Quantité", cell: (m) => <span className={toNumber(m.quantity) < 0 ? "text-danger" : "text-brand-green"}>{toNumber(m.quantity) > 0 ? "+" : ""}{formatQty(m.quantity, items.get(m.item_id)?.base_unit_code)}</span>, csv: (m) => m.quantity, align: "right" },
    { key: "cost", header: "Coût unitaire", cell: (m) => formatMoney(m.unit_cost, currency), csv: (m) => m.unit_cost, align: "right" },
    { key: "ref", header: "Référence", cell: (m) => (m.reference_type ? label(m.reference_type) : "—"), csv: (m) => m.reference_type },
    { key: "reason", header: "Motif", cell: (m) => m.reason ?? "—", csv: (m) => m.reason },
  ];
  return (
    <DataTable
      columns={columns}
      rows={q.data?.items}
      rowKey={(m) => m.id}
      isLoading={q.isLoading}
      error={q.error}
      onRetry={() => q.refetch()}
      exportName="mouvements-stock"
      pagination={q.data ? { page: paging.page, pageSize: paging.pageSize, total: q.data.total, onPageChange: paging.setPage } : undefined}
      toolbar={
        <>
          <div><label htmlFor="mv-item" className="mb-1 block text-xs text-slate-500">Article</label><Select id="mv-item" options={itemOptions(itemsQ.data)} placeholder="Tous" value={f.item_id} onChange={(e) => set("item_id", e.target.value)} className="w-52" /></div>
          <div><label htmlFor="mv-wh" className="mb-1 block text-xs text-slate-500">Entrepôt</label><Select id="mv-wh" options={namedOptions(whsQ.data)} placeholder="Tous" value={f.warehouse_id} onChange={(e) => set("warehouse_id", e.target.value)} className="w-44" /></div>
          <div><label htmlFor="mv-type" className="mb-1 block text-xs text-slate-500">Type</label><Select id="mv-type" options={enumOptions(ENUMS.movementType)} placeholder="Tous" value={f.movement_type} onChange={(e) => set("movement_type", e.target.value)} className="w-48" /></div>
          <div><label htmlFor="mv-from" className="mb-1 block text-xs text-slate-500">Du</label><Input id="mv-from" type="date" value={f.date_from} onChange={(e) => set("date_from", e.target.value)} className="w-40" /></div>
          <div><label htmlFor="mv-to" className="mb-1 block text-xs text-slate-500">Au</label><Input id="mv-to" type="date" value={f.date_to} onChange={(e) => set("date_to", e.target.value)} className="w-40" /></div>
        </>
      }
      empty={{ title: "Aucun mouvement", description: "Le journal des mouvements est alimenté par chaque réception, sortie, transfert, production et livraison." }}
    />
  );
}
