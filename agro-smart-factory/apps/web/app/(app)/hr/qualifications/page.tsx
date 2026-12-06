"use client";

import { useState } from "react";
import { Select } from "@/components/ui";
import { CrudSection } from "@/components/data/crud-section";
import { reader } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useById, useEmployees } from "@/lib/hooks";
import { employeeName, employeeOptions } from "@/lib/hr-hooks";
import type { Qualification } from "@/lib/types";
import { formatDate } from "@/lib/format";
import { daysAgoIso, todayIso } from "@/lib/utils";

export default function QualificationsPage() {
  const employees = useEmployees().data;
  const empMap = useById(employees);
  const [expiring, setExpiring] = useState("");
  const today = todayIso();
  const soon = daysAgoIso(-30);
  return (
    <CrudSection<Qualification>
      queryKey={["hr", "qualifications", expiring]}
      fetch={() => api.get<Qualification[]>("/hr/qualifications", { expiring_days: expiring })}
      columns={[
        { key: "e", header: "Employé", cell: (q) => employeeName(empMap.get(q.employee_id)), csv: (q) => employeeName(empMap.get(q.employee_id)) },
        { key: "n", header: "Habilitation", cell: (q) => <span className="font-medium">{q.name}</span>, csv: (q) => q.name },
        { key: "i", header: "Organisme", cell: (q) => q.issuer ?? "—", csv: (q) => q.issuer },
        { key: "d", header: "Délivrée le", cell: (q) => formatDate(q.issued_at), csv: (q) => q.issued_at },
        { key: "x", header: "Expire le", cell: (q) => <span className={q.expires_at && q.expires_at < today ? "font-medium text-danger" : q.expires_at && q.expires_at <= soon ? "font-medium text-warning" : ""}>{formatDate(q.expires_at)}</span>, csv: (q) => q.expires_at },
      ]}
      fields={[
        { name: "employee_id", label: "Employé", type: "select", required: true, options: employeeOptions(employees), wide: true },
        { name: "name", label: "Habilitation", required: true, placeholder: "Hygiène alimentaire, cariste…" },
        { name: "issuer", label: "Organisme" },
        { name: "issued_at", label: "Délivrée le", type: "date", required: true },
        { name: "expires_at", label: "Expire le", type: "date" },
      ]}
      initial={{ issued_at: today }}
      toBody={(v) => { const r = reader(v); return { employee_id: r.str("employee_id"), name: r.str("name"), issuer: r.opt("issuer"), issued_at: r.str("issued_at"), expires_at: r.opt("expires_at") }; }}
      create={(b) => api.post("/hr/qualifications", b)}
      writePermission="hr.write"
      noun="Habilitation"
      createLabel="Nouvelle habilitation"
      emptyDescription="Suivez les habilitations et certificats du personnel et leurs échéances."
      exportName="habilitations"
      toolbar={<div><label htmlFor="ql-exp" className="sr-only">Filtre</label><Select id="ql-exp" value={expiring} onChange={(e) => setExpiring(e.target.value)} options={[{ value: "30", label: "Expirant sous 30 jours (ou expirées)" }, { value: "90", label: "Expirant sous 90 jours (ou expirées)" }]} placeholder="Toutes les habilitations" className="w-72" /></div>}
    />
  );
}
