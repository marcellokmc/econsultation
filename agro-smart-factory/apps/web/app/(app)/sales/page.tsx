"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, Input, Select, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { PageHeader } from "@/components/layout/page-header";
import { SalesOrderDialog } from "@/components/sales-order-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useById, useCustomers, usePaging } from "@/lib/hooks";
import type { SalesOrderOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatDate, formatMoney } from "@/lib/format";
import { ENUMS, enumOptions, label, t } from "@/lib/i18n/fr";

export default function SalesOrdersPage() {
  const { can, currency } = useAuth();
  const router = useRouter();
  const paging = usePaging(25);
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const list = useQuery({ queryKey: ["sales", "orders", paging.page, status, q], queryFn: () => api.get<Page<SalesOrderOut>>("/sales/orders", { page: paging.page, page_size: paging.pageSize, status, q }) });
  const customers = useById(useCustomers().data);
  const [open, setOpen] = useState(false);
  const btn = can("sales.write") ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" aria-hidden /> Nouvelle commande</Button> : null;
  return (
    <>
      <PageHeader title={t.nav.sales} description="Commandes clients, livraisons par lot, facturation et encaissements." actions={btn} />
      <DataTable
        columns={[
          { key: "number", header: "N°", cell: (o) => <span className="font-medium">{o.number}</span>, csv: (o) => o.number },
          { key: "customer", header: "Client", cell: (o) => customers.get(o.customer_id)?.name ?? "—", csv: (o) => customers.get(o.customer_id)?.name },
          { key: "date", header: "Date", cell: (o) => formatDate(o.order_date), csv: (o) => o.order_date },
          { key: "req", header: "Livraison souhaitée", cell: (o) => formatDate(o.requested_date), csv: (o) => o.requested_date },
          { key: "total", header: "Montant HT", cell: (o) => formatMoney(o.total_amount, currency), align: "right", csv: (o) => o.total_amount },
          { key: "status", header: "Statut", cell: (o) => <StatusBadge status={o.status} />, csv: (o) => label(o.status) },
        ]}
        rows={list.data?.items}
        rowKey={(o) => o.id}
        isLoading={list.isLoading}
        error={list.error}
        onRetry={() => list.refetch()}
        onRowClick={(o) => router.push(`/sales/orders/${o.id}`)}
        exportName="commandes-clients"
        pagination={list.data ? { page: paging.page, pageSize: paging.pageSize, total: list.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={
          <>
            <div><label htmlFor="so-q" className="sr-only">Rechercher</label><Input id="so-q" placeholder="N° de commande" value={q} onChange={(e) => { setQ(e.target.value); paging.reset(); }} className="w-44" /></div>
            <div><label htmlFor="so-st" className="sr-only">Statut</label><Select id="so-st" options={enumOptions(ENUMS.salesStatus)} placeholder="Tous les statuts" value={status} onChange={(e) => { setStatus(e.target.value); paging.reset(); }} className="w-52" /></div>
          </>
        }
        empty={{ title: "Aucune commande", description: "Créez une commande, confirmez-la, puis livrez-la depuis un entrepôt.", action: btn }}
      />
      <SalesOrderDialog open={open} onOpenChange={setOpen} onCreated={(o) => router.push(`/sales/orders/${o.id}`)} />
    </>
  );
}
