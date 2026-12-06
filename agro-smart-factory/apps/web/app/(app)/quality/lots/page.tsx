"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Input, Select, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { api } from "@/lib/api";
import { useById, useItems, usePaging } from "@/lib/hooks";
import type { LotOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatDate } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

export default function LotDecisionList() {
  const router = useRouter();
  const paging = usePaging(50);
  const [status, setStatus] = useState("quarantine");
  const [q, setQ] = useState("");
  const lots = useQuery({ queryKey: ["stock", "lots", "quality", paging.page, status, q], queryFn: () => api.get<Page<LotOut>>("/stock/lots", { page: paging.page, page_size: paging.pageSize, quality_status: status, q }) });
  const items = useById(useItems().data);
  return (
    <DataTable
      columns={[
        { key: "lot", header: "Lot", cell: (l) => <span className="font-medium">{l.lot_number}</span>, csv: (l) => l.lot_number },
        { key: "item", header: "Article", cell: (l) => items.get(l.item_id)?.name ?? "—", csv: (l) => items.get(l.item_id)?.name },
        { key: "origin", header: "Origine", cell: (l) => label(l.origin), csv: (l) => l.origin },
        { key: "date", header: "Entrée", cell: (l) => formatDate(l.received_at), csv: (l) => l.received_at },
        { key: "exp", header: "Péremption", cell: (l) => formatDate(l.expiry_date), csv: (l) => l.expiry_date },
        { key: "status", header: "Statut", cell: (l) => <StatusBadge status={l.quality_status} />, csv: (l) => label(l.quality_status) },
      ]}
      rows={lots.data?.items}
      rowKey={(l) => l.id}
      isLoading={lots.isLoading}
      error={lots.error}
      onRetry={() => lots.refetch()}
      onRowClick={(l) => router.push(`/quality/lots/${l.id}`)}
      exportName="lots-decision"
      pagination={lots.data ? { page: paging.page, pageSize: paging.pageSize, total: lots.data.total, onPageChange: paging.setPage } : undefined}
      toolbar={
        <>
          <div><label htmlFor="ld-st" className="sr-only">Statut</label><Select id="ld-st" options={enumOptions(ENUMS.lotStatus)} placeholder="Tous les statuts" value={status} onChange={(e) => { setStatus(e.target.value); paging.reset(); }} className="w-48" /></div>
          <div><label htmlFor="ld-q" className="sr-only">N° lot</label><Input id="ld-q" placeholder="N° de lot" value={q} onChange={(e) => { setQ(e.target.value); paging.reset(); }} className="w-44" /></div>
        </>
      }
      empty={{ title: status === "quarantine" ? "Aucun lot en quarantaine" : "Aucun lot", description: "Les lots en quarantaine attendent une décision du responsable qualité." }}
    />
  );
}
