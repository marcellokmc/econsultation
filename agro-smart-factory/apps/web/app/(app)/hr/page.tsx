"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, Input, Select, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { usePositions, useTeams } from "@/lib/hr-hooks";
import { namedOptions, toOptions, useAction, useById, usePaging } from "@/lib/hooks";
import type { Employee, Page } from "@/lib/types";
import { formatDate, formatMoney } from "@/lib/format";
import { label } from "@/lib/i18n/fr";

export default function EmployeesPage() {
  const { can, currency } = useAuth();
  const writable = can("hr.write");
  const paging = usePaging(25);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("active");
  const [teamId, setTeamId] = useState("");
  const list = useQuery({
    queryKey: ["hr", "employees", paging.page, q, status, teamId],
    queryFn: () => api.get<Page<Employee>>("/hr/employees", { page: paging.page, page_size: paging.pageSize, q, status, team_id: teamId }),
  });
  const positions = usePositions().data;
  const teams = useTeams().data;
  const positionMap = useById(positions);
  const teamMap = useById(teams);
  const [editing, setEditing] = useState<Employee | null>(null);
  const [open, setOpen] = useState(false);
  const save = useAction(({ id, body }: { id?: string; body: unknown }) => (id ? api.put<Employee>(`/hr/employees/${id}`, body) : api.post<Employee>("/hr/employees", body)), { success: "Employé enregistré", invalidate: [["hr", "employees"]] });
  const fields: FieldDef[] = [
    { name: "matricule", label: "Matricule", required: true },
    { name: "status", label: "Statut", type: "select", required: true, options: [{ value: "active", label: label("active") }, { value: "inactive", label: label("inactive") }] },
    { name: "last_name", label: "Nom", required: true },
    { name: "first_name", label: "Prénom", required: true },
    { name: "position_id", label: "Poste", type: "select", options: toOptions(positions, (p) => p.id, (p) => p.title) },
    { name: "team_id", label: "Équipe", type: "select", options: namedOptions(teams) },
    { name: "phone", label: "Téléphone" },
    { name: "email", label: "E-mail", type: "email" },
    { name: "hire_date", label: "Date d'embauche", type: "date" },
    { name: "contract_type", label: "Type de contrat", placeholder: "CDI, CDD, journalier…" },
    { name: "hourly_cost", label: `Coût horaire (${currency})`, type: "number", hint: "Utilisé pour valoriser la main-d'œuvre des OF." },
  ];
  const initial = editing
    ? { ...editing, hourly_cost: String(editing.hourly_cost ?? ""), position_id: editing.position_id ?? "", team_id: editing.team_id ?? "" }
    : { status: "active" };
  return (
    <>
      <DataTable
        columns={[
          { key: "m", header: "Matricule", cell: (e) => e.matricule, csv: (e) => e.matricule },
          { key: "n", header: "Nom", cell: (e) => <span className="font-medium">{e.last_name} {e.first_name}</span>, csv: (e) => `${e.last_name} ${e.first_name}` },
          { key: "p", header: "Poste", cell: (e) => (e.position_id ? positionMap.get(e.position_id)?.title ?? "—" : "—"), csv: (e) => (e.position_id ? positionMap.get(e.position_id)?.title : "") },
          { key: "t", header: "Équipe", cell: (e) => (e.team_id ? teamMap.get(e.team_id)?.name ?? "—" : "—"), csv: (e) => (e.team_id ? teamMap.get(e.team_id)?.name : "") },
          { key: "ph", header: "Téléphone", cell: (e) => e.phone ?? "—", csv: (e) => e.phone },
          { key: "h", header: "Embauche", cell: (e) => formatDate(e.hire_date), csv: (e) => e.hire_date },
          { key: "c", header: "Coût horaire", cell: (e) => formatMoney(e.hourly_cost, currency), align: "right", csv: (e) => e.hourly_cost },
          { key: "s", header: "Statut", cell: (e) => <StatusBadge status={e.status} />, csv: (e) => label(e.status) },
          ...(writable ? [{ key: "a", header: "Actions", cell: (e: Employee) => <Button size="sm" variant="ghost" onClick={() => { setEditing(e); setOpen(true); }}>Modifier</Button> }] : []),
        ]}
        rows={list.data?.items}
        rowKey={(e) => e.id}
        isLoading={list.isLoading}
        error={list.error}
        onRetry={() => list.refetch()}
        exportName="employes"
        pagination={list.data ? { page: paging.page, pageSize: paging.pageSize, total: list.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={
          <>
            <div><label htmlFor="emp-q" className="sr-only">Rechercher</label><Input id="emp-q" placeholder="Nom ou matricule" value={q} onChange={(e) => { setQ(e.target.value); paging.reset(); }} className="w-56" /></div>
            <div><label htmlFor="emp-st" className="sr-only">Statut</label><Select id="emp-st" value={status} onChange={(e) => { setStatus(e.target.value); paging.reset(); }} options={[{ value: "active", label: "Actifs" }, { value: "inactive", label: "Inactifs" }]} className="w-36" /></div>
            <div><label htmlFor="emp-t" className="sr-only">Équipe</label><Select id="emp-t" value={teamId} onChange={(e) => { setTeamId(e.target.value); paging.reset(); }} options={namedOptions(teams)} placeholder="Toutes les équipes" className="w-48" /></div>
            {writable && <Button onClick={() => { setEditing(null); setOpen(true); }}><Plus className="h-4 w-4" aria-hidden /> Nouvel employé</Button>}
          </>
        }
        empty={{ title: "Aucun employé", description: "Enregistrez votre personnel pour suivre présences et formations." }}
      />
      <FormDialog open={open} onOpenChange={setOpen} title={editing ? `Modifier ${editing.last_name} ${editing.first_name}` : "Nouvel employé"} size="lg" fields={fields} initial={initial}
        onSubmit={async (v) => {
          const r = reader(v);
          await save.mutateAsync({
            id: editing?.id,
            body: { matricule: r.str("matricule"), first_name: r.str("first_name"), last_name: r.str("last_name"), position_id: r.opt("position_id"), team_id: r.opt("team_id"), phone: r.opt("phone"), email: r.opt("email"), hire_date: r.opt("hire_date"), contract_type: r.opt("contract_type"), hourly_cost: r.numOr("hourly_cost", "0"), status: r.str("status") },
          });
          setOpen(false);
        }} />
    </>
  );
}
