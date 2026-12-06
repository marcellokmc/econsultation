"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, Dialog, Field, Input, Select, Textarea } from "@/components/ui";
import { ServerError } from "@/components/forms/form-dialog";
import { isOutOfLimits, usePlans } from "@/components/quality-hooks";
import { api, describeError } from "@/lib/api";
import { useAction, useById, useItems } from "@/lib/hooks";
import { useOfflineSubmit } from "@/lib/offline/hooks";
import type { CheckOut, LotOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { normDecimal } from "@/lib/validation";
import { formatNumber } from "@/lib/format";
import { label } from "@/lib/i18n/fr";
import { cn } from "@/lib/utils";

interface Answer {
  numeric: string;
  bool: string;
  text: string;
  conform: string;
}

/** Dynamic form built from the selected control plan's checkpoints. */
export function CheckDialog({ open, onOpenChange, presetLotId }: { open: boolean; onOpenChange: (o: boolean) => void; presetLotId?: string }) {
  const plans = usePlans();
  const items = useById(useItems().data);
  const lots = useQuery({ queryKey: ["stock", "lots", "recent"], queryFn: () => api.get<Page<LotOut>>("/stock/lots", { page_size: 200 }), enabled: open, select: (p) => p.items });
  const submitOffline = useOfflineSubmit();
  const [planId, setPlanId] = useState("");
  const [lotId, setLotId] = useState("");
  const [notes, setNotes] = useState("");
  const [answers, setAnswers] = useState<Record<string, Answer>>({});
  const [touched, setTouched] = useState(false);
  const [err, setErr] = useState<{ message: string; lines: string[] } | null>(null);
  const [saving, setSaving] = useState(false);
  const create = useAction((b: Record<string, unknown>) => api.post<CheckOut>("/quality/checks", b), { success: (c) => `Contrôle enregistré : ${label(c.result)}`, invalidate: [["quality"]] });
  useEffect(() => {
    if (open) {
      setPlanId("");
      setLotId(presetLotId ?? "");
      setNotes("");
      setAnswers({});
      setTouched(false);
      setErr(null);
    }
  }, [open, presetLotId]);
  const activePlans = (plans.data ?? []).filter((p) => p.is_active && p.status === "validated");
  const plan = activePlans.find((p) => p.id === planId);
  const ans = (id: string): Answer => answers[id] ?? { numeric: "", bool: "", text: "", conform: "" };
  const set = (id: string, patch: Partial<Answer>) => setAnswers((a) => ({ ...a, [id]: { ...ans(id), ...patch } }));
  const missing = plan
    ? plan.checkpoints.filter((c) => {
        const a = ans(c.id);
        if (c.value_type === "numeric") return !/^-?\d+([.,]\d+)?$/.test(a.numeric.trim());
        if (c.value_type === "boolean") return a.bool === "";
        return a.text.trim() === "" || a.conform === "";
      })
    : [];
  const submit = async () => {
    setTouched(true);
    if (!plan || missing.length) return;
    setErr(null);
    setSaving(true);
    const body = {
      plan_id: plan.id,
      lot_id: lotId || null,
      performed_at: new Date().toISOString(),
      notes: notes.trim() || null,
      results: plan.checkpoints.map((c) => {
        const a = ans(c.id);
        if (c.value_type === "numeric") return { checkpoint_id: c.id, numeric_value: normDecimal(a.numeric) };
        if (c.value_type === "boolean") return { checkpoint_id: c.id, bool_value: a.bool === "true" };
        return { checkpoint_id: c.id, text_value: a.text.trim(), is_conform: a.conform === "true" };
      }),
    };
    try {
      await submitOffline("quality.check", body, () => create.mutateAsync(body), `Contrôle ${plan.code}`);
      onOpenChange(false);
    } catch (ex) {
      setErr(describeError(ex));
    } finally {
      setSaving(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Nouveau contrôle qualité" size="lg" footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button onClick={submit} loading={saving} disabled={!plan}>Enregistrer le contrôle</Button></>}>
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="ck-plan" label="Plan de contrôle (validé)" required error={touched && !plan ? "Champ obligatoire" : undefined}>
            <Select id="ck-plan" value={planId} onChange={(e) => { setPlanId(e.target.value); setAnswers({}); }} options={activePlans.map((p) => ({ value: p.id, label: `${p.code} — ${p.name} (${label(p.stage)})` }))} placeholder="— Sélectionner —" />
          </Field>
          <Field id="ck-lot" label="Lot contrôlé">
            <Select id="ck-lot" value={lotId} onChange={(e) => setLotId(e.target.value)} options={(lots.data ?? []).filter((l) => !plan?.item_id || l.item_id === plan.item_id).map((l) => ({ value: l.id, label: `${l.lot_number} · ${items.get(l.item_id)?.name ?? ""} · ${label(l.quality_status)}` }))} placeholder="Aucun lot" />
          </Field>
        </div>
        {plan?.checkpoints.map((c) => {
          const a = ans(c.id);
          const id = `ck-${c.id}`;
          const miss = touched && missing.includes(c);
          if (c.value_type === "numeric") {
            const out = isOutOfLimits(a.numeric, c.min_value, c.max_value);
            return (
              <Field key={c.id} id={id} label={`${c.name}${c.unit ? ` (${c.unit})` : ""}${c.is_critical ? " — critique" : ""}`} required error={miss ? "Valeur numérique requise" : undefined} hint={c.min_value || c.max_value ? `Plage : ${formatNumber(c.min_value)} – ${formatNumber(c.max_value)}` : undefined}>
                <Input id={id} inputMode="decimal" value={a.numeric} onChange={(e) => set(c.id, { numeric: e.target.value })} aria-invalid={miss || out === true} className={cn(out === true && "border-danger bg-red-50", out === false && "border-brand-green")} />
                {out === true && <p className="mt-1 text-xs font-medium text-danger">Hors spécification</p>}
              </Field>
            );
          }
          if (c.value_type === "boolean") {
            const bad = a.bool !== "" && c.expected_bool !== null && (a.bool === "true") !== c.expected_bool;
            return (
              <Field key={c.id} id={id} label={`${c.name}${c.is_critical ? " — critique" : ""}`} required error={miss ? "Réponse requise" : undefined} hint={c.expected_bool !== null ? `Attendu : ${c.expected_bool ? "Oui" : "Non"}` : undefined}>
                <Select id={id} value={a.bool} onChange={(e) => set(c.id, { bool: e.target.value })} options={[{ value: "true", label: "Oui" }, { value: "false", label: "Non" }]} placeholder="—" className={cn(bad && "border-danger bg-red-50")} />
              </Field>
            );
          }
          return (
            <div key={c.id} className="grid gap-2 sm:grid-cols-[2fr_1fr]">
              <Field id={id} label={c.name} required error={miss ? "Observation et conformité requises" : undefined}><Input id={id} value={a.text} onChange={(e) => set(c.id, { text: e.target.value })} /></Field>
              <Field id={`${id}-c`} label="Conforme ?"><Select id={`${id}-c`} value={a.conform} onChange={(e) => set(c.id, { conform: e.target.value })} options={[{ value: "true", label: "Conforme" }, { value: "false", label: "Non conforme" }]} placeholder="—" /></Field>
            </div>
          );
        })}
        {plan && <Field id="ck-notes" label="Notes"><Textarea id="ck-notes" value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} /></Field>}
        {!plans.isLoading && activePlans.length === 0 && <p className="text-sm text-slate-500">Aucun plan de contrôle validé et actif.</p>}
        {err && <ServerError error={err} />}
      </div>
    </Dialog>
  );
}
