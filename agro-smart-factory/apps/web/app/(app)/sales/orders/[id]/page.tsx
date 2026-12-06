"use client";

import { use, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, Card, CardHeader, ConfirmDialog, Dialog, ErrorState, Field, Input, PageSkeleton, Select, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { ServerError } from "@/components/forms/form-dialog";
import { PageHeader } from "@/components/layout/page-header";
import { balanceLabel, useBalances } from "@/components/stock/stock-dialogs";
import { api, describeError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { namedOptions, useAction, useById, useCustomers, useItems, useWarehouses } from "@/lib/hooks";
import type { SalesOrderOut, ShipmentOut } from "@/lib/schemas";
import { formatDate, formatMoney, formatPct, formatQty, toNumber } from "@/lib/format";
import { normDecimal } from "@/lib/validation";

function ShipDialog({ order, open, onOpenChange }: { order: SalesOrderOut; open: boolean; onOpenChange: (o: boolean) => void }) {
  const whs = useWarehouses();
  const items = useById(useItems().data);
  const [wh, setWh] = useState("");
  const [carrier, setCarrier] = useState("");
  const [vehicle, setVehicle] = useState("");
  const [qty, setQty] = useState<Record<string, string>>({});
  const [lot, setLot] = useState<Record<string, string>>({});
  const [err, setErr] = useState<{ message: string; lines: string[] } | null>(null);
  const [touched, setTouched] = useState(false);
  const balances = useBalances({ warehouse_id: wh || undefined }, open && Boolean(wh));
  const ship = useAction((b: Record<string, unknown>) => api.post<ShipmentOut>(`/sales/orders/${order.id}/shipments`, b), { success: (s) => `Livraison ${s.number} enregistrée`, invalidate: [["sales"], ["stock"]] });
  useEffect(() => {
    if (open) {
      setWh("");
      setCarrier("");
      setVehicle("");
      setLot({});
      setErr(null);
      setTouched(false);
      setQty(Object.fromEntries(order.lines.map((l) => [l.id, String(Math.max(0, toNumber(l.quantity) - toNumber(l.shipped_quantity)))])));
    }
  }, [open, order]);
  const lines = order.lines.filter((l) => toNumber(l.quantity) > toNumber(l.shipped_quantity));
  const invalid = Object.values(qty).some((v) => v.trim() !== "" && !/^\d+([.,]\d+)?$/.test(v.trim()));
  const submit = async () => {
    setTouched(true);
    if (!wh || invalid) return;
    const payload = lines.filter((l) => toNumber(normDecimal(qty[l.id] ?? "0")) > 0).map((l) => ({ sales_order_line_id: l.id, quantity: normDecimal(qty[l.id]), lot_id: lot[l.id] || null }));
    if (!payload.length) {
      setErr({ message: "Indiquez au moins une quantité à livrer.", lines: [] });
      return;
    }
    setErr(null);
    try {
      await ship.mutateAsync({ warehouse_id: wh, carrier: carrier || null, vehicle: vehicle || null, lines: payload });
      onOpenChange(false);
    } catch (ex) {
      setErr(describeError(ex));
    }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={`Livrer la commande ${order.number}`} description="Seuls les lots libérés peuvent être livrés. Sans lot choisi : FEFO." size="lg" footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button onClick={submit} loading={ship.isPending}>Enregistrer la livraison</Button></>}>
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <Field id="sh-wh" label="Entrepôt d'expédition" required error={touched && !wh ? "Champ obligatoire" : undefined}><Select id="sh-wh" value={wh} onChange={(e) => setWh(e.target.value)} options={namedOptions(whs.data)} placeholder="— Sélectionner —" /></Field>
          <Field id="sh-car" label="Transporteur"><Input id="sh-car" value={carrier} onChange={(e) => setCarrier(e.target.value)} /></Field>
          <Field id="sh-veh" label="Véhicule"><Input id="sh-veh" value={vehicle} onChange={(e) => setVehicle(e.target.value)} /></Field>
        </div>
        {lines.map((l) => {
          const item = items.get(l.item_id);
          const lotOpts = (balances.data ?? []).filter((b) => b.item_id === l.item_id && b.quality_status === "released").map((b) => ({ value: b.lot_id, label: balanceLabel(b) }));
          return (
            <div key={l.id} className="grid items-end gap-2 rounded-md border border-slate-100 p-2 sm:grid-cols-[2fr_1fr_2fr]">
              <p className="text-sm"><span className="font-medium">{item?.name ?? "—"}</span><br /><span className="text-xs text-slate-500">Reste à livrer : {formatQty(toNumber(l.quantity) - toNumber(l.shipped_quantity), item?.base_unit_code)}</span></p>
              <Field id={`sh-q-${l.id}`} label="Quantité"><Input id={`sh-q-${l.id}`} inputMode="decimal" value={qty[l.id] ?? ""} onChange={(e) => setQty((x) => ({ ...x, [l.id]: e.target.value }))} /></Field>
              <Field id={`sh-l-${l.id}`} label="Lot"><Select id={`sh-l-${l.id}`} value={lot[l.id] ?? ""} onChange={(e) => setLot((x) => ({ ...x, [l.id]: e.target.value }))} options={lotOpts} placeholder={wh ? "Automatique (FEFO)" : "Choisissez l'entrepôt"} /></Field>
            </div>
          );
        })}
        {err && <ServerError error={err} />}
      </div>
    </Dialog>
  );
}

export default function SalesOrderDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can, currency } = useAuth();
  const q = useQuery({ queryKey: ["sales", "orders", id], queryFn: () => api.get<SalesOrderOut>(`/sales/orders/${id}`) });
  const customers = useById(useCustomers().data);
  const items = useById(useItems().data);
  const [dialog, setDialog] = useState<null | "confirm" | "cancel" | "ship">(null);
  const act = useAction((a: "confirm" | "cancel") => api.post(`/sales/orders/${id}/${a}`), { success: "Commande mise à jour", invalidate: [["sales"]] });
  if (q.isLoading) return <PageSkeleton />;
  if (q.error || !q.data) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const o = q.data;
  const w = can("sales.write");
  return (
    <>
      <PageHeader title={`Commande ${o.number}`} description={`${customers.get(o.customer_id)?.name ?? "—"} · ${formatDate(o.order_date)}${o.requested_date ? ` · livraison souhaitée ${formatDate(o.requested_date)}` : ""}`} back={{ href: "/sales", label: "Commandes" }}
        actions={<>
          <StatusBadge status={o.status} />
          {w && o.status === "draft" && <Button onClick={() => setDialog("confirm")}>Confirmer</Button>}
          {w && ["confirmed", "partially_shipped"].includes(o.status) && <Button onClick={() => setDialog("ship")}>Livrer</Button>}
          {w && ["draft", "confirmed"].includes(o.status) && <Button variant="outline" className="text-danger" onClick={() => setDialog("cancel")}>Annuler</Button>}
        </>} />
      <Card>
        <CardHeader title="Lignes" description={o.notes ?? undefined} />
        <Table>
          <THead><tr><TH>Produit</TH><TH className="text-right">Quantité</TH><TH className="text-right">Livré</TH><TH className="text-right">Prix unitaire</TH><TH className="text-right">Remise</TH><TH className="text-right">Total HT</TH></tr></THead>
          <TBody>
            {o.lines.map((l) => {
              const it = items.get(l.item_id);
              const total = toNumber(l.quantity) * toNumber(l.unit_price) * (1 - toNumber(l.discount_pct) / 100);
              return <TR key={l.id}><TD>{it?.name ?? "—"}</TD><TD className="text-right">{formatQty(l.quantity, it?.base_unit_code)}</TD><TD className="text-right">{formatQty(l.shipped_quantity, it?.base_unit_code)}</TD><TD className="text-right">{formatMoney(l.unit_price, currency)}</TD><TD className="text-right">{formatPct(l.discount_pct)}</TD><TD className="text-right">{formatMoney(total, currency)}</TD></TR>;
            })}
            <TR><TD colSpan={5} className="text-right font-semibold">Total HT</TD><TD className="text-right font-semibold">{formatMoney(o.total_amount, currency)}</TD></TR>
          </TBody>
        </Table>
      </Card>
      <ShipDialog order={o} open={dialog === "ship"} onOpenChange={(v) => setDialog(v ? "ship" : null)} />
      <ConfirmDialog open={dialog === "confirm"} onOpenChange={(v) => setDialog(v ? "confirm" : null)} title={`Confirmer la commande ${o.number}`} confirmLabel="Confirmer" loading={act.isPending} onConfirm={async () => { await act.mutateAsync("confirm"); setDialog(null); }} />
      <ConfirmDialog open={dialog === "cancel"} onOpenChange={(v) => setDialog(v ? "cancel" : null)} title={`Annuler la commande ${o.number}`} tone="danger" confirmLabel="Annuler la commande" loading={act.isPending} onConfirm={async () => { await act.mutateAsync("cancel"); setDialog(null); }} />
    </>
  );
}
