"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, Select, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { CheckDialog } from "@/components/quality-check-dialog";
import { usePlans } from "@/components/quality-hooks";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useById, usePaging } from "@/lib/hooks";
import type { CheckOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatDateTime, formatNumber } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

export default function ChecksPage() {
  const { can } = useAuth();
  const paging = usePaging(25);
  const [result, setResult] = useState("");
  const [stage, setStage] = useState("");
  const plans = usePlans();
  const planById = useById(plans.data);
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["quality", "checks", paging.page, result, stage], queryFn: () => api.get<Page<CheckOut>>("/quality/checks", { page: paging.page, page_size: paging.pageSize, result, stage }) });
  const btn = can("quality.write") ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" aria-hidden /> Nouveau contrôle</Button> : null;
  return (
    <>
      <DataTable
        columns={[
          { key: "date", header: "Date", cell: (c) => formatDateTime(c.performed_at), csv: (c) => c.performed_at },
          { key: "plan", header: "Plan", cell: (c) => planById.get(c.plan_id)?.name ?? "—", csv: (c) => planById.get(c.plan_id)?.code },
          { key: "stage", header: "Étape", cell: (c) => label(c.stage), csv: (c) => label(c.stage) },
          { key: "results", header: "Mesures", cell: (c) => { const p = planById.get(c.plan_id); return <ul className="text-xs">{c.results.map((r) => { const cp = p?.checkpoints.find((x) => x.id === r.checkpoint_id); const v = r.numeric_value !== null ? formatNumber(r.numeric_value) : r.bool_value !== null ? (r.bool_value ? "Oui" : "Non") : r.text_value; return <li key={r.checkpoint_id} className={r.is_conform ? "" : "font-medium text-danger"}>{cp?.name ?? "?"} : {v} {cp?.unit ?? ""}</li>; })}</ul>; } },
          { key: "result", header: "Résultat", cell: (c) => <StatusBadge status={c.result} />, csv: (c) => label(c.result) },
          { key: "notes", header: "Notes", cell: (c) => c.notes ?? "—", csv: (c) => c.notes },
        ]}
        rows={q.data?.items}
        rowKey={(c) => c.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        exportName="controles-qualite"
        pagination={q.data ? { page: paging.page, pageSize: paging.pageSize, total: q.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={
          <>
            {btn}
            <div><label htmlFor="ck-res" className="sr-only">Résultat</label><Select id="ck-res" options={[{ value: "pass", label: "Conforme" }, { value: "fail", label: "Non conforme" }]} placeholder="Tous les résultats" value={result} onChange={(e) => { setResult(e.target.value); paging.reset(); }} className="w-44" /></div>
            <div><label htmlFor="ck-stage" className="sr-only">Étape</label><Select id="ck-stage" options={enumOptions(ENUMS.planStage)} placeholder="Toutes les étapes" value={stage} onChange={(e) => { setStage(e.target.value); paging.reset(); }} className="w-52" /></div>
          </>
        }
        empty={{ title: "Aucun contrôle", description: "Réalisez un contrôle à partir d'un plan validé : le résultat est calculé automatiquement.", action: btn }}
      />
      <CheckDialog open={open} onOpenChange={setOpen} />
    </>
  );
}
