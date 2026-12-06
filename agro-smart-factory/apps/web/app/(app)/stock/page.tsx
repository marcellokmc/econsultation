"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRightLeft, LogOut, PackagePlus, Plus } from "lucide-react";
import { Badge, Button, Input, Select, StatCard } from "@/components/ui";
import { DataTable, type Column } from "@/components/data/data-table";
import { PageHeader } from "@/components/layout/page-header";
import { IssueDialog, OpeningDialog, TransferDialog } from "@/components/stock/stock-dialogs";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { StockSummaryRow } from "@/lib/types";
import { formatMoney, formatQty, toNumber } from "@/lib/format";
import { ENUMS, enumOptions, label, t } from "@/lib/i18n/fr";

export default function StockSummaryPage() {
  const { can, currency } = useAuth();
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("");
  const [dialog, setDialog] = useState<"issue" | "transfer" | "opening" | null>(null);
  const summary = useQuery({ queryKey: ["stock", "summary", q, kind], queryFn: () => api.get<StockSummaryRow[]>("/stock/summary", { q, kind }) });
  const rows = summary.data ?? [];
  const totalValue = rows.reduce((s, r) => s + toNumber(r.value), 0);
  const columns: Column<StockSummaryRow>[] = [
    { key: "item", header: "Article", cell: (r) => <div><p className="font-medium">{r.item_name}</p><p className="text-xs text-slate-500">{r.item_code}</p></div>, csv: (r) => `${r.item_code} ${r.item_name}` },
    { key: "kind", header: "Type", cell: (r) => label(r.kind), csv: (r) => label(r.kind) },
    { key: "available", header: "Disponible", cell: (r) => <span className="font-medium">{formatQty(r.available, r.unit)}</span>, csv: (r) => r.available, align: "right" },
    { key: "quarantine", header: "Quarantaine", cell: (r) => (toNumber(r.quarantine) ? <span className="text-warning">{formatQty(r.quarantine, r.unit)}</span> : "—"), csv: (r) => r.quarantine, align: "right" },
    { key: "blocked", header: "Bloqué / rejeté", cell: (r) => (toNumber(r.blocked) ? <span className="text-danger">{formatQty(r.blocked, r.unit)}</span> : "—"), csv: (r) => r.blocked, align: "right" },
    { key: "min", header: "Stock min.", cell: (r) => formatQty(r.min_stock, r.unit), csv: (r) => r.min_stock, align: "right" },
    { key: "value", header: "Valeur", cell: (r) => formatMoney(r.value, currency), csv: (r) => r.value, align: "right" },
    { key: "flag", header: "Alerte", cell: (r) => (r.below_min ? <Badge tone="red">Sous le minimum</Badge> : null), csv: (r) => (r.below_min ? "Sous le minimum" : "") },
  ];
  return (
    <>
      <PageHeader
        title={t.nav.stock}
        description="Stock par article : disponible (libéré), quarantaine, bloqué, valorisation."
        actions={
          can("stock.write") && (
            <>
              <Link href="/stock/receipts/new"><Button><Plus className="h-4 w-4" aria-hidden /> Nouvelle réception</Button></Link>
              <Button variant="outline" onClick={() => setDialog("issue")}><LogOut className="h-4 w-4" aria-hidden /> Sortie</Button>
              <Button variant="outline" onClick={() => setDialog("transfer")}><ArrowRightLeft className="h-4 w-4" aria-hidden /> Transfert</Button>
              {can("stock.adjust") && <Button variant="outline" onClick={() => setDialog("opening")}><PackagePlus className="h-4 w-4" aria-hidden /> Stock initial</Button>}
            </>
          )
        }
      />
      <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Articles suivis" value={rows.length} tone="blue" />
        <StatCard label="Valeur du stock" value={formatMoney(totalValue, currency)} tone="green" />
        <StatCard label="Articles avec quarantaine" value={rows.filter((r) => toNumber(r.quarantine) > 0).length} tone="orange" />
        <StatCard label="Sous le minimum" value={rows.filter((r) => r.below_min).length} tone="red" />
      </div>
      <DataTable
        columns={columns}
        rows={summary.data}
        rowKey={(r) => r.item_id}
        isLoading={summary.isLoading}
        error={summary.error}
        onRetry={() => summary.refetch()}
        exportName="stock-synthese"
        rowClassName={(r) => (r.below_min ? "bg-red-50/40" : undefined)}
        toolbar={
          <>
            <div><label htmlFor="st-q" className="sr-only">Rechercher</label><Input id="st-q" placeholder="Code ou nom d'article" value={q} onChange={(e) => setQ(e.target.value)} className="w-56" /></div>
            <div><label htmlFor="st-kind" className="sr-only">Type</label><Select id="st-kind" options={enumOptions(ENUMS.itemKind)} placeholder="Tous les types" value={kind} onChange={(e) => setKind(e.target.value)} className="w-48" /></div>
          </>
        }
        empty={{ title: q || kind ? t.empty.filtered : "Aucun article en stock", description: "Commencez par créer vos articles puis enregistrez une réception ou un stock initial.", action: can("stock.write") ? <Link href="/stock/receipts/new"><Button>Nouvelle réception</Button></Link> : undefined }}
      />
      <IssueDialog open={dialog === "issue"} onOpenChange={(o) => setDialog(o ? "issue" : null)} />
      <TransferDialog open={dialog === "transfer"} onOpenChange={(o) => setDialog(o ? "transfer" : null)} />
      <OpeningDialog open={dialog === "opening"} onOpenChange={(o) => setDialog(o ? "opening" : null)} />
    </>
  );
}
