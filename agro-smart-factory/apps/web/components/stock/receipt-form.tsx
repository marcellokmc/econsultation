"use client";

import { useState } from "react";
import { useFieldArray, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Plus, Trash2 } from "lucide-react";
import { Button, Card, CardContent, CardHeader, Field, Input, Select, Textarea, type SelectOption } from "@/components/ui";
import { ServerError } from "@/components/forms/form-dialog";
import { describeError } from "@/lib/api";
import { emptyReceiptLine, receiptSchema, toReceiptBody, type ReceiptFormValues } from "./receipt-schema";

export interface ReceiptFormProps {
  suppliers: SelectOption[];
  warehouses: SelectOption[];
  items: SelectOption[];
  units: SelectOption[];
  onSubmit: (body: ReturnType<typeof toReceiptBody>) => Promise<void>;
}

export function ReceiptForm({ suppliers, warehouses, items, units, onSubmit }: ReceiptFormProps) {
  const form = useForm<ReceiptFormValues>({
    resolver: zodResolver(receiptSchema),
    defaultValues: { supplier_id: "", warehouse_id: "", delivery_note_ref: "", notes: "", lines: [emptyReceiptLine()] },
  });
  const { fields, append, remove } = useFieldArray({ control: form.control, name: "lines" });
  const [err, setErr] = useState<{ message: string; lines: string[] } | null>(null);
  const e = form.formState.errors;
  const submit = form.handleSubmit(async (v) => {
    setErr(null);
    try {
      await onSubmit(toReceiptBody(v));
      form.reset({ supplier_id: v.supplier_id, warehouse_id: v.warehouse_id, delivery_note_ref: "", notes: "", lines: [emptyReceiptLine()] });
    } catch (ex) {
      setErr(describeError(ex));
    }
  });
  const inv = (m?: string) => (m ? { "aria-invalid": true as const } : {});
  return (
    <form onSubmit={submit} noValidate className="space-y-4" aria-label="Nouvelle réception">
      <Card>
        <CardHeader title="En-tête" />
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Field id="rc-supplier" label="Fournisseur" required error={e.supplier_id?.message}>
            <Select id="rc-supplier" options={suppliers} placeholder="— Sélectionner —" {...inv(e.supplier_id?.message)} {...form.register("supplier_id")} />
          </Field>
          <Field id="rc-warehouse" label="Entrepôt de réception" required error={e.warehouse_id?.message}>
            <Select id="rc-warehouse" options={warehouses} placeholder="— Sélectionner —" {...inv(e.warehouse_id?.message)} {...form.register("warehouse_id")} />
          </Field>
          <Field id="rc-bl" label="N° bon de livraison">
            <Input id="rc-bl" {...form.register("delivery_note_ref")} />
          </Field>
          <Field id="rc-notes" label="Notes">
            <Textarea id="rc-notes" rows={1} {...form.register("notes")} />
          </Field>
        </CardContent>
      </Card>
      <Card>
        <CardHeader title="Lignes" description="Quantités dans l'unité choisie (unité de base de l'article par défaut)." actions={<Button size="sm" variant="outline" onClick={() => append(emptyReceiptLine())}><Plus className="h-4 w-4" aria-hidden /> Ajouter une ligne</Button>} />
        <CardContent className="space-y-3">
          {typeof e.lines?.message === "string" && <p className="text-sm text-danger" role="alert">{e.lines.message}</p>}
          {fields.map((f, i) => {
            const le = e.lines?.[i];
            return (
              <fieldset key={f.id} className="grid gap-3 rounded-md border border-slate-200 p-3 sm:grid-cols-2 lg:grid-cols-8">
                <legend className="px-1 text-xs font-semibold text-slate-500">Ligne {i + 1}</legend>
                <Field id={`rc-l${i}-item`} label="Article" required error={le?.item_id?.message} className="lg:col-span-2">
                  <Select id={`rc-l${i}-item`} options={items} placeholder="— Article —" {...inv(le?.item_id?.message)} {...form.register(`lines.${i}.item_id`)} />
                </Field>
                <Field id={`rc-l${i}-qty`} label="Quantité" required error={le?.quantity?.message}>
                  <Input id={`rc-l${i}-qty`} inputMode="decimal" {...inv(le?.quantity?.message)} {...form.register(`lines.${i}.quantity`)} />
                </Field>
                <Field id={`rc-l${i}-unit`} label="Unité">
                  <Select id={`rc-l${i}-unit`} options={units} placeholder="Unité de base" {...form.register(`lines.${i}.unit_id`)} />
                </Field>
                <Field id={`rc-l${i}-price`} label="Prix unitaire" error={le?.unit_price?.message}>
                  <Input id={`rc-l${i}-price`} inputMode="decimal" {...inv(le?.unit_price?.message)} {...form.register(`lines.${i}.unit_price`)} />
                </Field>
                <Field id={`rc-l${i}-lot`} label="N° lot interne">
                  <Input id={`rc-l${i}-lot`} placeholder="Auto" {...form.register(`lines.${i}.lot_number`)} />
                </Field>
                <Field id={`rc-l${i}-slot`} label="Lot fournisseur">
                  <Input id={`rc-l${i}-slot`} {...form.register(`lines.${i}.supplier_lot_number`)} />
                </Field>
                <div className="flex items-end gap-2">
                  <Field id={`rc-l${i}-exp`} label="Péremption" error={le?.expiry_date?.message} className="flex-1">
                    <Input id={`rc-l${i}-exp`} type="date" {...inv(le?.expiry_date?.message)} {...form.register(`lines.${i}.expiry_date`)} />
                  </Field>
                  <Button variant="ghost" size="icon" aria-label={`Supprimer la ligne ${i + 1}`} disabled={fields.length === 1} onClick={() => remove(i)}>
                    <Trash2 className="h-4 w-4" aria-hidden />
                  </Button>
                </div>
              </fieldset>
            );
          })}
        </CardContent>
      </Card>
      {err && <ServerError error={err} />}
      <div className="flex justify-end">
        <Button type="submit" size="lg" loading={form.formState.isSubmitting}>Enregistrer la réception</Button>
      </div>
    </form>
  );
}
