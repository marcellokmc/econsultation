"use client";

import { useEffect, useState } from "react";
import { useFieldArray, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Plus, Trash2 } from "lucide-react";
import { Button, Dialog, Field, Input, Select, Textarea } from "@/components/ui";
import { ServerError } from "@/components/forms/form-dialog";
import { describeError } from "@/lib/api";
import { itemOptions, toOptions, useItems, useUnits } from "@/lib/hooks";
import { decimalString, normDecimal, requiredString } from "@/lib/validation";
import type { RecipeVersionOut } from "@/lib/schemas";
import { nn } from "@/lib/utils";

const lineSchema = z.object({ item_id: requiredString(), quantity: decimalString({ positive: true }), unit_id: z.string(), loss_pct: decimalString({ required: false, min: 0 }), notes: z.string() });
const schema = z.object({
  code: z.string(),
  name: z.string(),
  product_item_id: z.string(),
  description: z.string(),
  batch_quantity: decimalString({ positive: true }),
  expected_yield_pct: decimalString({ positive: true }),
  instructions: z.string(),
  change_notes: z.string(),
  lines: z.array(lineSchema).min(1, "Au moins un ingrédient"),
});
type Values = z.infer<typeof schema>;

export interface RecipeVersionBody {
  batch_quantity: string;
  expected_yield_pct: string;
  instructions: string | null;
  change_notes: string | null;
  lines: { item_id: string; quantity: string; unit_id: string | null; loss_pct: string; notes: string | null }[];
}
export interface RecipeCreateBody {
  code: string;
  name: string;
  product_item_id: string;
  description: string | null;
  version: RecipeVersionBody;
}

type Mode = { kind: "recipe" } | { kind: "version"; base?: RecipeVersionOut } | { kind: "edit"; base: RecipeVersionOut };

export function RecipeVersionDialog({ open, onOpenChange, mode, onSubmit }: { open: boolean; onOpenChange: (o: boolean) => void; mode: Mode; onSubmit: (body: RecipeCreateBody | RecipeVersionBody) => Promise<void> }) {
  const items = useItems();
  const units = useUnits();
  const products = (items.data ?? []).filter((i) => i.kind === "finished_product" || i.kind === "semi_finished");
  const ingredients = (items.data ?? []).filter((i) => i.kind !== "finished_product");
  const blank: Values = { code: "", name: "", product_item_id: "", description: "", batch_quantity: "", expected_yield_pct: "100", instructions: "", change_notes: "", lines: [{ item_id: "", quantity: "", unit_id: "", loss_pct: "0", notes: "" }] };
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: blank });
  const { fields, append, remove } = useFieldArray({ control: form.control, name: "lines" });
  const [err, setErr] = useState<{ message: string; lines: string[] } | null>(null);
  useEffect(() => {
    if (!open) return;
    setErr(null);
    const base = mode.kind !== "recipe" ? mode.base : undefined;
    form.reset(
      base
        ? { ...blank, batch_quantity: base.batch_quantity, expected_yield_pct: base.expected_yield_pct, instructions: base.instructions ?? "", change_notes: mode.kind === "edit" ? (base.change_notes ?? "") : "", lines: base.lines.map((l) => ({ item_id: l.item_id, quantity: l.quantity, unit_id: l.unit_id, loss_pct: l.loss_pct, notes: l.notes ?? "" })) }
        : blank,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  const e = form.formState.errors;
  const submit = form.handleSubmit(async (v) => {
    if (mode.kind === "recipe") {
      let bad = false;
      if (!v.code.trim()) { form.setError("code", { message: "Champ obligatoire" }); bad = true; }
      if (!v.name.trim()) { form.setError("name", { message: "Champ obligatoire" }); bad = true; }
      if (!v.product_item_id) { form.setError("product_item_id", { message: "Champ obligatoire" }); bad = true; }
      if (bad) return;
    }
    setErr(null);
    const version: RecipeVersionBody = {
      batch_quantity: normDecimal(v.batch_quantity),
      expected_yield_pct: normDecimal(v.expected_yield_pct),
      instructions: nn(v.instructions),
      change_notes: nn(v.change_notes),
      lines: v.lines.map((l) => ({ item_id: l.item_id, quantity: normDecimal(l.quantity), unit_id: nn(l.unit_id), loss_pct: l.loss_pct.trim() ? normDecimal(l.loss_pct) : "0", notes: nn(l.notes) })),
    };
    try {
      await onSubmit(mode.kind === "recipe" ? { code: v.code.trim(), name: v.name.trim(), product_item_id: v.product_item_id, description: nn(v.description), version } : version);
      onOpenChange(false);
    } catch (ex) {
      setErr(describeError(ex));
    }
  });
  const title = mode.kind === "recipe" ? "Nouvelle recette" : mode.kind === "edit" ? `Modifier la version ${mode.base.version} (brouillon)` : "Nouvelle version";
  const unitOpts = toOptions(units.data, (u) => u.id, (u) => u.code);
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={title} description="La version est créée en brouillon : elle doit être approuvée avant utilisation en production." size="xl"
      footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button type="submit" form="recipe-form" loading={form.formState.isSubmitting}>Enregistrer</Button></>}>
      <form id="recipe-form" onSubmit={submit} noValidate className="space-y-4">
        {mode.kind === "recipe" && (
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="rcp-code" label="Code" required error={e.code?.message}><Input id="rcp-code" {...form.register("code")} /></Field>
            <Field id="rcp-name" label="Nom" required error={e.name?.message}><Input id="rcp-name" {...form.register("name")} /></Field>
            <Field id="rcp-prod" label="Produit fabriqué" required error={e.product_item_id?.message}><Select id="rcp-prod" options={itemOptions(products)} placeholder="— Sélectionner —" {...form.register("product_item_id")} /></Field>
            <Field id="rcp-desc" label="Description" className="sm:col-span-3"><Textarea id="rcp-desc" rows={2} {...form.register("description")} /></Field>
          </div>
        )}
        <div className="grid gap-4 sm:grid-cols-3">
          <Field id="rcp-batch" label="Quantité de lot (unité de base du produit)" required error={e.batch_quantity?.message}><Input id="rcp-batch" inputMode="decimal" {...form.register("batch_quantity")} /></Field>
          <Field id="rcp-yield" label="Rendement attendu (%)" required error={e.expected_yield_pct?.message}><Input id="rcp-yield" inputMode="decimal" {...form.register("expected_yield_pct")} /></Field>
          <Field id="rcp-notes" label="Notes de version"><Input id="rcp-notes" {...form.register("change_notes")} /></Field>
        </div>
        <fieldset className="space-y-2">
          <legend className="text-sm font-semibold">Ingrédients et emballages</legend>
          {typeof e.lines?.message === "string" && <p role="alert" className="text-sm text-danger">{e.lines.message}</p>}
          {fields.map((f, i) => (
            <div key={f.id} className="grid items-end gap-2 rounded-md border border-slate-100 p-2 sm:grid-cols-[2fr_1fr_1fr_1fr_1.5fr_auto]">
              <Field id={`rl-${i}-item`} label="Article" required error={e.lines?.[i]?.item_id?.message}><Select id={`rl-${i}-item`} options={itemOptions(ingredients)} placeholder="— Article —" {...form.register(`lines.${i}.item_id`)} /></Field>
              <Field id={`rl-${i}-qty`} label="Quantité" required error={e.lines?.[i]?.quantity?.message}><Input id={`rl-${i}-qty`} inputMode="decimal" {...form.register(`lines.${i}.quantity`)} /></Field>
              <Field id={`rl-${i}-unit`} label="Unité"><Select id={`rl-${i}-unit`} options={unitOpts} placeholder="Base" {...form.register(`lines.${i}.unit_id`)} /></Field>
              <Field id={`rl-${i}-loss`} label="Perte (%)" error={e.lines?.[i]?.loss_pct?.message}><Input id={`rl-${i}-loss`} inputMode="decimal" {...form.register(`lines.${i}.loss_pct`)} /></Field>
              <Field id={`rl-${i}-notes`} label="Notes"><Input id={`rl-${i}-notes`} {...form.register(`lines.${i}.notes`)} /></Field>
              <Button variant="ghost" size="icon" aria-label={`Supprimer l'ingrédient ${i + 1}`} disabled={fields.length === 1} onClick={() => remove(i)}><Trash2 className="h-4 w-4" aria-hidden /></Button>
            </div>
          ))}
          <Button size="sm" variant="outline" onClick={() => append({ item_id: "", quantity: "", unit_id: "", loss_pct: "0", notes: "" })}><Plus className="h-4 w-4" aria-hidden /> Ajouter un ingrédient</Button>
        </fieldset>
        <Field id="rcp-instr" label="Mode opératoire"><Textarea id="rcp-instr" rows={4} {...form.register("instructions")} /></Field>
        {err && <ServerError error={err} />}
      </form>
    </Dialog>
  );
}
