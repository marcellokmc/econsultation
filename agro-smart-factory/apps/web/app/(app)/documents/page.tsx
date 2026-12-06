"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Download, FilePlus2, Upload } from "lucide-react";
import { Button, Card, CardContent, CardHeader, ConfirmDialog, Input, Select, StatusBadge, Table, TBody, TD, TH, THead, TR, Checkbox, useToast } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { PageHeader, RequirePermission } from "@/components/layout/page-header";
import { UploadDialog } from "@/components/documents/upload-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useById, useCompanyUsers, usePaging } from "@/lib/hooks";
import type { AccessLog, DocumentItem, Page } from "@/lib/types";
import { formatDateTime, formatNumber } from "@/lib/format";
import { ENUMS, enumOptions, label, t } from "@/lib/i18n/fr";
import { cn, downloadBlob } from "@/lib/utils";

const formatSize = (b: number) => (b >= 1024 * 1024 ? `${formatNumber(b / 1024 / 1024, 1)} Mo` : `${formatNumber(b / 1024, 0)} Ko`);

function Documents() {
  const { can } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const writable = can("documents.write");
  const paging = usePaging(25);
  const [q, setQ] = useState("");
  const [docType, setDocType] = useState("");
  const [archived, setArchived] = useState(false);
  const list = useQuery({ queryKey: ["documents", paging.page, q, docType, archived], queryFn: () => api.get<Page<DocumentItem>>("/documents", { page: paging.page, page_size: paging.pageSize, q, doc_type: docType, include_archived: archived ? "true" : undefined }) });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const detail = useQuery({ queryKey: ["documents", "detail", selectedId], queryFn: () => api.get<DocumentItem>(`/documents/${selectedId}`), enabled: Boolean(selectedId) });
  const logs = useQuery({ queryKey: ["documents", "logs", selectedId], queryFn: () => api.get<AccessLog[]>(`/documents/${selectedId}/access-logs`), enabled: Boolean(selectedId) && writable });
  const users = useById(useCompanyUsers().data?.map((u) => ({ ...u, id: u.user_id })));
  const [dialog, setDialog] = useState<"create" | "version" | "archive" | null>(null);
  const [downloading, setDownloading] = useState<number | null>(null);
  const archive = useAction((id: string) => api.post<DocumentItem>(`/documents/${id}/archive`), { success: "Document archivé", invalidate: [["documents"]] });
  const doc = detail.data;
  const download = async (version: number, filename: string) => {
    if (!doc) return;
    setDownloading(version);
    try {
      downloadBlob(await api.blob(`/documents/${doc.id}/versions/${version}/download`), filename);
      qc.invalidateQueries({ queryKey: ["documents", "logs", doc.id] });
    } catch (e) {
      toast.error(e);
    } finally {
      setDownloading(null);
    }
  };
  return (
    <>
      <PageHeader title={t.nav.documents} description="Gestion documentaire versionnée : procédures, enregistrements, certificats." actions={writable && <Button onClick={() => setDialog("create")}><FilePlus2 className="h-4 w-4" aria-hidden /> Nouveau document</Button>} />
      <div className="grid gap-4 xl:grid-cols-5">
        <div className="xl:col-span-3">
          <DataTable
            columns={[
              { key: "c", header: "Code", cell: (d) => <span className="font-medium">{d.code}</span>, csv: (d) => d.code },
              { key: "t", header: "Titre", cell: (d) => d.title, csv: (d) => d.title },
              { key: "y", header: "Type", cell: (d) => label(d.doc_type), csv: (d) => label(d.doc_type) },
              { key: "v", header: "Version", cell: (d) => `v${d.current_version}`, align: "right", csv: (d) => d.current_version },
              { key: "s", header: "Statut", cell: (d) => <StatusBadge status={d.status} />, csv: (d) => label(d.status) },
            ]}
            rows={list.data?.items}
            rowKey={(d) => d.id}
            isLoading={list.isLoading}
            error={list.error}
            onRetry={() => list.refetch()}
            onRowClick={(d) => setSelectedId(d.id)}
            rowClassName={(d) => cn(selectedId === d.id && "bg-brand-green/5")}
            exportName="documents"
            pagination={list.data ? { page: paging.page, pageSize: paging.pageSize, total: list.data.total, onPageChange: paging.setPage } : undefined}
            toolbar={
              <>
                <div><label htmlFor="doc-q" className="sr-only">Rechercher</label><Input id="doc-q" placeholder="Code ou titre" value={q} onChange={(e) => { setQ(e.target.value); paging.reset(); }} className="w-48" /></div>
                <div><label htmlFor="doc-t" className="sr-only">Type</label><Select id="doc-t" value={docType} onChange={(e) => { setDocType(e.target.value); paging.reset(); }} options={enumOptions(ENUMS.docType)} placeholder="Tous les types" className="w-44" /></div>
                <Checkbox label="Inclure les archivés" checked={archived} onChange={(e) => { setArchived(e.target.checked); paging.reset(); }} />
              </>
            }
            empty={{ title: "Aucun document", description: "Téléversez vos procédures, instructions et certificats." }}
          />
        </div>
        <Card className="xl:col-span-2">
          <CardHeader
            title={doc ? `${doc.code} — ${doc.title}` : "Détail du document"}
            description={doc ? `${label(doc.doc_type)} · version courante v${doc.current_version}` : "Sélectionnez un document dans la liste."}
            actions={doc && writable && doc.status !== "archived" ? (
              <div className="flex gap-2">
                <Button size="sm" variant="outline" onClick={() => setDialog("version")}><Upload className="h-4 w-4" aria-hidden /> Nouvelle version</Button>
                <Button size="sm" variant="ghost" className="text-danger" onClick={() => setDialog("archive")}><Archive className="h-4 w-4" aria-hidden /> Archiver</Button>
              </div>
            ) : undefined}
          />
          {doc && (
            <CardContent className="space-y-4">
              {doc.description && <p className="text-sm text-slate-600">{doc.description}</p>}
              <div>
                <h3 className="mb-1 text-sm font-semibold">Versions</h3>
                <Table>
                  <THead><tr><TH>Version</TH><TH>Fichier</TH><TH>Déposé le</TH><TH className="text-right">Action</TH></tr></THead>
                  <TBody>
                    {[...doc.versions].sort((a, b) => b.version - a.version).map((v) => (
                      <TR key={v.id}>
                        <TD>v{v.version}</TD>
                        <TD><p className="max-w-[14rem] truncate" title={v.filename}>{v.filename}</p><p className="text-xs text-slate-500">{formatSize(v.size_bytes)}{v.change_notes ? ` · ${v.change_notes}` : ""}</p></TD>
                        <TD className="text-xs">{formatDateTime(v.uploaded_at)}</TD>
                        <TD className="text-right"><Button size="sm" variant="ghost" onClick={() => download(v.version, v.filename)} loading={downloading === v.version} aria-label={`Télécharger la version ${v.version}`}><Download className="h-4 w-4" aria-hidden /></Button></TD>
                      </TR>
                    ))}
                  </TBody>
                </Table>
              </div>
              {writable && (
                <div>
                  <h3 className="mb-1 text-sm font-semibold">Journal d&apos;accès</h3>
                  <ul className="max-h-48 divide-y divide-slate-100 overflow-y-auto text-xs">
                    {(logs.data ?? []).map((l) => <li key={l.id} className="flex justify-between py-1.5"><span>{users.get(l.user_id)?.full_name ?? "Utilisateur"} · {label(l.action)}</span><span className="text-slate-500">{formatDateTime(l.accessed_at)}</span></li>)}
                    {logs.data?.length === 0 && <li className="py-1.5 text-slate-500">Aucun accès enregistré.</li>}
                  </ul>
                </div>
              )}
            </CardContent>
          )}
        </Card>
      </div>
      <UploadDialog open={dialog === "create"} onOpenChange={(o) => setDialog(o ? "create" : null)} mode="create" title="Nouveau document"
        onSubmit={async (fd) => { const d = await api.upload<DocumentItem>("/documents", fd); toast.success("Document créé"); qc.invalidateQueries({ queryKey: ["documents"] }); setSelectedId(d.id); }} />
      <UploadDialog open={dialog === "version"} onOpenChange={(o) => setDialog(o ? "version" : null)} mode="version" title={`Nouvelle version — ${doc?.code ?? ""}`}
        onSubmit={async (fd) => { if (!doc) return; await api.upload<DocumentItem>(`/documents/${doc.id}/versions`, fd); toast.success("Nouvelle version enregistrée"); qc.invalidateQueries({ queryKey: ["documents"] }); }} />
      <ConfirmDialog open={dialog === "archive"} onOpenChange={(o) => !o && setDialog(null)} title={`Archiver ${doc?.code ?? ""}`} description="Le document restera consultable mais plus aucune version ne pourra être ajoutée." confirmLabel="Archiver" tone="danger" loading={archive.isPending}
        onConfirm={async () => { if (doc) { await archive.mutateAsync(doc.id); setDialog(null); } }} />
    </>
  );
}

export default function Page() {
  return (
    <RequirePermission anyOf={["documents.read"]}>
      <Documents />
    </RequirePermission>
  );
}
