"use client";

import { useEffect, useState } from "react";
import { useFieldArray, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Plus, Trash2 } from "lucide-react";
import { Button, Dialog, Field, Input, Select, Textarea } from "@/components/ui";
import { ServerError } from "@/components/forms/form-dialog";
import { api, describeError } from "@/lib/api";
import { itemOptions, namedOptions, useAction, useItems, useSuppliers } from "@/lib/hooks";
import { decimalString, normDecimal, requiredString } from "@/lib/validation";
import { nn, todayIso } from "@/lib/utils";

const schema = z.object({
  supplier_id: requiredString(),
  order_date: requiredString(),
  expected_date: z.string(),
  notes: z.string(),
  lines: z.array(z.object({ item_id: requiredString(), quantity: decimalString({ positive: true }), unit_price: decimalString({ min: 0 }) })).min(1),
});
type Values = z.infer<typeof schema>;

export function PurchaseOrderDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const items = useItems();
  const suppliers = useSuppliers();
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { supplier_id: "", order_date: todayIso(), expected_date: "", notes: "", lines: [{ item_id: "", quantity: "", unit_price: "" }] } });
  const { fields, append, remove } = useFieldArray({ control: form.control, name: "lines" });
  const [err, setErr] = useState<{ message: string; lines: string[] } | null>(null);
  const create = useAction((b: Record<string, unknown>) => api.post("/stock/purchase-orders", b), { success: "Commande fournisseur créée", invalidate: [["stock", "purchase-orders"]] });
  useEffect(() => {
    if (open) {
      form.reset({ supplier_id: "", order_date: todayIso(), expected_date: "", notes: "", lines: [{ item_id: "", quantity: "", unit_price: "" }] });
      setErr(null);
    }
  }, [open, form]);
  const e = form.formState.errors;
  const submit = form.handleSubmit(async (v) => {
    setErr(null);
    try {
      await create.mutateAsync({ supplier_id: v.supplier_id, order_date: v.order_date, expected_date: nn(v.expected_date), notes: nn(v.notes), lines: v.lines.map((l) => ({ item_id: l.item_id, quantity: normDecimal(l.quantity), unit_price: normDecimal(l.unit_price) })) });
      onOpenChange(false);
    } catch (ex) {
      setErr(describeError(ex));
    }
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Nouvelle commande fournisseur" size="lg" footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button type="submit" form="po-form" loading={form.formState.isSubmitting}>Créer</Button></>}>
      <form id="po-form" onSubmit={submit} noValidate className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <Field id="po-sup" label="Fournisseur" required error={e.supplier_id?.message}><Select id="po-sup" options={namedOptions(suppliers.data)} placeholder="— Sélectionner —" {...form.register("supplier_id")} /></Field>
          <Field id="po-date" label="Date de commande" required error={e.order_date?.message}><Input id="po-date" type="date" {...form.register("order_date")} /></Field>
          <Field id="po-exp" label="Livraison prévue"><Input id="po-exp" type="date" {...form.register("expected_date")} /></Field>
        </div>
        {fields.map((f, i) => (
          <div key={f.id} className="grid items-end gap-2 sm:grid-cols-[2fr_1fr_1fr_auto]">
            <Field id={`po-${i}-item`} label="Article" required error={e.lines?.[i]?.item_id?.message}><Select id={`po-${i}-item`} options={itemOptions(items.data)} placeholder="— Article —" {...form.register(`lines.${i}.item_id`)} /></Field>
            <Field id={`po-${i}-qty`} label="Quantité (unité de base)" required error={e.lines?.[i]?.quantity?.message}><Input id={`po-${i}-qty`} inputMode="decimal" {...form.register(`lines.${i}.quantity`)} /></Field>
            <Field id={`po-${i}-price`} label="Prix unitaire" required error={e.lines?.[i]?.unit_price?.message}><Input id={`po-${i}-price`} inputMode="decimal" {...form.register(`lines.${i}.unit_price`)} /></Field>
            <Button variant="ghost" size="icon" aria-label={`Supprimer la ligne ${i + 1}`} disabled={fields.length === 1} onClick={() => remove(i)}><Trash2 className="h-4 w-4" aria-hidden /></Button>
          </div>
        ))}
        <Button size="sm" variant="outline" onClick={() => append({ item_id: "", quantity: "", unit_price: "" })}><Plus className="h-4 w-4" aria-hidden /> Ajouter une ligne</Button>
        <Field id="po-notes" label="Notes"><Textarea id="po-notes" rows={2} {...form.register("notes")} /></Field>
        {err && <ServerError error={err} />}
      </form>
    </Dialog>
  );
}
