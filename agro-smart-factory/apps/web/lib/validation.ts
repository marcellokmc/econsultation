import { z } from "zod";
import { t } from "./i18n/fr";

const DECIMAL = /^-?\d+([.,]\d+)?$/;

/** Normalize "12,5" → "12.5" (French keyboards). */
export function normDecimal(v: string): string {
  return v.trim().replace(/\s/g, "").replace(",", ".");
}

export const requiredString = (msg: string = t.common.required) => z.string().trim().min(1, msg);

export function decimalString(opts: { required?: boolean; positive?: boolean; min?: number } = {}) {
  const { required = true, positive = false, min } = opts;
  return z.string().superRefine((raw, ctx) => {
    const v = normDecimal(raw ?? "");
    if (v === "") {
      if (required) ctx.addIssue({ code: "custom", message: t.common.required });
      return;
    }
    if (!DECIMAL.test(v)) {
      ctx.addIssue({ code: "custom", message: t.common.invalidNumber });
      return;
    }
    const n = Number(v);
    if (positive && !(n > 0)) ctx.addIssue({ code: "custom", message: t.common.mustBePositive });
    if (min !== undefined && n < min) ctx.addIssue({ code: "custom", message: min === 0 ? t.common.mustBeNonNegative : `Minimum ${min}` });
  });
}

export const optionalEmail = z.string().trim().refine((v) => v === "" || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v), t.common.invalidEmail);
export const requiredEmail = z.string().trim().min(1, t.common.required).refine((v) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v), t.common.invalidEmail);
