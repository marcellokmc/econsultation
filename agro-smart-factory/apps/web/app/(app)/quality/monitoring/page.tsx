"use client";

import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Badge, Button, Dialog, Field, InlineAlert, Input, Select, Textarea } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { ServerError } from "@/components/forms/form-dialog";
import { isOutOfLimits, limitsText, useHaccpPoints } from "@/components/quality-hooks";
import { api, describeError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useById, usePaging } from "@/lib/hooks";
import { useOfflineSubmit } from "@/lib/offline/hooks";
import type { MonitoringOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { decimalString, normDecimal, requiredString } from "@/lib/validation";
import { formatDateTime, formatNumber } from "@/lib/format";
import { nn } from "@/lib/utils";

const schema = z.object({ haccp_point_id: requiredString(), value: decimalString(), notes: z.string() });
type Values = z.infer<typeof schema>;

function MonitoringDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const points = useHaccpPoints();
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { haccp_point_id: "", value: "", notes: "" } });
  const submitOffline = useOfflineSubmit();
  const [err, setErr] = useState<{ message: string; lines: string[] } | null>(null);
  const create = useAction((b: Record<string, unknown>) => api.post<MonitoringOut>("/quality/monitoring", b), { success: (m) => (m.is_within_limits ? "Mesure enregistrée (conforme)" : "Mesure hors limites : une non-conformité a été ouverte"), invalidate: [["quality"]] });
  useEffect(() => {
    if (open) {
      form.reset({ haccp_point_id: "", value: "", notes: "" });
      setErr(null);
    }
  }, [open, form]);
  const pid = form.watch("haccp_point_id");
  const value = form.watch("value");
  const point = points.data?.find((p) => p.id === pid);
  const out = point ? isOutOfLimits(value, point.critical_min, point.critical_max) : null;
  const e = form.formState.errors;
  const submit = form.handleSubmit(async (v) => {
    setErr(null);
    const body = { haccp_point_id: v.haccp_point_id, value: normDecimal(v.value), notes: nn(v.notes), measured_at: new Date().toISOString() };
    try {
      await submitOffline("quality.monitoring", body, () => create.mutateAsync(body), `Surveillance ${point?.code ?? ""}`);
      onOpenChange(false);
    } catch (ex) {
      setErr(describeError(ex));
    }
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Nouvelle mesure de surveillance" footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button type="submit" form="mon-form" loading={form.formState.isSubmitting}>Enregistrer</Button></>}>
      <form id="mon-form" onSubmit={submit} noValidate className="space-y-4">
        <Field id="mon-point" label="Point HACCP" required error={e.haccp_point_id?.message}>
          <Select id="mon-point" options={(points.data ?? []).map((p) => ({ value: p.id, label: `${p.code} — ${p.name} (${p.parameter})` }))} placeholder="— Sélectionner —" {...form.register("haccp_point_id")} />
        </Field>
        {point && <p className="text-sm text-slate-600">Limites critiques : <strong>{limitsText(point.critical_min, point.critical_max, point.unit)}</strong>{point.target_value && ` · cible ${formatNumber(point.target_value)} ${point.unit ?? ""}`}</p>}
        <Field id="mon-value" label={`Valeur mesurée${point?.unit ? ` (${point.unit})` : ""}`} required error={e.value?.message}>
          <Input id="mon-value" inputMode="decimal" {...form.register("value")} aria-invalid={out === true || Boolean(e.value)} className={out ? "border-danger bg-red-50" : out === false ? "border-brand-green" : ""} />
        </Field>
        {out === true && <InlineAlert tone="danger" title="Valeur hors limites critiques">Une non-conformité sera ouverte automatiquement. Appliquez l&apos;action corrective : {point?.corrective_action ?? "voir la fiche HACCP"}.</InlineAlert>}
        <Field id="mon-notes" label="Notes"><Textarea id="mon-notes" rows={2} {...form.register("notes")} /></Field>
        {err && <ServerError error={err} />}
      </form>
    </Dialog>
  );
}

export default function MonitoringPage() {
  const { can } = useAuth();
  const paging = usePaging(50);
  const [pointId, setPointId] = useState("");
  const [onlyOut, setOnlyOut] = useState(false);
  const points = useHaccpPoints();
  const byId = useById(points.data);
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["quality", "monitoring", paging.page, pointId, onlyOut], queryFn: () => api.get<Page<MonitoringOut>>("/quality/monitoring", { page: paging.page, page_size: paging.pageSize, haccp_point_id: pointId, out_of_limits: onlyOut || undefined }) });
  const btn = can("quality.write") ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" aria-hidden /> Nouvelle mesure</Button> : null;
  return (
    <>
      <DataTable
        columns={[
          { key: "date", header: "Date", cell: (m) => formatDateTime(m.measured_at), csv: (m) => m.measured_at },
          { key: "point", header: "Point", cell: (m) => { const p = byId.get(m.haccp_point_id); return p ? `${p.code} — ${p.name}` : "—"; }, csv: (m) => byId.get(m.haccp_point_id)?.code },
          { key: "value", header: "Valeur", cell: (m) => <span className={m.is_within_limits ? "" : "font-bold text-danger"}>{formatNumber(m.value)} {byId.get(m.haccp_point_id)?.unit ?? ""}</span>, csv: (m) => m.value, align: "right" },
          { key: "limits", header: "Limites", cell: (m) => { const p = byId.get(m.haccp_point_id); return p ? limitsText(p.critical_min, p.critical_max, p.unit) : "—"; } },
          { key: "ok", header: "Résultat", cell: (m) => (m.is_within_limits ? <Badge tone="green">Conforme</Badge> : <Badge tone="red">Hors limites</Badge>), csv: (m) => (m.is_within_limits ? "conforme" : "hors limites") },
          { key: "nc", header: "NC", cell: (m) => (m.non_conformity_id ? <a className="text-brand-green hover:underline" href={`/quality/nc/${m.non_conformity_id}`}>Voir la NC</a> : "—") },
          { key: "notes", header: "Notes", cell: (m) => m.notes ?? "—", csv: (m) => m.notes },
        ]}
        rows={q.data?.items}
        rowKey={(m) => m.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        rowClassName={(m) => (m.is_within_limits ? undefined : "bg-red-50/60")}
        exportName="surveillance-haccp"
        pagination={q.data ? { page: paging.page, pageSize: paging.pageSize, total: q.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={
          <>
            {btn}
            <div><label htmlFor="mon-f-point" className="sr-only">Point HACCP</label><Select id="mon-f-point" options={(points.data ?? []).map((p) => ({ value: p.id, label: `${p.code} — ${p.name}` }))} placeholder="Tous les points" value={pointId} onChange={(e) => { setPointId(e.target.value); paging.reset(); }} className="w-56" /></div>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-brand-green" checked={onlyOut} onChange={(e) => { setOnlyOut(e.target.checked); paging.reset(); }} /> Hors limites uniquement</label>
          </>
        }
        empty={{ title: "Aucune mesure", description: "Enregistrez les mesures de surveillance des CCP (températures, durées…).", action: btn }}
      />
      <MonitoringDialog open={open} onOpenChange={setOpen} />
    </>
  );
}
