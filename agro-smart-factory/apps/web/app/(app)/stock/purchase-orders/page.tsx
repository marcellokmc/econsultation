"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, ConfirmDialog, Select, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { PurchaseOrderDialog } from "@/components/stock/po-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useById, useItems, usePaging, useSuppliers } from "@/lib/hooks";
import type { PurchaseOrderOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatDate, formatMoney, formatQty } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

export default function PurchaseOrdersPage() {
  const { can, currency } = useAuth();
  const paging = usePaging(25);
  const [status, setStatus] = useState("");
  const q = useQuery({ queryKey: ["stock", "purchase-orders", paging.page, status], queryFn: () => api.get<Page<PurchaseOrderOut>>("/stock/purchase-orders", { page: paging.page, page_size: paging.pageSize, status }) });
  const suppliers = useById(useSuppliers().data);
  const items = useById(useItems().data);
  const [open, setOpen] = useState(false);
  const [confirm, setConfirm] = useState<{ po: PurchaseOrderOut; action: "send" | "cancel" } | null>(null);
  const act = useAction(({ id, action }: { id: string; action: "send" | "cancel" }) => api.post(`/stock/purchase-orders/${id}/${action}`), { success: "Commande mise à jour", invalidate: [["stock", "purchase-orders"]] });
  const writable = can("purchasing.write");
  const btn = writable ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" aria-hidden /> Nouvelle commande</Button> : null;
  return (
    <>
      <DataTable
        columns={[
          { key: "number", header: "N°", cell: (p) => <span className="font-medium">{p.number}</span>, csv: (p) => p.number },
          { key: "supplier", header: "Fournisseur", cell: (p) => suppliers.get(p.supplier_id)?.name ?? "—", csv: (p) => suppliers.get(p.supplier_id)?.name },
          { key: "date", header: "Date", cell: (p) => formatDate(p.order_date), csv: (p) => p.order_date },
          { key: "exp", header: "Livraison prévue", cell: (p) => formatDate(p.expected_date), csv: (p) => p.expected_date },
          { key: "lines", header: "Lignes", cell: (p) => <ul className="text-xs">{p.lines.map((l) => <li key={l.id}>{items.get(l.item_id)?.name ?? "—"} : {formatQty(l.received_quantity)} / {formatQty(l.quantity, items.get(l.item_id)?.base_unit_code)}</li>)}</ul> },
          { key: "total", header: "Montant", cell: (p) => formatMoney(p.total_amount, currency), align: "right", csv: (p) => p.total_amount },
          { key: "status", header: "Statut", cell: (p) => <StatusBadge status={p.status} />, csv: (p) => label(p.status) },
          {
            key: "actions",
            header: "Actions",
            cell: (p) =>
              writable && (
                <div className="flex gap-1">
                  {p.status === "draft" && <Button size="sm" variant="ghost" onClick={() => setConfirm({ po: p, action: "send" })}>Envoyer</Button>}
                  {["draft", "sent"].includes(p.status) && <Button size="sm" variant="ghost" className="text-danger" onClick={() => setConfirm({ po: p, action: "cancel" })}>Annuler</Button>}
                </div>
              ),
          },
        ]}
        rows={q.data?.items}
        rowKey={(p) => p.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        exportName="commandes-fournisseurs"
        pagination={q.data ? { page: paging.page, pageSize: paging.pageSize, total: q.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={<>{btn}<div><label htmlFor="po-status" className="sr-only">Statut</label><Select id="po-status" options={enumOptions(ENUMS.poStatus)} placeholder="Tous les statuts" value={status} onChange={(e) => { setStatus(e.target.value); paging.reset(); }} className="w-48" /></div></>}
        empty={{ title: "Aucune commande fournisseur", description: "Les réceptions peuvent ensuite être rattachées aux commandes.", action: btn }}
      />
      <PurchaseOrderDialog open={open} onOpenChange={setOpen} />
      <ConfirmDialog open={Boolean(confirm)} onOpenChange={(o) => !o && setConfirm(null)} title={confirm?.action === "send" ? `Envoyer la commande ${confirm.po.number}` : `Annuler la commande ${confirm?.po.number ?? ""}`} tone={confirm?.action === "cancel" ? "danger" : "primary"} loading={act.isPending}
        description={confirm?.action === "send" ? "La commande passe au statut « Envoyée » et ne peut plus être modifiée." : "La commande sera annulée."}
        onConfirm={async () => {
          if (!confirm) return;
          await act.mutateAsync({ id: confirm.po.id, action: confirm.action });
          setConfirm(null);
        }} />
    </>
  );
}
