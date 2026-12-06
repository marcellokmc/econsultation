"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FileDown, FileSpreadsheet } from "lucide-react";
import { Button, Card, CardContent, CardHeader, ErrorState, Input, Select, Skeleton, Table, TBody, TD, TH, THead, TR, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import type { ReportJson } from "@/lib/types";
import { formatDateTime, formatNumber } from "@/lib/format";
import { ENUMS, REPORT_LABELS } from "@/lib/i18n/fr";
import { downloadBlob } from "@/lib/utils";

export function ReportsPanel() {
  const toast = useToast();
  const [kind, setKind] = useState("monthly");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [params, setParams] = useState<{ kind: string; from: string; to: string } | null>(null);
  const [downloading, setDownloading] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["reports", params], queryFn: () => api.get<ReportJson>(`/reports/${params?.kind}`, { date_from: params?.from, date_to: params?.to, format: "json" }), enabled: Boolean(params) });
  const download = async (format: "xlsx" | "pdf") => {
    setDownloading(format);
    try {
      const blob = await api.blob(`/reports/${kind}`, { date_from: from, date_to: to, format });
      downloadBlob(blob, `rapport-${kind}-${from || "periode"}-${to || "courante"}.${format}`);
    } catch (e) {
      toast.error(e);
    } finally {
      setDownloading(null);
    }
  };
  const period = q.data ? (typeof q.data.period === "string" ? q.data.period : `${q.data.period.from} → ${q.data.period.to}`) : "";
  return (
    <Card>
      <CardHeader title="Rapports" description="Choisissez un type et une période (vide = période par défaut du rapport)." />
      <CardContent className="space-y-4">
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setParams({ kind, from, to }); }}>
          <div><label htmlFor="rp-kind" className="mb-1 block text-sm">Type</label><Select id="rp-kind" value={kind} onChange={(e) => setKind(e.target.value)} options={ENUMS.reportType.map((k) => ({ value: k, label: REPORT_LABELS[k] }))} className="w-56" /></div>
          <div><label htmlFor="rp-from" className="mb-1 block text-sm">Du</label><Input id="rp-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
          <div><label htmlFor="rp-to" className="mb-1 block text-sm">Au</label><Input id="rp-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
          <Button type="submit">Afficher</Button>
          <Button variant="outline" onClick={() => download("xlsx")} loading={downloading === "xlsx"}><FileSpreadsheet className="h-4 w-4" aria-hidden /> Excel</Button>
          <Button variant="outline" onClick={() => download("pdf")} loading={downloading === "pdf"}><FileDown className="h-4 w-4" aria-hidden /> PDF</Button>
        </form>
        {q.isFetching && <Skeleton className="h-32" />}
        {q.error && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
        {q.data && !q.isFetching && (
          <div className="space-y-4">
            <div>
              <h3 className="text-lg font-semibold">{q.data.title}</h3>
              <p className="text-xs text-slate-500">Période : {period} · généré le {formatDateTime(q.data.generated_at)}</p>
            </div>
            {q.data.sections.map((s) => (
              <section key={s.title} className="rounded-md border border-slate-200">
                <h4 className="border-b border-slate-100 bg-brand-grey/60 px-3 py-2 text-sm font-semibold">{s.title}</h4>
                {s.kpis.length > 0 && (
                  <dl className="grid gap-3 p-3 sm:grid-cols-2 lg:grid-cols-4">
                    {s.kpis.map((k) => (
                      <div key={k.label}><dt className="text-xs text-slate-500">{k.label}</dt><dd className="text-lg font-semibold tabular-nums">{k.value === null || k.value === undefined ? "—" : typeof k.value === "number" || /^-?\d+(\.\d+)?$/.test(String(k.value)) ? formatNumber(k.value) : String(k.value)} {k.unit && <span className="text-sm font-normal text-slate-500">{k.unit}</span>}</dd></div>
                    ))}
                  </dl>
                )}
                {s.table && s.table.rows.length > 0 && (
                  <Table>
                    <THead><tr>{s.table.columns.map((c) => <TH key={c}>{c}</TH>)}</tr></THead>
                    <TBody>{s.table.rows.map((r, i) => <TR key={i}>{r.map((v, j) => <TD key={j}>{v === null ? "—" : typeof v === "number" ? formatNumber(v) : v}</TD>)}</TR>)}</TBody>
                  </Table>
                )}
              </section>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
