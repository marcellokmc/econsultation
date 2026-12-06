"use client";

/**
 * Config-driven form dialog (React Hook Form + Zod). Used for the many simple CRUD forms; complex forms
 * (receipts, recipes, orders...) are written with useForm/useFieldArray directly.
 */
import { useEffect, useMemo, useState } from "react";
import { useForm, type Resolver } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button, Checkbox, Dialog, Field, Input, Select, Textarea, type SelectOption } from "@/components/ui";
import { describeError } from "@/lib/api";
import { decimalString, normDecimal, optionalEmail, requiredEmail } from "@/lib/validation";
import { t } from "@/lib/i18n/fr";
import { cn } from "@/lib/utils";

export type FieldType = "text" | "email" | "password" | "number" | "integer" | "date" | "datetime" | "time" | "textarea" | "select" | "checkbox";

export interface FieldDef {
  name: string;
  label: string;
  type?: FieldType;
  required?: boolean;
  options?: SelectOption[];
  placeholder?: string;
  hint?: string;
  positive?: boolean;
  min?: number;
  wide?: boolean;
  disabled?: boolean;
  minLength?: number;
}

export type FormValues = Record<string, string | boolean>;

export function buildSchema(fields: FieldDef[]) {
  const shape: Record<string, z.ZodType> = {};
  for (const f of fields) {
    const type = f.type ?? "text";
    if (type === "checkbox") shape[f.name] = z.boolean();
    else if (type === "number") shape[f.name] = decimalString({ required: f.required ?? false, positive: f.positive, min: f.min });
    else if (type === "integer")
      shape[f.name] = z.string().superRefine((v, ctx) => {
        const s = v.trim();
        if (s === "") {
          if (f.required) ctx.addIssue({ code: "custom", message: t.common.required });
          return;
        }
        if (!/^-?\d+$/.test(s) || (f.min !== undefined && Number(s) < f.min)) ctx.addIssue({ code: "custom", message: t.common.invalidNumber });
      });
    else if (type === "email") shape[f.name] = f.required ? requiredEmail : optionalEmail;
    else {
      let s = z.string();
      if (f.required) s = s.trim().min(1, t.common.required);
      if (f.minLength) s = s.refine((v) => v === "" || v.length >= (f.minLength ?? 0), `Au moins ${f.minLength} caractères`) as unknown as z.ZodString;
      shape[f.name] = s;
    }
  }
  return z.object(shape);
}

export function emptyValues(fields: FieldDef[], initial?: Record<string, unknown>): FormValues {
  const out: FormValues = {};
  for (const f of fields) {
    const v = initial?.[f.name];
    if (f.type === "checkbox") out[f.name] = typeof v === "boolean" ? v : false;
    else if (v === null || v === undefined) out[f.name] = "";
    else if (f.type === "datetime" && typeof v === "string") out[f.name] = v.slice(0, 16);
    else out[f.name] = String(v);
  }
  return out;
}

/** Typed readers for submitted values. */
export function reader(values: FormValues) {
  const raw = (k: string): string => {
    const v = values[k];
    return typeof v === "string" ? v.trim() : "";
  };
  return {
    str: (k: string): string => raw(k),
    opt: (k: string): string | null => (raw(k) === "" ? null : raw(k)),
    num: (k: string): string | null => (raw(k) === "" ? null : normDecimal(raw(k))),
    numOr: (k: string, d: string): string => (raw(k) === "" ? d : normDecimal(raw(k))),
    int: (k: string): number | null => (raw(k) === "" ? null : parseInt(raw(k), 10)),
    bool: (k: string): boolean => values[k] === true,
    dt: (k: string): string | null => (raw(k) === "" ? null : new Date(raw(k)).toISOString()),
  };
}

export function FormFields({ fields, register, errors, idPrefix }: { fields: FieldDef[]; register: ReturnType<typeof useForm<FormValues>>["register"]; errors: Record<string, { message?: string } | undefined>; idPrefix: string }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {fields.map((f) => {
        const id = `${idPrefix}-${f.name}`;
        const err = errors[f.name]?.message;
        const common = { id, "aria-invalid": err ? true : undefined, "aria-describedby": err ? `${id}-error` : undefined, disabled: f.disabled };
        const type = f.type ?? "text";
        if (type === "checkbox") {
          return (
            <div key={f.name} className={cn("flex items-end pb-2", f.wide && "sm:col-span-2")}>
              <Checkbox label={f.label} {...common} {...register(f.name)} />
            </div>
          );
        }
        let control;
        if (type === "textarea") control = <Textarea {...common} placeholder={f.placeholder} {...register(f.name)} />;
        else if (type === "select") control = <Select {...common} options={f.options ?? []} placeholder={f.required ? t.common.select : "—"} {...register(f.name)} />;
        else {
          const htmlType = { text: "text", email: "email", password: "password", number: "text", integer: "number", date: "date", datetime: "datetime-local", time: "time" }[type];
          control = <Input {...common} type={htmlType} inputMode={type === "number" ? "decimal" : undefined} placeholder={f.placeholder} autoComplete={type === "password" ? "new-password" : undefined} {...register(f.name)} />;
        }
        return (
          <Field key={f.name} id={id} label={f.label} error={err} hint={f.hint} required={f.required} className={cn((f.wide || type === "textarea") && "sm:col-span-2")}>
            {control}
          </Field>
        );
      })}
    </div>
  );
}

export interface FormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  fields: FieldDef[];
  initial?: Record<string, unknown>;
  submitLabel?: string;
  size?: "sm" | "md" | "lg";
  onSubmit: (values: FormValues) => Promise<void>;
}

export function FormDialog({ open, onOpenChange, title, description, fields, initial, submitLabel = t.common.save, size = "md", onSubmit }: FormDialogProps) {
  const schema = useMemo(() => buildSchema(fields), [fields]);
  const form = useForm<FormValues>({ resolver: zodResolver(schema) as unknown as Resolver<FormValues>, defaultValues: emptyValues(fields, initial) });
  const [serverError, setServerError] = useState<{ message: string; lines: string[] } | null>(null);
  const { reset } = form;
  useEffect(() => {
    if (open) {
      reset(emptyValues(fields, initial));
      setServerError(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  const submit = form.handleSubmit(async (values) => {
    setServerError(null);
    try {
      await onSubmit(values);
      onOpenChange(false);
    } catch (e) {
      setServerError(describeError(e));
    }
  });
  const formId = useMemo(() => `form-${title.replace(/\W+/g, "-").toLowerCase()}`, [title]);
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={title}
      description={description}
      size={size}
      footer={
        <>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t.common.cancel}
          </Button>
          <Button type="submit" form={formId} loading={form.formState.isSubmitting}>
            {submitLabel}
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <FormFields fields={fields} register={form.register} errors={form.formState.errors as Record<string, { message?: string }>} idPrefix={formId} />
        {serverError && <ServerError error={serverError} />}
      </form>
    </Dialog>
  );
}

export function ServerError({ error }: { error: { message: string; lines: string[] } }) {
  return (
    <div role="alert" className="mt-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">
      <p className="font-medium">{error.message}</p>
      {error.lines.length > 0 && (
        <ul className="mt-1 list-disc pl-4">
          {error.lines.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
