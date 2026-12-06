"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, Select, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useById, useCustomers, usePaging } from "@/lib/hooks";
import type { InvoiceOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatDate, formatMoney, toNumber } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

export default function InvoicesPage() {
  const { can, currency } = useAuth();
  const paging = usePaging(25);
  const [status, setStatus] = useState("");
  const q = useQuery({ queryKey: ["sales", "invoices", paging.page, status], queryFn: () => api.get<Page<InvoiceOut>>("/sales/invoices", { page: paging.page, page_size: paging.pageSize, status }) });
  const customers = useById(useCustomers().data);
  const [paying, setPaying] = useState<InvoiceOut | null>(null);
  const pay = useAction(({ id, amount }: { id: string; amount: string }) => api.post<InvoiceOut>(`/sales/invoices/${id}/payments`, { amount }), { success: "Paiement enregistré", invalidate: [["sales"]] });
  const due = (i: InvoiceOut) => toNumber(i.total_incl_tax) - toNumber(i.paid_amount);
  const today = new Date().toISOString().slice(0, 10);
  return (
    <>
      <DataTable
        columns={[
          { key: "number", header: "N°", cell: (i) => <span className="font-medium">{i.number}</span>, csv: (i) => i.number },
          { key: "cust", header: "Client", cell: (i) => customers.get(i.customer_id)?.name ?? "—", csv: (i) => customers.get(i.customer_id)?.name },
          { key: "date", header: "Émise le", cell: (i) => formatDate(i.issue_date), csv: (i) => i.issue_date },
          { key: "due", header: "Échéance", cell: (i) => <span className={i.due_date && i.due_date < today && due(i) > 0 ? "font-medium text-danger" : ""}>{formatDate(i.due_date)}</span>, csv: (i) => i.due_date },
          { key: "ht", header: "Total HT", cell: (i) => formatMoney(i.total_excl_tax, currency), align: "right", csv: (i) => i.total_excl_tax },
          { key: "ttc", header: "Total TTC", cell: (i) => formatMoney(i.total_incl_tax, currency), align: "right", csv: (i) => i.total_incl_tax },
          { key: "paid", header: "Payé", cell: (i) => formatMoney(i.paid_amount, currency), align: "right", csv: (i) => i.paid_amount },
          { key: "rest", header: "Reste dû", cell: (i) => <span className="font-medium">{formatMoney(due(i), currency)}</span>, align: "right", csv: (i) => due(i) },
          { key: "status", header: "Statut", cell: (i) => <StatusBadge status={i.status} />, csv: (i) => label(i.status) },
          { key: "a", header: "Actions", cell: (i) => can("invoices.write") && due(i) > 0 && i.status !== "cancelled" && <Button size="sm" variant="ghost" onClick={() => setPaying(i)}>Encaisser</Button> },
        ]}
        rows={q.data?.items}
        rowKey={(i) => i.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        exportName="factures"
        pagination={q.data ? { page: paging.page, pageSize: paging.pageSize, total: q.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={<div><label htmlFor="inv-st" className="sr-only">Statut</label><Select id="inv-st" options={enumOptions(ENUMS.invoiceStatus)} placeholder="Tous les statuts" value={status} onChange={(e) => { setStatus(e.target.value); paging.reset(); }} className="w-52" /></div>}
        empty={{ title: "Aucune facture", description: "Les factures sont émises à partir des livraisons." }}
      />
      <FormDialog open={Boolean(paying)} onOpenChange={(o) => !o && setPaying(null)} title={`Encaissement — ${paying?.number ?? ""}`} description={paying ? `Reste dû : ${formatMoney(due(paying), currency)}` : undefined} submitLabel="Enregistrer le paiement" initial={paying ? { amount: String(due(paying)) } : undefined}
        fields={[{ name: "amount", label: "Montant", type: "number", required: true, positive: true, wide: true }]}
        onSubmit={async (v) => { if (paying) await pay.mutateAsync({ id: paying.id, amount: reader(v).num("amount") ?? "0" }); }} />
    </>
  );
}
