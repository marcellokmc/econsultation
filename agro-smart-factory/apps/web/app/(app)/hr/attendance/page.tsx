"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Input, Button, StatusBadge, useToast } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useEmployees } from "@/lib/hooks";
import { employeeName } from "@/lib/hr-hooks";
import { useOfflineSubmit } from "@/lib/offline/hooks";
import type { Attendance, Employee } from "@/lib/types";
import { formatNumber } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";
import { todayIso } from "@/lib/utils";

interface Row {
  employee: Employee;
  attendance: Attendance | undefined;
}

export default function AttendancePage() {
  const { can } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const submit = useOfflineSubmit();
  const [day, setDay] = useState(todayIso());
  const employees = useEmployees();
  const att = useQuery({ queryKey: ["hr", "attendances", day], queryFn: () => api.get<Attendance[]>("/hr/attendances", { work_date: day }), enabled: Boolean(day) });
  const [target, setTarget] = useState<Row | null>(null);
  const byEmployee = new Map((att.data ?? []).map((a) => [a.employee_id, a]));
  const rows: Row[] | undefined = employees.data?.map((e) => ({ employee: e, attendance: byEmployee.get(e.id) }));
  const present = (att.data ?? []).filter((a) => a.status === "present" || a.status === "late").length;
  return (
    <>
      <DataTable
        columns={[
          { key: "m", header: "Matricule", cell: (r) => r.employee.matricule, csv: (r) => r.employee.matricule },
          { key: "n", header: "Employé", cell: (r) => <span className="font-medium">{employeeName(r.employee)}</span>, csv: (r) => employeeName(r.employee) },
          { key: "s", header: "Statut", cell: (r) => (r.attendance ? <StatusBadge status={r.attendance.status} /> : <span className="text-xs text-slate-400">Non pointé</span>), csv: (r) => (r.attendance ? label(r.attendance.status) : "") },
          { key: "in", header: "Arrivée", cell: (r) => r.attendance?.check_in ?? "—", csv: (r) => r.attendance?.check_in },
          { key: "out", header: "Départ", cell: (r) => r.attendance?.check_out ?? "—", csv: (r) => r.attendance?.check_out },
          { key: "h", header: "Heures", cell: (r) => formatNumber(r.attendance?.hours_worked), align: "right", csv: (r) => r.attendance?.hours_worked },
          { key: "a", header: "Actions", cell: (r) => can("hr.write") && <Button size="sm" variant="ghost" onClick={() => setTarget(r)}>{r.attendance ? "Modifier" : "Pointer"}</Button> },
        ]}
        rows={rows}
        rowKey={(r) => r.employee.id}
        isLoading={employees.isLoading || att.isLoading}
        error={employees.error ?? att.error}
        onRetry={() => { employees.refetch(); att.refetch(); }}
        exportName={`presences-${day}`}
        toolbar={
          <>
            <div><label htmlFor="att-day" className="sr-only">Date</label><Input id="att-day" type="date" value={day} max={todayIso()} onChange={(e) => setDay(e.target.value)} /></div>
            <p className="text-sm text-slate-600">{present} présent(s) sur {employees.data?.length ?? 0}</p>
          </>
        }
        empty={{ title: "Aucun employé actif", description: "Enregistrez d'abord le personnel dans l'onglet Employés." }}
      />
      <FormDialog
        open={Boolean(target)}
        onOpenChange={(o) => !o && setTarget(null)}
        title={`Pointage — ${employeeName(target?.employee)}`}
        description="Fonctionne hors ligne : le pointage est mis en file et synchronisé au retour du réseau."
        initial={target ? { status: target.attendance?.status ?? "present", check_in: target.attendance?.check_in ?? "", check_out: target.attendance?.check_out ?? "", hours_worked: target.attendance ? String(target.attendance.hours_worked ?? "") : "8", notes: target.attendance?.notes ?? "" } : undefined}
        fields={[
          { name: "status", label: "Statut", type: "select", required: true, options: enumOptions(ENUMS.attendanceStatus) },
          { name: "hours_worked", label: "Heures travaillées", type: "number" },
          { name: "check_in", label: "Arrivée", type: "time" },
          { name: "check_out", label: "Départ", type: "time" },
          { name: "notes", label: "Notes", type: "textarea", wide: true },
        ]}
        onSubmit={async (v) => {
          if (!target) return;
          const r = reader(v);
          const body = { employee_id: target.employee.id, work_date: day, status: r.str("status"), check_in: r.opt("check_in"), check_out: r.opt("check_out"), hours_worked: r.numOr("hours_worked", "0"), notes: r.opt("notes") };
          const res = await submit("hr.attendance", body, () => api.post<Attendance>("/hr/attendances", body), `Pointage ${employeeName(target.employee)} (${day})`);
          if (!res.queued) {
            toast.success("Pointage enregistré");
            qc.invalidateQueries({ queryKey: ["hr", "attendances"] });
          }
          setTarget(null);
        }}
      />
    </>
  );
}
