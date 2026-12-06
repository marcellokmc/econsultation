"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { DataTable } from "@/components/data/data-table";
import { RequirePermission } from "@/components/layout/page-header";
import { Input } from "@/components/ui";
import { api } from "@/lib/api";
import { usePaging } from "@/lib/hooks";
import type { AuditLogOut } from "@/lib/schemas";
import type { Page as P } from "@/lib/types";
import { formatDateTime } from "@/lib/format";

function AuditPage() {
  const paging = usePaging(50);
  const [action, setAction] = useState("");
  const q = useQuery({ queryKey: ["company", "audit", paging.page, action], queryFn: () => api.get<P<AuditLogOut>>("/company/audit-logs", { page: paging.page, page_size: paging.pageSize, action }) });
  return (
    <DataTable
      columns={[
        { key: "date", header: "Date", cell: (a) => formatDateTime(a.created_at), csv: (a) => a.created_at },
        { key: "action", header: "Action", cell: (a) => <code className="text-xs">{a.action}</code>, csv: (a) => a.action },
        { key: "entity", header: "Objet", cell: (a) => a.entity_type ?? "—", csv: (a) => a.entity_type },
        { key: "details", header: "Détails", cell: (a) => <span className="line-clamp-2 max-w-md text-xs text-slate-600">{JSON.stringify(a.details)}</span>, csv: (a) => JSON.stringify(a.details) },
        { key: "ip", header: "IP", cell: (a) => a.ip_address ?? "—", csv: (a) => a.ip_address },
      ]}
      rows={q.data?.items}
      rowKey={(a) => a.id}
      isLoading={q.isLoading}
      error={q.error}
      onRetry={() => q.refetch()}
      exportName="journal-audit"
      pagination={q.data ? { page: paging.page, pageSize: paging.pageSize, total: q.data.total, onPageChange: paging.setPage } : undefined}
      toolbar={
        <div>
          <label htmlFor="audit-action" className="sr-only">Filtrer par action</label>
          <Input id="audit-action" placeholder="Filtrer par action (ex. stock.)" value={action} onChange={(e) => { setAction(e.target.value); paging.reset(); }} className="w-64" />
        </div>
      }
    />
  );
}

export default function Page() {
  return (
    <RequirePermission anyOf={["audit.read"]}>
      <AuditPage />
    </RequirePermission>
  );
}
