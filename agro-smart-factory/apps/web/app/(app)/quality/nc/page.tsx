"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, Select, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { itemOptions, namedOptions, useAction, usePaging, useItems, useSuppliers } from "@/lib/hooks";
import type { NCOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatDateTime } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

export default function NcListPage() {
  const { can } = useAuth();
  const router = useRouter();
  const paging = usePaging(25);
  const [status, setStatus] = useState("");
  const [severity, setSeverity] = useState("");
  const q = useQuery({ queryKey: ["quality", "nc", paging.page, status, severity], queryFn: () => api.get<Page<NCOut>>("/quality/non-conformities", { page: paging.page, page_size: paging.pageSize, status, severity }) });
  const items = useItems();
  const suppliers = useSuppliers();
  const [open, setOpen] = useState(false);
  const create = useAction((b: Record<string, unknown>) => api.post<NCOut>("/quality/non-conformities", b), { success: (n) => `Non-conformité ${n.number} ouverte`, invalidate: [["quality", "nc"]], onSuccess: (n) => router.push(`/quality/nc/${n.id}`) });
  const fields = useMemo<FieldDef[]>(
    () => [
      { name: "title", label: "Titre", required: true, wide: true },
      { name: "severity", label: "Gravité", type: "select", required: true, options: enumOptions(ENUMS.severity) },
      { name: "source", label: "Origine", type: "select", required: true, options: enumOptions(ENUMS.ncSource) },
      { name: "item_id", label: "Article", type: "select", options: itemOptions(items.data) },
      { name: "supplier_id", label: "Fournisseur", type: "select", options: namedOptions(suppliers.data) },
      { name: "description", label: "Description", type: "textarea" },
    ],
    [items.data, suppliers.data],
  );
  const btn = can("quality.write") ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" aria-hidden /> Nouvelle non-conformité</Button> : null;
  return (
    <>
      <DataTable
        columns={[
          { key: "number", header: "N°", cell: (n) => <span className="font-medium">{n.number}</span>, csv: (n) => n.number },
          { key: "title", header: "Titre", cell: (n) => n.title, csv: (n) => n.title },
          { key: "source", header: "Origine", cell: (n) => label(n.source), csv: (n) => label(n.source) },
          { key: "severity", header: "Gravité", cell: (n) => <StatusBadge status={n.severity} />, csv: (n) => label(n.severity) },
          { key: "date", header: "Détectée le", cell: (n) => formatDateTime(n.detected_at), csv: (n) => n.detected_at },
          { key: "actions", header: "Actions CAPA", cell: (n) => `${n.actions.filter((a) => ["done", "verified"].includes(a.status)).length} / ${n.actions.length}`, align: "right" },
          { key: "status", header: "Statut", cell: (n) => <StatusBadge status={n.status} />, csv: (n) => label(n.status) },
        ]}
        rows={q.data?.items}
        rowKey={(n) => n.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        onRowClick={(n) => router.push(`/quality/nc/${n.id}`)}
        exportName="non-conformites"
        pagination={q.data ? { page: paging.page, pageSize: paging.pageSize, total: q.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={
          <>
            {btn}
            <div><label htmlFor="nc-st" className="sr-only">Statut</label><Select id="nc-st" options={enumOptions(ENUMS.ncStatus)} placeholder="Tous les statuts" value={status} onChange={(e) => { setStatus(e.target.value); paging.reset(); }} className="w-48" /></div>
            <div><label htmlFor="nc-sev" className="sr-only">Gravité</label><Select id="nc-sev" options={enumOptions(ENUMS.severity)} placeholder="Toutes gravités" value={severity} onChange={(e) => { setSeverity(e.target.value); paging.reset(); }} className="w-44" /></div>
          </>
        }
        empty={{ title: "Aucune non-conformité", description: "Les NC sont ouvertes manuellement ou automatiquement (contrôle non conforme, mesure HACCP hors limites).", action: btn }}
      />
      <FormDialog open={open} onOpenChange={setOpen} title="Nouvelle non-conformité" fields={fields} initial={{ severity: "minor", source: "internal" }}
        onSubmit={async (v) => {
          const r = reader(v);
          await create.mutateAsync({ title: r.str("title"), severity: r.str("severity"), source: r.str("source"), item_id: r.opt("item_id"), supplier_id: r.opt("supplier_id"), description: r.opt("description") });
        }} />
    </>
  );
}
