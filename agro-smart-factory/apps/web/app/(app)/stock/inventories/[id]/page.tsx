"use client";

import { use, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, Card, ConfirmDialog, ErrorState, Input, PageSkeleton, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { PageHeader } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useById, useItems, useWarehouses } from "@/lib/hooks";
import { useOnline } from "@/lib/offline/hooks";
import type { InventoryOut, LotOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { formatQty, toNumber } from "@/lib/format";
import { normDecimal } from "@/lib/validation";
import { t } from "@/lib/i18n/fr";

export default function InventoryDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useAuth();
  const online = useOnline();
  const q = useQuery({ queryKey: ["stock", "inventories", id], queryFn: () => api.get<InventoryOut>(`/stock/inventories/${id}`) });
  const items = useById(useItems().data);
  const whs = useById(useWarehouses().data);
  const lots = useQuery({ queryKey: ["stock", "lots", "all"], queryFn: () => api.get<Page<LotOut>>("/stock/lots", { page_size: 200 }), select: (p) => new Map(p.items.map((l) => [l.id, l])) });
  const [counts, setCounts] = useState<Record<string, string>>({});
  const [confirm, setConfirm] = useState(false);
  useEffect(() => {
    if (q.data) setCounts(Object.fromEntries(q.data.lines.map((l) => [l.lot_id, l.counted_quantity ?? ""])));
  }, [q.data]);
  const save = useAction((body: { counts: { lot_id: string; counted_quantity: string }[] }) => api.put<InventoryOut>(`/stock/inventories/${id}/counts`, body), { success: "Comptages enregistrés", invalidate: [["stock", "inventories"]] });
  const validate = useAction(() => api.post<InventoryOut>(`/stock/inventories/${id}/validate`), { success: "Inventaire validé : écarts passés en ajustements", invalidate: [["stock"]] });
  if (q.isLoading) return <PageSkeleton />;
  if (q.error || !q.data) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const inv = q.data;
  const editable = inv.status === "open" && can("stock.write");
  const invalid = Object.values(counts).some((v) => v.trim() !== "" && !/^\d+([.,]\d+)?$/.test(v.trim()));
  const doSave = () => save.mutateAsync({ counts: Object.entries(counts).filter(([, v]) => v.trim() !== "").map(([lot_id, v]) => ({ lot_id, counted_quantity: normDecimal(v) })) });
  return (
    <>
      <PageHeader title={`Inventaire ${inv.number}`} description={`Entrepôt : ${whs.get(inv.warehouse_id)?.name ?? "—"}`} back={{ href: "/stock/inventories", label: "Inventaires" }}
        actions={
          <>
            <StatusBadge status={inv.status} />
            {editable && <Button variant="outline" onClick={() => void doSave().catch(() => undefined)} loading={save.isPending} disabled={invalid}>Enregistrer les comptages</Button>}
            {inv.status === "open" && can("stock.adjust") && <Button onClick={() => setConfirm(true)} disabled={!online} title={!online ? t.common.offlineDisabled : undefined}>Valider l&apos;inventaire</Button>}
          </>
        } />
      <Card>
        <Table>
          <THead><tr><TH>Article</TH><TH>Lot</TH><TH className="text-right">Stock théorique</TH><TH className="text-right">Compté</TH><TH className="text-right">Écart</TH></tr></THead>
          <TBody>
            {inv.lines.map((l) => {
              const item = items.get(l.item_id);
              const raw = counts[l.lot_id] ?? "";
              const diff = raw.trim() !== "" ? toNumber(normDecimal(raw)) - toNumber(l.system_quantity) : null;
              return (
                <TR key={l.id}>
                  <TD>{item?.name ?? "—"}</TD>
                  <TD>{lots.data?.get(l.lot_id)?.lot_number ?? l.lot_id.slice(0, 8)}</TD>
                  <TD className="text-right">{formatQty(l.system_quantity, item?.base_unit_code)}</TD>
                  <TD className="text-right">
                    {editable ? (
                      <Input aria-label={`Quantité comptée ${item?.name ?? ""}`} inputMode="decimal" value={raw} onChange={(e) => setCounts((c) => ({ ...c, [l.lot_id]: e.target.value }))} className="ml-auto w-28 text-right" />
                    ) : (
                      formatQty(l.counted_quantity, item?.base_unit_code)
                    )}
                  </TD>
                  <TD className={`text-right font-medium ${diff === null || diff === 0 ? "" : diff < 0 ? "text-danger" : "text-brand-green"}`}>{diff === null ? "—" : formatQty(diff, item?.base_unit_code)}</TD>
                </TR>
              );
            })}
          </TBody>
        </Table>
        {inv.lines.length === 0 && <p className="p-4 text-sm text-slate-500">Aucun lot en stock dans cet entrepôt au démarrage.</p>}
      </Card>
      <ConfirmDialog open={confirm} onOpenChange={setConfirm} title="Valider l'inventaire" description="Les écarts entre stock théorique et compté seront enregistrés comme ajustements d'inventaire. Cette opération est définitive." tone="warning" confirmLabel="Valider" loading={validate.isPending}
        onConfirm={async () => {
          if (editable) await doSave();
          await validate.mutateAsync(undefined);
          setConfirm(false);
        }} />
    </>
  );
}
