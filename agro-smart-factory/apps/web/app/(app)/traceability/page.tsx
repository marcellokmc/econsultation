"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Printer, Search } from "lucide-react";
import { Badge, Button, Card, CardContent, CardHeader, EmptyState, ErrorState, InlineAlert, Input, Skeleton, StatCard, StatusBadge, Table, TBody, TD, TH, THead, TR, Tabs } from "@/components/ui";
import { PageHeader, RequirePermission } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import type { BackwardNode, ForwardNode, RecallSimulation, TimelineEvent, TraceLotInfo } from "@/lib/types";
import { formatDate, formatDateTime, formatQty } from "@/lib/format";
import { label, t } from "@/lib/i18n/fr";

function LotLine({ n }: { n: TraceLotInfo }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <span className="font-semibold">{n.lot_number}</span>
      <span className="text-slate-600">{n.item_name}</span>
      <Badge tone="grey">{label(n.kind)}</Badge>
      <StatusBadge status={n.quality_status} />
      {n.expiry_date && <span className="text-xs text-slate-500">DLC {formatDate(n.expiry_date)}</span>}
    </span>
  );
}

function BackwardTree({ node, depth = 0 }: { node: BackwardNode; depth?: number }) {
  return (
    <li className={depth ? "mt-2 border-l-2 border-brand-green/40 pl-4" : ""}>
      <div className="rounded-md bg-white p-2 text-sm shadow-sm ring-1 ring-slate-200">
        <LotLine n={node} />
        {node.quantity_used !== undefined && <span className="ml-2 text-xs text-slate-500">utilisé : {formatQty(node.quantity_used, node.unit)}</span>}
        {node.receipt && <p className="mt-1 text-xs text-slate-600">Réception {node.receipt.number} du {formatDate(node.receipt.received_at)} · {node.receipt.supplier}{node.supplier_lot_number ? ` · lot fournisseur ${node.supplier_lot_number}` : ""}{node.receipt.delivery_note_ref ? ` · BL ${node.receipt.delivery_note_ref}` : ""}</p>}
        {node.production && <p className="mt-1 text-xs text-slate-600">Fabriqué par l&apos;OF <a className="text-brand-green hover:underline" href={`/production/${node.production.order_id}`}>{node.production.number}</a> ({formatDateTime(node.production.actual_start)})</p>}
      </div>
      {node.inputs.length > 0 && <ul>{node.inputs.map((c) => <BackwardTree key={c.lot_id} node={c} depth={depth + 1} />)}</ul>}
    </li>
  );
}

function ForwardTree({ node, depth = 0 }: { node: ForwardNode; depth?: number }) {
  return (
    <li className={depth ? "mt-2 border-l-2 border-brand-orange/60 pl-4" : ""}>
      <div className="rounded-md bg-white p-2 text-sm shadow-sm ring-1 ring-slate-200">
        <LotLine n={node} />
        {node.shipments.map((s) => (
          <p key={s.shipment_id} className="mt-1 text-xs text-slate-600">Livré à <strong>{s.customer.name}</strong>{s.customer.city ? ` (${s.customer.city})` : ""} · {formatQty(s.quantity, node.unit)} · {s.number} du {formatDate(s.shipped_at)}</p>
        ))}
      </div>
      {node.used_in.map((u) => (
        <div key={u.order_id} className="mt-2 ml-4 text-xs text-slate-600">
          → Utilisé dans l&apos;OF <a className="text-brand-green hover:underline" href={`/production/${u.order_id}`}>{u.number}</a> ({formatQty(u.quantity_used, node.unit)})
          <ul>{u.outputs.map((o) => <ForwardTree key={o.lot_id} node={o} depth={depth + 1} />)}</ul>
        </div>
      ))}
    </li>
  );
}

function SvgImage({ path, alt }: { path: string; alt: string }) {
  const q = useQuery({ queryKey: ["trace", "svg", path], queryFn: () => api.blob(path), staleTime: Infinity });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!q.data) return;
    const u = URL.createObjectURL(new Blob([q.data], { type: "image/svg+xml" }));
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [q.data]);
  if (q.error) return <ErrorState error={q.error} />;
  if (!url) return <Skeleton className="h-40 w-40" />;
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={url} alt={alt} className="max-h-48 max-w-full" />;
}

function LotView({ lotId }: { lotId: string }) {
  const [tab, setTab] = useState("backward");
  const backward = useQuery({ queryKey: ["trace", "backward", lotId], queryFn: () => api.get<BackwardNode>(`/traceability/lots/${lotId}/backward`) });
  const forward = useQuery({ queryKey: ["trace", "forward", lotId], queryFn: () => api.get<ForwardNode>(`/traceability/lots/${lotId}/forward`), enabled: tab === "forward" });
  const timeline = useQuery({ queryKey: ["trace", "timeline", lotId], queryFn: () => api.get<TimelineEvent[]>(`/traceability/lots/${lotId}/timeline`), enabled: tab === "timeline" });
  const recall = useQuery({ queryKey: ["trace", "recall", lotId], queryFn: () => api.get<RecallSimulation>(`/traceability/lots/${lotId}/recall-simulation`), enabled: tab === "recall" });
  const head = backward.data;
  return (
    <div>
      {head && (
        <Card className="mb-4">
          <CardContent className="flex flex-wrap items-center justify-between gap-2">
            <LotLine n={head} />
            <span className="text-sm text-slate-500">{label(head.origin)} · entré le {formatDate(head.received_at)}{head.supplier ? ` · ${head.supplier.name}` : ""}</span>
          </CardContent>
        </Card>
      )}
      <Tabs className="no-print mb-4" value={tab} onChange={setTab} items={[{ value: "backward", label: "Amont (origine)" }, { value: "forward", label: "Aval (destination)" }, { value: "timeline", label: "Chronologie" }, { value: "recall", label: "Simulation de rappel" }, { value: "label", label: "Étiquette QR / code-barres" }]} />
      {tab === "backward" && (backward.isLoading ? <Skeleton className="h-40" /> : backward.error ? <ErrorState error={backward.error} onRetry={() => backward.refetch()} /> : backward.data && <ul><BackwardTree node={backward.data} /></ul>)}
      {tab === "forward" && (forward.isLoading ? <Skeleton className="h-40" /> : forward.error ? <ErrorState error={forward.error} onRetry={() => forward.refetch()} /> : forward.data && (forward.data.used_in.length === 0 && forward.data.shipments.length === 0 ? <EmptyState title="Lot non encore utilisé ni livré" /> : <ul><ForwardTree node={forward.data} /></ul>))}
      {tab === "timeline" && (
        <Card>
          {timeline.isLoading ? <Skeleton className="m-4 h-32" /> : timeline.error ? <ErrorState error={timeline.error} /> : (
            <ol className="relative space-y-3 p-4">
              {(timeline.data ?? []).map((e) => (
                <li key={e.id} className="border-l-2 border-brand-green pl-3 text-sm">
                  <p className="font-medium">{label(e.event_type)} {e.quantity !== null && e.quantity !== undefined && <span className="font-normal text-slate-600">· {formatQty(e.quantity)}</span>}</p>
                  <p className="text-xs text-slate-500">{formatDateTime(e.occurred_at)}{e.reference_type ? ` · ${label(e.reference_type)}` : ""}</p>
                </li>
              ))}
              {timeline.data?.length === 0 && <p className="text-sm text-slate-500">Aucun événement.</p>}
            </ol>
          )}
        </Card>
      )}
      {tab === "recall" && (recall.isLoading ? <Skeleton className="h-40" /> : recall.error ? <ErrorState error={recall.error} /> : recall.data && <RecallView r={recall.data} />)}
      {tab === "label" && head && (
        <Card>
          <CardHeader title="Étiquette du lot" actions={<Button variant="outline" size="sm" className="no-print" onClick={() => window.print()}><Printer className="h-4 w-4" aria-hidden /> {t.common.print}</Button>} />
          <CardContent className="flex flex-wrap items-center gap-8">
            <SvgImage path={`/traceability/lots/${lotId}/qrcode.svg`} alt={`QR code du lot ${head.lot_number}`} />
            <div>
              <SvgImage path={`/traceability/lots/${lotId}/barcode.svg`} alt={`Code-barres du lot ${head.lot_number}`} />
              <p className="mt-2 text-sm"><strong>{head.item_name}</strong> · lot {head.lot_number}{head.expiry_date ? ` · DLC ${formatDate(head.expiry_date)}` : ""}</p>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function RecallView({ r }: { r: RecallSimulation }) {
  return (
    <div className="space-y-4">
      <InlineAlert tone="warning" title="Simulation">{r.notice}</InlineAlert>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Lots concernés" value={r.summary.lots_count} tone="orange" />
        <StatCard label="Clients à contacter" value={r.summary.customers_count} tone="red" />
        <StatCard label="Quantité en stock" value={formatQty(r.summary.quantity_in_stock)} tone="blue" />
        <StatCard label="Quantité livrée" value={formatQty(r.summary.quantity_shipped)} tone="green" />
      </div>
      <Card>
        <CardHeader title="Lots concernés et localisation" description={r.production_orders.length ? `OF concernés : ${r.production_orders.join(", ")}` : undefined} />
        <Table>
          <THead><tr><TH>Lot</TH><TH>Article</TH><TH>Statut</TH><TH>Stock par entrepôt</TH><TH className="text-right">Livré</TH></tr></THead>
          <TBody>
            {r.affected_lots.map((l) => (
              <TR key={l.lot_id}>
                <TD className="font-medium">{l.lot_number}</TD>
                <TD>{l.item_name}</TD>
                <TD><StatusBadge status={l.quality_status} /></TD>
                <TD>{l.locations.length ? l.locations.map((x) => <div key={x.warehouse}>{x.warehouse} : {formatQty(x.quantity, l.unit)}</div>) : "—"}</TD>
                <TD className="text-right">{formatQty(l.shipped, l.unit)}</TD>
              </TR>
            ))}
          </TBody>
        </Table>
      </Card>
      <Card>
        <CardHeader title="Clients à contacter" />
        <Table>
          <THead><tr><TH>Client</TH><TH>Téléphone</TH><TH>Ville</TH><TH>Livraisons</TH><TH className="text-right">Quantité</TH></tr></THead>
          <TBody>
            {r.customers.map((c) => (
              <TR key={c.id}>
                <TD className="font-medium">{c.name}</TD>
                <TD>{c.phone ? <a className="text-brand-green hover:underline" href={`tel:${c.phone}`}>{c.phone}</a> : "—"}</TD>
                <TD>{c.city ?? "—"}</TD>
                <TD className="text-xs">{c.shipments.map((s) => <div key={s.number + s.lot_number}>{s.number} · lot {s.lot_number} · {formatDate(s.shipped_at)}</div>)}</TD>
                <TD className="text-right">{formatQty(c.total_quantity)}</TD>
              </TR>
            ))}
          </TBody>
        </Table>
        {r.customers.length === 0 && <p className="p-4 text-sm text-slate-500">Aucun client livré.</p>}
      </Card>
    </div>
  );
}

function TraceabilityInner() {
  const params = useSearchParams();
  const router = useRouter();
  const lotId = params.get("lot");
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const search = useQuery({ queryKey: ["trace", "search", term], queryFn: () => api.get<TraceLotInfo[]>("/traceability/search", { q: term }), enabled: term.length >= 1 });
  return (
    <>
      <PageHeader title={t.nav.traceability} description="Traçabilité amont / aval lot par lot, chronologie, simulation de rappel et étiquettes." />
      <form className="no-print mb-4 flex max-w-xl gap-2" onSubmit={(e) => { e.preventDefault(); setTerm(q.trim()); }} role="search">
        <label htmlFor="trace-q" className="sr-only">Numéro de lot</label>
        <Input id="trace-q" placeholder="N° de lot interne ou fournisseur" value={q} onChange={(e) => setQ(e.target.value)} />
        <Button type="submit" disabled={!q.trim()}><Search className="h-4 w-4" aria-hidden /> Rechercher</Button>
      </form>
      {term && (
        <Card className="no-print mb-4">
          {search.isLoading ? <Skeleton className="m-3 h-16" /> : search.error ? <ErrorState error={search.error} /> : search.data?.length === 0 ? <EmptyState title="Aucun lot trouvé" /> : (
            <ul className="divide-y divide-slate-100">
              {search.data?.map((l) => (
                <li key={l.lot_id}><button type="button" className="w-full px-4 py-2 text-left text-sm hover:bg-brand-grey" onClick={() => { router.push(`/traceability?lot=${l.lot_id}`); setTerm(""); }}><LotLine n={l} /></button></li>
              ))}
            </ul>
          )}
        </Card>
      )}
      {lotId ? <LotView key={lotId} lotId={lotId} /> : !term && <EmptyState title="Recherchez un lot" description="Saisissez un numéro de lot pour remonter à ses origines ou suivre ses destinations jusqu'aux clients." />}
    </>
  );
}

export default function TraceabilityPage() {
  return (
    <RequirePermission anyOf={["traceability.read"]}>
      <Suspense fallback={<Skeleton className="h-40" />}>
        <TraceabilityInner />
      </Suspense>
    </RequirePermission>
  );
}
