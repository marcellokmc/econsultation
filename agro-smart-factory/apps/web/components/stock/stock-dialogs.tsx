"use client";

import { useEffect, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery } from "@tanstack/react-query";
import { Button, Dialog, Field, Input, Select } from "@/components/ui";
import { FormDialog, reader, ServerError, type FieldDef } from "@/components/forms/form-dialog";
import { cachedFetch } from "@/lib/offline/cache";
import { api, describeError } from "@/lib/api";
import { itemOptions, namedOptions, useAction, useItems, useWarehouses } from "@/lib/hooks";
import { useOfflineSubmit } from "@/lib/offline/hooks";
import { decimalString, normDecimal, requiredString } from "@/lib/validation";
import type { LotBalance } from "@/lib/types";
import { formatDate, formatQty } from "@/lib/format";
import { label } from "@/lib/i18n/fr";
import { nn } from "@/lib/utils";

const STOCK_KEYS = [["stock"]];

export function useBalances(params: { item_id?: string; warehouse_id?: string } = {}, enabled = true) {
  return useQuery({ queryKey: ["stock", "balances", params], queryFn: () => cachedFetch(`balances:${params.item_id ?? ""}:${params.warehouse_id ?? ""}`, () => api.get<LotBalance[]>("/stock/balances", params)), enabled });
}

export const balanceLabel = (b: LotBalance) => `${b.item_code} · lot ${b.lot_number} · ${b.warehouse_name} · ${formatQty(b.quantity, b.unit)} · ${label(b.quality_status)}${b.expiry_date ? ` · DLC ${formatDate(b.expiry_date)}` : ""}`;

const issueSchema = z.object({ item_id: requiredString(), warehouse_id: requiredString(), lot_id: z.string(), quantity: decimalString({ positive: true }), reason: requiredString() });
type IssueValues = z.infer<typeof issueSchema>;

export function IssueDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const items = useItems();
  const whs = useWarehouses();
  const form = useForm<IssueValues>({ resolver: zodResolver(issueSchema), defaultValues: { item_id: "", warehouse_id: "", lot_id: "", quantity: "", reason: "" } });
  const itemId = form.watch("item_id");
  const whId = form.watch("warehouse_id");
  const balances = useBalances({ item_id: itemId || undefined, warehouse_id: whId || undefined }, open && Boolean(itemId));
  const [err, setErr] = useState<{ message: string; lines: string[] } | null>(null);
  const action = useAction((b: Record<string, unknown>) => api.post("/stock/issues", b), { success: "Sortie de stock enregistrée", invalidate: STOCK_KEYS });
  useEffect(() => {
    if (open) {
      form.reset();
      setErr(null);
    }
  }, [open, form]);
  const e = form.formState.errors;
  const submit = form.handleSubmit(async (v) => {
    setErr(null);
    try {
      await action.mutateAsync({ item_id: v.item_id, warehouse_id: v.warehouse_id, lot_id: nn(v.lot_id), quantity: normDecimal(v.quantity), reason: v.reason.trim() });
      onOpenChange(false);
    } catch (ex) {
      setErr(describeError(ex));
    }
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Sortie de stock" description="Sans lot choisi, la stratégie FEFO/FIFO de l'article s'applique sur les lots libérés." footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button type="submit" form="issue-form" loading={form.formState.isSubmitting}>Enregistrer</Button></>}>
      <form id="issue-form" onSubmit={submit} noValidate className="grid gap-4 sm:grid-cols-2">
        <Field id="is-item" label="Article" required error={e.item_id?.message} className="sm:col-span-2"><Select id="is-item" options={itemOptions(items.data)} placeholder="— Sélectionner —" {...form.register("item_id")} /></Field>
        <Field id="is-wh" label="Entrepôt" required error={e.warehouse_id?.message}><Select id="is-wh" options={namedOptions(whs.data)} placeholder="— Sélectionner —" {...form.register("warehouse_id")} /></Field>
        <Field id="is-qty" label="Quantité (unité de base)" required error={e.quantity?.message}><Input id="is-qty" inputMode="decimal" {...form.register("quantity")} /></Field>
        <Field id="is-lot" label="Lot (facultatif)" className="sm:col-span-2"><Select id="is-lot" options={(balances.data ?? []).map((b) => ({ value: b.lot_id, label: balanceLabel(b) }))} placeholder="Automatique (FEFO/FIFO)" {...form.register("lot_id")} /></Field>
        <Field id="is-reason" label="Motif" required error={e.reason?.message} className="sm:col-span-2"><Input id="is-reason" {...form.register("reason")} /></Field>
        {err && <div className="sm:col-span-2"><ServerError error={err} /></div>}
      </form>
    </Dialog>
  );
}

const transferSchema = z.object({ balance: requiredString(), to_warehouse_id: requiredString(), quantity: decimalString({ positive: true }), reason: z.string() }).refine((v) => !v.balance.endsWith(`|${v.to_warehouse_id}`), { path: ["to_warehouse_id"], message: "Choisissez un entrepôt différent" });
type TransferValues = z.infer<typeof transferSchema>;

export function TransferDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const whs = useWarehouses();
  const balances = useBalances({}, open);
  const form = useForm<TransferValues>({ resolver: zodResolver(transferSchema), defaultValues: { balance: "", to_warehouse_id: "", quantity: "", reason: "" } });
  const [err, setErr] = useState<{ message: string; lines: string[] } | null>(null);
  const submitOffline = useOfflineSubmit();
  const action = useAction((b: Record<string, unknown>) => api.post("/stock/transfers", b), { success: "Transfert enregistré", invalidate: STOCK_KEYS });
  useEffect(() => {
    if (open) {
      form.reset();
      setErr(null);
    }
  }, [open, form]);
  const e = form.formState.errors;
  const submit = form.handleSubmit(async (v) => {
    setErr(null);
    const [lot_id, from_warehouse_id] = v.balance.split("|");
    const body = { lot_id, from_warehouse_id, to_warehouse_id: v.to_warehouse_id, quantity: normDecimal(v.quantity), reason: nn(v.reason) };
    try {
      await submitOffline("stock.transfer", body, () => action.mutateAsync(body), "Transfert de stock");
      onOpenChange(false);
    } catch (ex) {
      setErr(describeError(ex));
    }
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Transfert entre entrepôts" footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button type="submit" form="transfer-form" loading={form.formState.isSubmitting}>Transférer</Button></>}>
      <form id="transfer-form" onSubmit={submit} noValidate className="grid gap-4 sm:grid-cols-2">
        <Field id="tr-bal" label="Lot à transférer (entrepôt d'origine)" required error={e.balance?.message} className="sm:col-span-2">
          <Select id="tr-bal" options={(balances.data ?? []).map((b) => ({ value: `${b.lot_id}|${b.warehouse_id}`, label: balanceLabel(b) }))} placeholder={balances.isLoading ? "Chargement…" : "— Sélectionner —"} {...form.register("balance")} />
        </Field>
        <Field id="tr-to" label="Entrepôt de destination" required error={e.to_warehouse_id?.message}><Select id="tr-to" options={namedOptions(whs.data)} placeholder="— Sélectionner —" {...form.register("to_warehouse_id")} /></Field>
        <Field id="tr-qty" label="Quantité" required error={e.quantity?.message}><Input id="tr-qty" inputMode="decimal" {...form.register("quantity")} /></Field>
        <Field id="tr-reason" label="Motif" className="sm:col-span-2"><Input id="tr-reason" {...form.register("reason")} /></Field>
        {err && <div className="sm:col-span-2"><ServerError error={err} /></div>}
      </form>
    </Dialog>
  );
}

export function OpeningDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const items = useItems();
  const whs = useWarehouses();
  const action = useAction((b: Record<string, unknown>) => api.post("/stock/opening-balances", b), { success: "Stock initial enregistré", invalidate: STOCK_KEYS });
  const fields = useMemo<FieldDef[]>(
    () => [
      { name: "item_id", label: "Article", type: "select", required: true, options: itemOptions(items.data), wide: true },
      { name: "warehouse_id", label: "Entrepôt", type: "select", required: true, options: namedOptions(whs.data) },
      { name: "quantity", label: "Quantité (unité de base)", type: "number", required: true, positive: true },
      { name: "lot_number", label: "N° de lot", placeholder: "Automatique" },
      { name: "expiry_date", label: "Date de péremption", type: "date" },
      { name: "unit_cost", label: "Coût unitaire", type: "number", min: 0, hint: "Par défaut : coût standard de l'article" },
    ],
    [items.data, whs.data],
  );
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="Saisie du stock initial" description="Reprise des stocks existants lors du démarrage. Le lot est créé au statut libéré." fields={fields}
      onSubmit={async (v) => {
        const r = reader(v);
        await action.mutateAsync({ item_id: r.str("item_id"), warehouse_id: r.str("warehouse_id"), quantity: r.num("quantity"), lot_number: r.opt("lot_number"), expiry_date: r.opt("expiry_date"), unit_cost: r.num("unit_cost") });
      }} />
  );
}
