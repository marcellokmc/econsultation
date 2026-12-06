"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, Select } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { itemOptions, namedOptions, useAction, useById, useCustomers, useItems } from "@/lib/hooks";
import type { PriceOut } from "@/lib/schemas";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/utils";

export default function PricesPage() {
  const { can, currency } = useAuth();
  const [itemId, setItemId] = useState("");
  const q = useQuery({ queryKey: ["sales", "prices", itemId], queryFn: () => api.get<PriceOut[]>("/sales/prices", { item_id: itemId }) });
  const itemsQ = useItems();
  const items = useById(itemsQ.data);
  const customersQ = useCustomers();
  const customers = useById(customersQ.data);
  const [open, setOpen] = useState(false);
  const create = useAction((b: Record<string, unknown>) => api.post("/sales/prices", b), { success: "Tarif enregistré", invalidate: [["sales", "prices"]] });
  const fields = useMemo<FieldDef[]>(
    () => [
      { name: "item_id", label: "Produit", type: "select", required: true, options: itemOptions(itemsQ.data), wide: true },
      { name: "customer_id", label: "Client (vide = tarif général)", type: "select", options: namedOptions(customersQ.data), wide: true },
      { name: "unit_price", label: "Prix unitaire HT", type: "number", required: true, min: 0 },
      { name: "valid_from", label: "Valable du", type: "date", required: true },
      { name: "valid_to", label: "Valable jusqu'au", type: "date" },
    ],
    [itemsQ.data, customersQ.data],
  );
  const btn = can("sales.write") ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" aria-hidden /> Nouveau tarif</Button> : null;
  return (
    <>
      <DataTable
        columns={[
          { key: "item", header: "Produit", cell: (p) => items.get(p.item_id)?.name ?? "—", csv: (p) => items.get(p.item_id)?.name },
          { key: "cust", header: "Client", cell: (p) => (p.customer_id ? (customers.get(p.customer_id)?.name ?? "—") : "Tarif général"), csv: (p) => (p.customer_id ? customers.get(p.customer_id)?.name : "Général") },
          { key: "price", header: "Prix HT", cell: (p) => <span className="font-medium">{formatMoney(p.unit_price, currency)}</span>, align: "right", csv: (p) => p.unit_price },
          { key: "from", header: "Du", cell: (p) => formatDate(p.valid_from), csv: (p) => p.valid_from },
          { key: "to", header: "Au", cell: (p) => formatDate(p.valid_to), csv: (p) => p.valid_to },
        ]}
        rows={q.data}
        rowKey={(p) => p.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        exportName="tarifs"
        toolbar={<>{btn}<div><label htmlFor="pr-item" className="sr-only">Produit</label><Select id="pr-item" options={itemOptions(itemsQ.data)} placeholder="Tous les produits" value={itemId} onChange={(e) => setItemId(e.target.value)} className="w-64" /></div></>}
        empty={{ title: "Aucun tarif", description: "Sans tarif, le prix de vente de l'article est utilisé.", action: btn }}
      />
      <FormDialog open={open} onOpenChange={setOpen} title="Nouveau tarif" fields={fields} initial={{ valid_from: todayIso() }}
        onSubmit={async (v) => { const r = reader(v); await create.mutateAsync({ item_id: r.str("item_id"), customer_id: r.opt("customer_id"), unit_price: r.num("unit_price"), valid_from: r.str("valid_from"), valid_to: r.opt("valid_to") }); }} />
    </>
  );
}
