"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, Dialog, Table, TBody, TD, TH, THead, TR, StatusBadge } from "@/components/ui";
import { DataTable, type Column } from "@/components/data/data-table";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useById, useItems, usePaging, useSuppliers, useWarehouses } from "@/lib/hooks";
import type { ReceiptOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatDate, formatDateTime, formatMoney, formatQty, toNumber } from "@/lib/format";

export default function ReceiptsPage() {
  const { can, currency } = useAuth();
  const paging = usePaging(25);
  const q = useQuery({ queryKey: ["stock", "receipts", paging.page], queryFn: () => api.get<Page<ReceiptOut>>("/stock/receipts", { page: paging.page, page_size: paging.pageSize }) });
  const suppliers = useById(useSuppliers().data);
  const whs = useById(useWarehouses().data);
  const items = useById(useItems().data);
  const [detail, setDetail] = useState<ReceiptOut | null>(null);
  const total = (r: ReceiptOut) => r.lines.reduce((s, l) => s + toNumber(l.quantity_base) * toNumber(l.unit_cost), 0);
  const columns: Column<ReceiptOut>[] = [
    { key: "number", header: "N°", cell: (r) => <span className="font-medium">{r.number}</span>, csv: (r) => r.number },
    { key: "date", header: "Date", cell: (r) => formatDateTime(r.received_at), csv: (r) => r.received_at },
    { key: "supplier", header: "Fournisseur", cell: (r) => suppliers.get(r.supplier_id)?.name ?? "—", csv: (r) => suppliers.get(r.supplier_id)?.name },
    { key: "wh", header: "Entrepôt", cell: (r) => whs.get(r.warehouse_id)?.name ?? "—", csv: (r) => whs.get(r.warehouse_id)?.name },
    { key: "bl", header: "Bon de livraison", cell: (r) => r.delivery_note_ref ?? "—", csv: (r) => r.delivery_note_ref },
    { key: "lines", header: "Lignes", cell: (r) => r.lines.length, align: "right", csv: (r) => r.lines.length },
    { key: "value", header: "Valeur", cell: (r) => formatMoney(total(r), currency), align: "right", csv: (r) => total(r) },
  ];
  return (
    <>
      <DataTable columns={columns} rows={q.data?.items} rowKey={(r) => r.id} isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()} exportName="receptions" onRowClick={setDetail}
        pagination={q.data ? { page: paging.page, pageSize: paging.pageSize, total: q.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={can("stock.write") && <Link href="/stock/receipts/new"><Button><Plus className="h-4 w-4" aria-hidden /> Nouvelle réception</Button></Link>}
        empty={{ title: "Aucune réception", description: "Enregistrez les livraisons de vos fournisseurs : chaque ligne crée un lot traçable.", action: can("stock.write") ? <Link href="/stock/receipts/new"><Button>Nouvelle réception</Button></Link> : undefined }} />
      <Dialog open={Boolean(detail)} onOpenChange={(o) => !o && setDetail(null)} title={`Réception ${detail?.number ?? ""}`} size="lg">
        {detail && (
          <Table>
            <THead><tr><TH>Article</TH><TH>Lot</TH><TH className="text-right">Quantité</TH><TH className="text-right">Coût unit.</TH><TH>Péremption</TH><TH>Statut</TH></tr></THead>
            <TBody>
              {detail.lines.map((l) => (
                <TR key={l.id}>
                  <TD>{items.get(l.item_id)?.name ?? "—"}</TD>
                  <TD>{l.lot.lot_number}</TD>
                  <TD className="text-right">{formatQty(l.quantity_base, items.get(l.item_id)?.base_unit_code)}</TD>
                  <TD className="text-right">{formatMoney(l.unit_cost, currency)}</TD>
                  <TD>{formatDate(l.lot.expiry_date)}</TD>
                  <TD><StatusBadge status={l.lot.quality_status} /></TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </Dialog>
    </>
  );
}
