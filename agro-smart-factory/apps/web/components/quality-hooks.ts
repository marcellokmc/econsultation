"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { cachedFetch } from "@/lib/offline/cache";
import type { HACCPPointOut, PlanOut } from "@/lib/schemas";
import { formatNumber } from "@/lib/format";

export function useHaccpPoints() {
  return useQuery({ queryKey: ["quality", "haccp"], queryFn: () => cachedFetch("haccp", () => api.get<HACCPPointOut[]>("/quality/haccp-points")) });
}
export function usePlans() {
  return useQuery({ queryKey: ["quality", "plans"], queryFn: () => cachedFetch("quality-plans", () => api.get<PlanOut[]>("/quality/plans")) });
}
export function limitsText(min: string | null, max: string | null, unit: string | null): string {
  const u = unit ? ` ${unit}` : "";
  if (min !== null && max !== null) return `${formatNumber(min)} – ${formatNumber(max)}${u}`;
  if (min !== null) return `≥ ${formatNumber(min)}${u}`;
  if (max !== null) return `≤ ${formatNumber(max)}${u}`;
  return "—";
}
export function isOutOfLimits(value: string, min: string | null, max: string | null): boolean | null {
  const v = Number(value.replace(",", "."));
  if (value.trim() === "" || Number.isNaN(v)) return null;
  if (min !== null && v < Number(min)) return true;
  if (max !== null && v > Number(max)) return true;
  return false;
}
