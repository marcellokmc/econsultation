"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { namedOptions, useAction, useById, useWarehouses } from "@/lib/hooks";
import type { InventoryOut } from "@/lib/schemas";
import { formatDate, formatDateTime } from "@/lib/format";
import { label } from "@/lib/i18n/fr";

export default function InventoriesPage() {
  const { can } = useAuth();
  const router = useRouter();
  const q = useQuery({ queryKey: ["stock", "inventories"], queryFn: () => api.get<InventoryOut[]>("/stock/inventories") });
  const whsQ = useWarehouses();
  const whs = useById(whsQ.data);
  const [open, setOpen] = useState(false);
  const start = useAction((b: Record<string, unknown>) => api.post<InventoryOut>("/stock/inventories", b), { success: (r) => `Inventaire ${r.number} démarré`, invalidate: [["stock", "inventories"]], onSuccess: (r) => router.push(`/stock/inventories/${r.id}`) });
  const fields = useMemo<FieldDef[]>(() => [{ name: "warehouse_id", label: "Entrepôt", type: "select", required: true, options: namedOptions(whsQ.data), wide: true }, { name: "notes", label: "Notes", type: "textarea" }], [whsQ.data]);
  const btn = can("stock.write") ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" aria-hidden /> Démarrer un inventaire</Button> : null;
  return (
    <>
      <DataTable
        columns={[
          { key: "number", header: "N°", cell: (i) => <span className="font-medium">{i.number}</span>, csv: (i) => i.number },
          { key: "wh", header: "Entrepôt", cell: (i) => whs.get(i.warehouse_id)?.name ?? "—", csv: (i) => whs.get(i.warehouse_id)?.name },
          { key: "created", header: "Démarré le", cell: (i) => formatDateTime(i.created_at), csv: (i) => i.created_at },
          { key: "lines", header: "Lignes", cell: (i) => `${i.lines.filter((l) => l.counted_quantity !== null).length} / ${i.lines.length} comptées`, csv: (i) => i.lines.length },
          { key: "status", header: "Statut", cell: (i) => <StatusBadge status={i.status} />, csv: (i) => label(i.status) },
          { key: "validated", header: "Validé le", cell: (i) => formatDate(i.validated_at), csv: (i) => i.validated_at },
        ]}
        rows={q.data}
        rowKey={(i) => i.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        onRowClick={(i) => router.push(`/stock/inventories/${i.id}`)}
        exportName="inventaires"
        toolbar={btn}
        empty={{ title: "Aucun inventaire", description: "Un inventaire fige le stock théorique d'un entrepôt ; saisissez ensuite les quantités comptées puis validez les écarts.", action: btn }}
      />
      <FormDialog open={open} onOpenChange={setOpen} title="Démarrer un inventaire" fields={fields} submitLabel="Démarrer"
        onSubmit={async (v) => {
          const r = reader(v);
          await start.mutateAsync({ warehouse_id: r.str("warehouse_id"), notes: r.opt("notes") });
        }} />
    </>
  );
}
