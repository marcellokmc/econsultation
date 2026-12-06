"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Input, Select, StatusBadge } from "@/components/ui";
import { DataTable, type Column } from "@/components/data/data-table";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useById, useItems, usePaging, useSuppliers } from "@/lib/hooks";
import type { LotOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatDate, formatMoney } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

export default function LotsPage() {
  const { can, currency } = useAuth();
  const paging = usePaging(50);
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const lots = useQuery({ queryKey: ["stock", "lots", paging.page, status, q], queryFn: () => api.get<Page<LotOut>>("/stock/lots", { page: paging.page, page_size: paging.pageSize, quality_status: status, q }) });
  const items = useById(useItems().data);
  const suppliers = useById(useSuppliers().data);
  const today = new Date().toISOString().slice(0, 10);
  const columns: Column<LotOut>[] = [
    { key: "lot", header: "Lot", cell: (l) => <span className="font-medium">{l.lot_number}</span>, csv: (l) => l.lot_number },
    { key: "item", header: "Article", cell: (l) => items.get(l.item_id)?.name ?? "—", csv: (l) => items.get(l.item_id)?.name },
    { key: "origin", header: "Origine", cell: (l) => label(l.origin), csv: (l) => l.origin },
    { key: "supplier", header: "Fournisseur", cell: (l) => (l.supplier_id ? (suppliers.get(l.supplier_id)?.name ?? "—") : "—") },
    { key: "received", header: "Entrée", cell: (l) => formatDate(l.received_at), csv: (l) => l.received_at },
    { key: "expiry", header: "Péremption", cell: (l) => <span className={l.expiry_date && l.expiry_date < today ? "font-medium text-danger" : ""}>{formatDate(l.expiry_date)}</span>, csv: (l) => l.expiry_date },
    { key: "cost", header: "Coût unitaire", cell: (l) => formatMoney(l.unit_cost, currency), csv: (l) => l.unit_cost, align: "right" },
    { key: "status", header: "Statut qualité", cell: (l) => <StatusBadge status={l.quality_status} />, csv: (l) => label(l.quality_status) },
    {
      key: "links",
      header: "Actions",
      cell: (l) => (
        <div className="flex flex-wrap gap-2 text-sm">
          {can("quality.read") && <Link className="text-brand-green hover:underline" href={`/quality/lots/${l.id}`}>Décision qualité</Link>}
          {can("traceability.read") && <Link className="text-brand-green hover:underline" href={`/traceability?lot=${l.id}`}>Traçabilité</Link>}
        </div>
      ),
    },
  ];
  return (
    <DataTable
      columns={columns}
      rows={lots.data?.items}
      rowKey={(l) => l.id}
      isLoading={lots.isLoading}
      error={lots.error}
      onRetry={() => lots.refetch()}
      exportName="lots"
      pagination={lots.data ? { page: paging.page, pageSize: paging.pageSize, total: lots.data.total, onPageChange: paging.setPage } : undefined}
      toolbar={
        <>
          <div><label htmlFor="lots-q" className="sr-only">Rechercher un lot</label><Input id="lots-q" placeholder="N° de lot" value={q} onChange={(e) => { setQ(e.target.value); paging.reset(); }} className="w-48" /></div>
          <div><label htmlFor="lots-status" className="sr-only">Statut qualité</label><Select id="lots-status" options={enumOptions(ENUMS.lotStatus)} placeholder="Tous les statuts" value={status} onChange={(e) => { setStatus(e.target.value); paging.reset(); }} className="w-48" /></div>
        </>
      }
      empty={{ title: "Aucun lot", description: "Les lots sont créés automatiquement par les réceptions, le stock initial et les déclarations de production." }}
    />
  );
}
