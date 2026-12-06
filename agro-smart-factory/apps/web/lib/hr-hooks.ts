"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { toOptions } from "@/lib/hooks";
import type { Employee, Position, Team } from "@/lib/types";

export function usePositions() {
  const { can } = useAuth();
  return useQuery({ queryKey: ["hr", "positions"], queryFn: () => api.get<Position[]>("/hr/positions"), enabled: can("hr.read") });
}
export function useTeams() {
  const { can } = useAuth();
  return useQuery({ queryKey: ["hr", "teams"], queryFn: () => api.get<Team[]>("/hr/teams"), enabled: can("hr.read") });
}
export const employeeName = (e: Employee | undefined) => (e ? `${e.last_name} ${e.first_name}` : "—");
export const employeeOptions = (list: Employee[] | undefined) => toOptions(list, (e) => e.id, (e) => `${e.matricule} — ${e.last_name} ${e.first_name}`);
