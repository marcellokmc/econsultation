"use client";

import { useEffect, useState } from "react";
import { useFieldArray, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Plus, Trash2 } from "lucide-react";
import { Button, Dialog, Field, Input, Select } from "@/components/ui";
import { ServerError } from "@/components/forms/form-dialog";
import { useHaccpPoints } from "@/components/quality-hooks";
import { api, describeError } from "@/lib/api";
import { itemOptions, useAction, useItems } from "@/lib/hooks";
import type { PlanOut } from "@/lib/schemas";
import { decimalString, normDecimal, requiredString } from "@/lib/validation";
import { ENUMS, enumOptions } from "@/lib/i18n/fr";
import { nn } from "@/lib/utils";

const cp = z.object({ name: requiredString(), value_type: requiredString(), unit: z.string(), min_value: decimalString({ required: false }), max_value: decimalString({ required: false }), expected_bool: z.string(), is_critical: z.boolean(), haccp_point_id: z.string() });
const schema = z.object({ code: requiredString(), name: requiredString(), stage: requiredString(), item_id: z.string(), is_active: z.boolean(), checkpoints: z.array(cp).min(1, "Au moins un point de contrôle") });
type Values = z.infer<typeof schema>;
const emptyCp = (): Values["checkpoints"][number] => ({ name: "", value_type: "numeric", unit: "", min_value: "", max_value: "", expected_bool: "", is_critical: false, haccp_point_id: "" });

export function PlanDialog({ open, onOpenChange, plan }: { open: boolean; onOpenChange: (o: boolean) => void; plan: PlanOut | null }) {
  const items = useItems();
  const points = useHaccpPoints();
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { code: "", name: "", stage: "reception", item_id: "", is_active: true, checkpoints: [emptyCp()] } });
  const { fields, append, remove } = useFieldArray({ control: form.control, name: "checkpoints" });
  const [err, setErr] = useState<{ message: string; lines: string[] } | null>(null);
  const save = useAction((b: Record<string, unknown>) => (plan ? api.put(`/quality/plans/${plan.id}`, b) : api.post("/quality/plans", b)), { success: "Plan de contrôle enregistré", invalidate: [["quality", "plans"]] });
  useEffect(() => {
    if (!open) return;
    setErr(null);
    form.reset(
      plan
        ? { code: plan.code, name: plan.name, stage: plan.stage, item_id: plan.item_id ?? "", is_active: plan.is_active, checkpoints: plan.checkpoints.map((c) => ({ name: c.name, value_type: c.value_type, unit: c.unit ?? "", min_value: c.min_value ?? "", max_value: c.max_value ?? "", expected_bool: c.expected_bool === null ? "" : String(c.expected_bool), is_critical: c.is_critical, haccp_point_id: c.haccp_point_id ?? "" })) }
        : { code: "", name: "", stage: "reception", item_id: "", is_active: true, checkpoints: [emptyCp()] },
    );
  }, [open, plan, form]);
  const e = form.formState.errors;
  const watch = form.watch("checkpoints");
  const submit = form.handleSubmit(async (v) => {
    setErr(null);
    try {
      await save.mutateAsync({
        code: v.code.trim(), name: v.name.trim(), stage: v.stage, item_id: nn(v.item_id), is_active: v.is_active,
        checkpoints: v.checkpoints.map((c) => ({ name: c.name.trim(), value_type: c.value_type, unit: nn(c.unit), min_value: c.min_value.trim() ? normDecimal(c.min_value) : null, max_value: c.max_value.trim() ? normDecimal(c.max_value) : null, expected_bool: c.expected_bool === "" ? null : c.expected_bool === "true", is_critical: c.is_critical, haccp_point_id: nn(c.haccp_point_id) })),
      });
      onOpenChange(false);
    } catch (ex) {
      setErr(describeError(ex));
    }
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={plan ? `Modifier le plan ${plan.code}` : "Nouveau plan de contrôle"} description={plan?.status === "validated" ? "Modifier un plan validé le repasse en brouillon." : undefined} size="xl"
      footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button type="submit" form="plan-form" loading={form.formState.isSubmitting}>Enregistrer</Button></>}>
      <form id="plan-form" onSubmit={submit} noValidate className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-4">
          <Field id="pl-code" label="Code" required error={e.code?.message}><Input id="pl-code" {...form.register("code")} /></Field>
          <Field id="pl-name" label="Nom" required error={e.name?.message}><Input id="pl-name" {...form.register("name")} /></Field>
          <Field id="pl-stage" label="Étape" required><Select id="pl-stage" options={enumOptions(ENUMS.planStage)} {...form.register("stage")} /></Field>
          <Field id="pl-item" label="Article (vide = tous)"><Select id="pl-item" options={itemOptions(items.data)} placeholder="Tous les articles" {...form.register("item_id")} /></Field>
        </div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-brand-green" {...form.register("is_active")} /> Plan actif</label>
        <fieldset className="space-y-2">
          <legend className="text-sm font-semibold">Points de contrôle</legend>
          {typeof e.checkpoints?.message === "string" && <p role="alert" className="text-sm text-danger">{e.checkpoints.message}</p>}
          {fields.map((f, i) => {
            const type = watch?.[i]?.value_type ?? "numeric";
            return (
              <div key={f.id} className="grid items-end gap-2 rounded-md border border-slate-100 p-2 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr_1fr_1.5fr_auto_auto]">
                <Field id={`cp-${i}-name`} label="Nom" required error={e.checkpoints?.[i]?.name?.message}><Input id={`cp-${i}-name`} {...form.register(`checkpoints.${i}.name`)} /></Field>
                <Field id={`cp-${i}-type`} label="Type"><Select id={`cp-${i}-type`} options={enumOptions(ENUMS.valueType)} {...form.register(`checkpoints.${i}.value_type`)} /></Field>
                {type === "numeric" ? (
                  <>
                    <Field id={`cp-${i}-unit`} label="Unité"><Input id={`cp-${i}-unit`} {...form.register(`checkpoints.${i}.unit`)} /></Field>
                    <Field id={`cp-${i}-min`} label="Min." error={e.checkpoints?.[i]?.min_value?.message}><Input id={`cp-${i}-min`} inputMode="decimal" {...form.register(`checkpoints.${i}.min_value`)} /></Field>
                    <Field id={`cp-${i}-max`} label="Max." error={e.checkpoints?.[i]?.max_value?.message}><Input id={`cp-${i}-max`} inputMode="decimal" {...form.register(`checkpoints.${i}.max_value`)} /></Field>
                  </>
                ) : type === "boolean" ? (
                  <Field id={`cp-${i}-exp`} label="Réponse attendue" className="lg:col-span-3"><Select id={`cp-${i}-exp`} options={[{ value: "true", label: "Oui" }, { value: "false", label: "Non" }]} placeholder="—" {...form.register(`checkpoints.${i}.expected_bool`)} /></Field>
                ) : (
                  <p className="text-xs text-slate-500 lg:col-span-3">Saisie libre, conformité indiquée par le contrôleur.</p>
                )}
                <Field id={`cp-${i}-haccp`} label="Point HACCP lié"><Select id={`cp-${i}-haccp`} options={(points.data ?? []).map((p) => ({ value: p.id, label: p.code }))} placeholder="—" {...form.register(`checkpoints.${i}.haccp_point_id`)} /></Field>
                <label className="flex items-center gap-1 pb-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-brand-green" {...form.register(`checkpoints.${i}.is_critical`)} /> Critique</label>
                <Button variant="ghost" size="icon" aria-label={`Supprimer le point ${i + 1}`} disabled={fields.length === 1} onClick={() => remove(i)}><Trash2 className="h-4 w-4" aria-hidden /></Button>
              </div>
            );
          })}
          <Button size="sm" variant="outline" onClick={() => append(emptyCp())}><Plus className="h-4 w-4" aria-hidden /> Ajouter un point de contrôle</Button>
        </fieldset>
        {err && <ServerError error={err} />}
      </form>
    </Dialog>
  );
}
