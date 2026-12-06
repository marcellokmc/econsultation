"use client";

import { useEffect, useState } from "react";
import { useFieldArray, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Plus, Trash2 } from "lucide-react";
import { Button, Dialog, Field, Input, Select, Textarea } from "@/components/ui";
import { ServerError } from "@/components/forms/form-dialog";
import { api, describeError } from "@/lib/api";
import { itemOptions, namedOptions, useAction, useCustomers, useItems } from "@/lib/hooks";
import type { SalesOrderOut } from "@/lib/schemas";
import { decimalString, normDecimal, requiredString } from "@/lib/validation";
import { nn, todayIso } from "@/lib/utils";

const schema = z.object({
  customer_id: requiredString(),
  order_date: z.string(),
  requested_date: z.string(),
  notes: z.string(),
  lines: z.array(z.object({ item_id: requiredString(), quantity: decimalString({ positive: true }), unit_price: decimalString({ required: false, min: 0 }), discount_pct: decimalString({ required: false, min: 0 }) })).min(1),
});
type Values = z.infer<typeof schema>;
const emptyLine = () => ({ item_id: "", quantity: "", unit_price: "", discount_pct: "" });

export function SalesOrderDialog({ open, onOpenChange, onCreated }: { open: boolean; onOpenChange: (o: boolean) => void; onCreated?: (o: SalesOrderOut) => void }) {
  const items = useItems();
  const customers = useCustomers();
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { customer_id: "", order_date: todayIso(), requested_date: "", notes: "", lines: [emptyLine()] } });
  const { fields, append, remove } = useFieldArray({ control: form.control, name: "lines" });
  const [err, setErr] = useState<{ message: string; lines: string[] } | null>(null);
  const create = useAction((b: Record<string, unknown>) => api.post<SalesOrderOut>("/sales/orders", b), { success: (o) => `Commande ${o.number} créée`, invalidate: [["sales"]], onSuccess: (o) => onCreated?.(o) });
  useEffect(() => {
    if (open) {
      form.reset({ customer_id: "", order_date: todayIso(), requested_date: "", notes: "", lines: [emptyLine()] });
      setErr(null);
    }
  }, [open, form]);
  const e = form.formState.errors;
  const submit = form.handleSubmit(async (v) => {
    setErr(null);
    try {
      await create.mutateAsync({ customer_id: v.customer_id, order_date: nn(v.order_date), requested_date: nn(v.requested_date), notes: nn(v.notes), lines: v.lines.map((l) => ({ item_id: l.item_id, quantity: normDecimal(l.quantity), unit_price: l.unit_price.trim() ? normDecimal(l.unit_price) : null, discount_pct: l.discount_pct.trim() ? normDecimal(l.discount_pct) : "0" })) });
      onOpenChange(false);
    } catch (ex) {
      setErr(describeError(ex));
    }
  });
  const products = (items.data ?? []).filter((i) => i.kind === "finished_product" || i.kind === "semi_finished" || i.sale_price !== null);
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Nouvelle commande client" description="Prix vide : tarif client ou prix de vente de l'article." size="lg" footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button type="submit" form="so-form" loading={form.formState.isSubmitting}>Créer</Button></>}>
      <form id="so-form" onSubmit={submit} noValidate className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <Field id="so-cust" label="Client" required error={e.customer_id?.message}><Select id="so-cust" options={namedOptions(customers.data)} placeholder="— Sélectionner —" {...form.register("customer_id")} /></Field>
          <Field id="so-date" label="Date de commande"><Input id="so-date" type="date" {...form.register("order_date")} /></Field>
          <Field id="so-req" label="Livraison souhaitée"><Input id="so-req" type="date" {...form.register("requested_date")} /></Field>
        </div>
        {fields.map((f, i) => (
          <div key={f.id} className="grid items-end gap-2 sm:grid-cols-[2fr_1fr_1fr_1fr_auto]">
            <Field id={`so-${i}-item`} label="Produit" required error={e.lines?.[i]?.item_id?.message}><Select id={`so-${i}-item`} options={itemOptions(products)} placeholder="— Produit —" {...form.register(`lines.${i}.item_id`)} /></Field>
            <Field id={`so-${i}-qty`} label="Quantité" required error={e.lines?.[i]?.quantity?.message}><Input id={`so-${i}-qty`} inputMode="decimal" {...form.register(`lines.${i}.quantity`)} /></Field>
            <Field id={`so-${i}-price`} label="Prix unitaire" error={e.lines?.[i]?.unit_price?.message}><Input id={`so-${i}-price`} inputMode="decimal" placeholder="Tarif" {...form.register(`lines.${i}.unit_price`)} /></Field>
            <Field id={`so-${i}-disc`} label="Remise (%)" error={e.lines?.[i]?.discount_pct?.message}><Input id={`so-${i}-disc`} inputMode="decimal" {...form.register(`lines.${i}.discount_pct`)} /></Field>
            <Button variant="ghost" size="icon" aria-label={`Supprimer la ligne ${i + 1}`} disabled={fields.length === 1} onClick={() => remove(i)}><Trash2 className="h-4 w-4" aria-hidden /></Button>
          </div>
        ))}
        <Button size="sm" variant="outline" onClick={() => append(emptyLine())}><Plus className="h-4 w-4" aria-hidden /> Ajouter une ligne</Button>
        <Field id="so-notes" label="Notes"><Textarea id="so-notes" rows={2} {...form.register("notes")} /></Field>
        {err && <ServerError error={err} />}
      </form>
    </Dialog>
  );
}
