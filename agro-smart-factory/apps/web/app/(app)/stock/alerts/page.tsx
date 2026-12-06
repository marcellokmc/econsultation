"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Badge, Card, CardHeader, Input, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { api } from "@/lib/api";
import type { StockAlerts } from "@/lib/types";
import { formatDate, formatQty } from "@/lib/format";

export default function AlertsPage() {
  const [days, setDays] = useState("");
  const q = useQuery({ queryKey: ["stock", "alerts", days], queryFn: () => api.get<StockAlerts>("/stock/alerts", { expiry_days: days || undefined }) });
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title="Stock bas — besoins de réapprovisionnement" description="Articles dont le stock disponible (libéré) est sous le minimum." />
        <DataTable
          columns={[
            { key: "item", header: "Article", cell: (r) => <div><p className="font-medium">{r.item_name}</p><p className="text-xs text-slate-500">{r.item_code}</p></div>, csv: (r) => r.item_name },
            { key: "avail", header: "Disponible", cell: (r) => formatQty(r.available, r.unit), align: "right", csv: (r) => r.available },
            { key: "min", header: "Minimum", cell: (r) => formatQty(r.min_stock, r.unit), align: "right", csv: (r) => r.min_stock },
            { key: "sugg", header: "Quantité suggérée", cell: (r) => <span className="font-medium">{formatQty(r.suggested_quantity, r.unit)}</span>, align: "right", csv: (r) => r.suggested_quantity },
          ]}
          rows={q.data?.low_stock}
          rowKey={(r) => r.item_id}
          isLoading={q.isLoading}
          error={q.error}
          onRetry={() => q.refetch()}
          exportName="stock-bas"
          empty={{ title: "Aucun article sous le minimum", description: "Définissez un stock minimum sur vos articles pour être alerté." }}
        />
      </Card>
      <Card>
        <CardHeader title="Lots proches de la péremption" description={q.data ? `Horizon : ${q.data.expiry_days} jours` : undefined} />
        <DataTable
          columns={[
            { key: "lot", header: "Lot", cell: (r) => <span className="font-medium">{r.lot_number}</span>, csv: (r) => r.lot_number },
            { key: "item", header: "Article", cell: (r) => r.item_name, csv: (r) => r.item_name },
            { key: "wh", header: "Entrepôt", cell: (r) => r.warehouse_name, csv: (r) => r.warehouse_name },
            { key: "qty", header: "Quantité", cell: (r) => formatQty(r.quantity, r.unit), align: "right", csv: (r) => r.quantity },
            { key: "exp", header: "Péremption", cell: (r) => formatDate(r.expiry_date), csv: (r) => r.expiry_date },
            { key: "left", header: "Échéance", cell: (r) => (r.expired ? <Badge tone="red">Périmé</Badge> : <Badge tone={r.days_left <= 7 ? "red" : "orange"}>{r.days_left} j</Badge>), csv: (r) => r.days_left },
            { key: "status", header: "Statut", cell: (r) => <StatusBadge status={r.quality_status} /> },
          ]}
          rows={q.data?.expiring}
          rowKey={(r) => `${r.lot_id}-${r.warehouse_id}`}
          isLoading={q.isLoading}
          exportName="lots-peremption"
          toolbar={<div><label htmlFor="al-days" className="mb-1 block text-xs text-slate-500">Horizon (jours)</label><Input id="al-days" type="number" min={1} max={365} value={days} onChange={(e) => setDays(e.target.value)} placeholder="Paramètre entreprise" className="w-44" /></div>}
          empty={{ title: "Aucun lot proche de la péremption" }}
        />
      </Card>
    </div>
  );
}
