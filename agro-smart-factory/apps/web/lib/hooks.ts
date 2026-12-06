"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { api } from "./api";
import { cachedFetch } from "./offline/cache";
import { useAuth } from "./auth";
import { useToast } from "@/components/ui/toast";
import type { Page } from "./types";
import type { CompanyUserOut, CustomerOut, ItemOut, LotOut, ProductionLineOut, SiteOut, SupplierOut, UnitOut, WarehouseOut } from "./schemas";
import type { Employee, Machine } from "./types";
import type { SelectOption } from "@/components/ui";

const REF_STALE = 5 * 60_000;

export function useUnits() {
  const { can } = useAuth();
  return useQuery({ queryKey: ["catalog", "units"], queryFn: () => cachedFetch("units", () => api.get<UnitOut[]>("/catalog/units")), staleTime: REF_STALE, enabled: can("catalog.read") || can("stock.read") });
}
export function useWarehouses() {
  return useQuery({ queryKey: ["catalog", "warehouses"], queryFn: () => cachedFetch("warehouses", () => api.get<WarehouseOut[]>("/catalog/warehouses")), staleTime: REF_STALE });
}
export function useItems(params: { kind?: string } = {}) {
  return useQuery({
    queryKey: ["catalog", "items", "all", params],
    queryFn: () => cachedFetch(`items:${params.kind ?? ""}`, () => api.get<Page<ItemOut>>("/catalog/items", { page_size: 200, active: true, kind: params.kind })),
    staleTime: REF_STALE,
    select: (p) => p.items,
  });
}
export function useSuppliers() {
  return useQuery({ queryKey: ["catalog", "suppliers", "all"], queryFn: () => cachedFetch("suppliers", () => api.get<Page<SupplierOut>>("/catalog/suppliers", { page_size: 200 })), staleTime: REF_STALE, select: (p) => p.items });
}
export function useCustomers() {
  return useQuery({ queryKey: ["catalog", "customers", "all"], queryFn: () => api.get<Page<CustomerOut>>("/catalog/customers", { page_size: 200 }), staleTime: REF_STALE, select: (p) => p.items });
}
export function useSites() {
  const { can } = useAuth();
  return useQuery({ queryKey: ["company", "sites"], queryFn: () => api.get<SiteOut[]>("/company/sites"), staleTime: REF_STALE, enabled: can("sites.manage") || can("company.manage") || can("users.manage") });
}
export function useLines() {
  const { can } = useAuth();
  return useQuery({ queryKey: ["production", "lines"], queryFn: () => cachedFetch("lines", () => api.get<ProductionLineOut[]>("/production/lines")), staleTime: REF_STALE, enabled: can("production.read") });
}
export function useCompanyUsers() {
  const { can } = useAuth();
  return useQuery({ queryKey: ["company", "users"], queryFn: () => api.get<CompanyUserOut[]>("/company/users"), staleTime: REF_STALE, enabled: can("users.manage") });
}
export function useEmployees() {
  const { can } = useAuth();
  return useQuery({
    queryKey: ["hr", "employees", "all"],
    queryFn: () => cachedFetch("employees", () => api.get<Page<Employee>>("/hr/employees", { page_size: 200 })),
    staleTime: REF_STALE,
    enabled: can("hr.read") || can("production.read"),
    select: (p) => p.items,
    retry: false,
  });
}
export function useMachines() {
  const { can } = useAuth();
  return useQuery({ queryKey: ["maintenance", "machines"], queryFn: () => cachedFetch("machines", () => api.get<Machine[]>("/maintenance/machines")), staleTime: REF_STALE, enabled: can("maintenance.read") || can("energy.read"), retry: false });
}
/** Lots with positive balance for an item (released ones first). */
export function useItemLots(itemId: string | undefined, status?: string) {
  return useQuery({
    queryKey: ["stock", "lots", "item", itemId, status],
    queryFn: () => cachedFetch(`lots:${itemId}:${status ?? ""}`, () => api.get<Page<LotOut>>("/stock/lots", { item_id: itemId, quality_status: status, page_size: 200 })),
    enabled: Boolean(itemId),
    select: (p) => p.items,
  });
}

/** Map id → entity. */
export function useById<T extends { id: string }>(list: T[] | undefined): Map<string, T> {
  return useMemo(() => new Map((list ?? []).map((x) => [x.id, x])), [list]);
}

export function toOptions<T>(list: T[] | undefined, value: (x: T) => string, labelFn: (x: T) => string): SelectOption[] {
  return (list ?? []).map((x) => ({ value: value(x), label: labelFn(x) }));
}
export const itemOptions = (items: ItemOut[] | undefined) => toOptions(items, (i) => i.id, (i) => `${i.code} — ${i.name}`);
export const namedOptions = <T extends { id: string; name: string; code?: string }>(list: T[] | undefined) =>
  toOptions(list, (x) => x.id, (x) => (x.code ? `${x.code} — ${x.name}` : x.name));

/** Mutation with success/error toasts and cache invalidation. */
export function useAction<TVars, TResult = unknown>(fn: (vars: TVars) => Promise<TResult>, opts: { success?: string | ((r: TResult) => string); invalidate?: QueryKey[]; onSuccess?: (r: TResult, vars: TVars) => void } = {}) {
  const qc = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: fn,
    onSuccess: (r, vars) => {
      for (const key of opts.invalidate ?? []) qc.invalidateQueries({ queryKey: key });
      if (opts.success) toast.success(typeof opts.success === "function" ? opts.success(r) : opts.success);
      opts.onSuccess?.(r, vars);
    },
    onError: (e) => toast.error(e),
  });
}

/** Server pagination state. */
export function usePaging(pageSize = 25) {
  const [page, setPage] = useState(1);
  return { page, setPage, pageSize, reset: () => setPage(1) };
}

/** Options for user-reference fields: the API only accepts active members of the company. */
export const activeUserOptions = (users: CompanyUserOut[] | undefined): SelectOption[] =>
  toOptions(users?.filter((u) => u.is_active), (u) => u.user_id, (u) => u.full_name);
