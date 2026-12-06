/** fr-FR formatters. API decimals arrive as strings ("12.5000") or numbers. */
export type Num = string | number | null | undefined;

export function toNumber(v: Num): number {
  if (v === null || v === undefined || v === "") return 0;
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : 0;
}

const nf = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 3 });
const nf2 = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 0, maximumFractionDigits: 2 });

export function formatNumber(v: Num, digits?: number): string {
  if (v === null || v === undefined || v === "") return "—";
  if (digits !== undefined) {
    return new Intl.NumberFormat("fr-FR", { maximumFractionDigits: digits, minimumFractionDigits: 0 }).format(toNumber(v));
  }
  return nf.format(toNumber(v));
}

export function formatQty(v: Num, unit?: string | null): string {
  if (v === null || v === undefined || v === "") return "—";
  return unit ? `${nf.format(toNumber(v))} ${unit}` : nf.format(toNumber(v));
}

export function formatPct(v: Num): string {
  if (v === null || v === undefined || v === "") return "—";
  return `${nf2.format(toNumber(v))} %`;
}

export function formatMoney(v: Num, currency: string | null | undefined = "XOF"): string {
  if (v === null || v === undefined || v === "") return "—";
  const cur = currency || "XOF";
  try {
    return new Intl.NumberFormat("fr-FR", {
      style: "currency",
      currency: cur,
      maximumFractionDigits: cur === "XOF" ? 0 : 2,
    }).format(toNumber(v));
  } catch {
    return `${nf2.format(toNumber(v))} ${cur}`;
  }
}

export function formatDate(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v.length === 10 ? `${v}T00:00:00` : v);
  if (Number.isNaN(d.getTime())) return v;
  return new Intl.DateTimeFormat("fr-FR", { dateStyle: "short" }).format(d);
}

export function formatDateTime(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return v;
  return new Intl.DateTimeFormat("fr-FR", { dateStyle: "short", timeStyle: "short" }).format(d);
}
