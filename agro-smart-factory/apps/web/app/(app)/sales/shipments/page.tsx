"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useById, useCustomers, useItems, usePaging, useWarehouses } from "@/lib/hooks";
import type { InvoiceOut, ShipmentOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatDateTime, formatQty } from "@/lib/format";

export default function ShipmentsPage() {
  const { can } = useAuth();
  const paging = usePaging(25);
  const q = useQuery({ queryKey: ["sales", "shipments", paging.page], queryFn: () => api.get<Page<ShipmentOut>>("/sales/shipments", { page: paging.page, page_size: paging.pageSize }) });
  const customers = useById(useCustomers().data);
  const items = useById(useItems().data);
  const whs = useById(useWarehouses().data);
  const [invoicing, setInvoicing] = useState<ShipmentOut | null>(null);
  const invoice = useAction(({ id, due_days }: { id: string; due_days: number }) => api.post<InvoiceOut>(`/sales/shipments/${id}/invoice`, { due_days }), { success: (i) => `Facture ${i.number} émise`, invalidate: [["sales"]] });
  return (
    <>
      <DataTable
        columns={[
          { key: "number", header: "N°", cell: (s) => <span className="font-medium">{s.number}</span>, csv: (s) => s.number },
          { key: "date", header: "Date", cell: (s) => formatDateTime(s.shipped_at), csv: (s) => s.shipped_at },
          { key: "cust", header: "Client", cell: (s) => customers.get(s.customer_id)?.name ?? "—", csv: (s) => customers.get(s.customer_id)?.name },
          { key: "wh", header: "Entrepôt", cell: (s) => whs.get(s.warehouse_id)?.name ?? "—" },
          { key: "lines", header: "Contenu", cell: (s) => <ul className="text-xs">{s.lines.map((l) => <li key={l.id}>{items.get(l.item_id)?.name ?? "—"} : {formatQty(l.quantity, items.get(l.item_id)?.base_unit_code)}</li>)}</ul> },
          { key: "carrier", header: "Transport", cell: (s) => [s.carrier, s.vehicle].filter(Boolean).join(" · ") || "—", csv: (s) => s.carrier },
          { key: "a", header: "Actions", cell: (s) => can("invoices.write") && <Button size="sm" variant="ghost" onClick={() => setInvoicing(s)}>Facturer</Button> },
        ]}
        rows={q.data?.items}
        rowKey={(s) => s.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        exportName="livraisons"
        pagination={q.data ? { page: paging.page, pageSize: paging.pageSize, total: q.data.total, onPageChange: paging.setPage } : undefined}
        empty={{ title: "Aucune livraison", description: "Les livraisons se créent depuis une commande confirmée." }}
      />
      <FormDialog open={Boolean(invoicing)} onOpenChange={(o) => !o && setInvoicing(null)} title={`Facturer la livraison ${invoicing?.number ?? ""}`} submitLabel="Émettre la facture" initial={{ due_days: "30" }}
        fields={[{ name: "due_days", label: "Échéance (jours)", type: "integer", required: true, min: 0, wide: true }]}
        onSubmit={async (v) => { if (invoicing) await invoice.mutateAsync({ id: invoicing.id, due_days: parseInt(String(v.due_days), 10) }); }} />
    </>
  );
}
