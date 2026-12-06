"use client";

/** Paginated CRUD page for suppliers and customers (same shape: code, name, contact...). */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, ConfirmDialog, Input } from "@/components/ui";
import { DataTable, type Column } from "./data-table";
import { FormDialog, type FieldDef, type FormValues } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, usePaging } from "@/lib/hooks";
import type { Page } from "@/lib/types";

export interface PartnerPageProps<T extends { id: string; name: string }> {
  endpoint: string;
  queryKey: string[];
  columns: Column<T>[];
  fields: FieldDef[];
  toBody: (v: FormValues) => unknown;
  writePermission: string;
  noun: string;
  createLabel: string;
  emptyDescription: string;
  exportName: string;
  initial?: Record<string, unknown>;
}

export function PartnerPage<T extends { id: string; name: string }>(p: PartnerPageProps<T>) {
  const { can } = useAuth();
  const paging = usePaging(25);
  const [q, setQ] = useState("");
  const list = useQuery({ queryKey: [...p.queryKey, paging.page, q], queryFn: () => api.get<Page<T>>(p.endpoint, { page: paging.page, page_size: paging.pageSize, q }) });
  const [editing, setEditing] = useState<T | null>(null);
  const [open, setOpen] = useState(false);
  const [deleting, setDeleting] = useState<T | null>(null);
  const save = useAction(({ id, body }: { id?: string; body: unknown }) => (id ? api.put(`${p.endpoint}/${id}`, body) : api.post(p.endpoint, body)), { success: `${p.noun} enregistré`, invalidate: [p.queryKey] });
  const del = useAction((id: string) => api.del(`${p.endpoint}/${id}`), { success: `${p.noun} supprimé`, invalidate: [p.queryKey] });
  const writable = can(p.writePermission);
  const btn = writable ? <Button onClick={() => { setEditing(null); setOpen(true); }}><Plus className="h-4 w-4" aria-hidden /> {p.createLabel}</Button> : null;
  const columns: Column<T>[] = writable
    ? [...p.columns, { key: "_a", header: "Actions", cell: (r) => <div className="flex gap-1"><Button size="sm" variant="ghost" onClick={() => { setEditing(r); setOpen(true); }}>Modifier</Button><Button size="sm" variant="ghost" className="text-danger" onClick={() => setDeleting(r)}>Supprimer</Button></div> }]
    : p.columns;
  return (
    <>
      <DataTable columns={columns} rows={list.data?.items} rowKey={(r) => r.id} isLoading={list.isLoading} error={list.error} onRetry={() => list.refetch()} exportName={p.exportName}
        pagination={list.data ? { page: paging.page, pageSize: paging.pageSize, total: list.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={<>{btn}<div><label htmlFor={`${p.exportName}-q`} className="sr-only">Rechercher</label><Input id={`${p.exportName}-q`} placeholder="Code, nom…" value={q} onChange={(e) => { setQ(e.target.value); paging.reset(); }} className="w-56" /></div></>}
        empty={{ title: `Aucun ${p.noun.toLowerCase()}`, description: p.emptyDescription, action: btn }} />
      <FormDialog open={open} onOpenChange={setOpen} title={editing ? `Modifier ${editing.name}` : p.createLabel} fields={p.fields} size="lg" initial={(editing as unknown as Record<string, unknown>) ?? p.initial}
        onSubmit={async (v) => { await save.mutateAsync({ id: editing?.id, body: p.toBody(v) }); }} />
      <ConfirmDialog open={Boolean(deleting)} onOpenChange={(o) => !o && setDeleting(null)} title={`Supprimer ${deleting?.name ?? ""}`} description="La fiche sera archivée ; l'historique est conservé." tone="danger" confirmLabel="Supprimer" loading={del.isPending}
        onConfirm={async () => { if (deleting) { await del.mutateAsync(deleting.id); setDeleting(null); } }} />
    </>
  );
}
