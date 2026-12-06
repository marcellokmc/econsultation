"use client";

import { CrudSection } from "@/components/data/crud-section";
import { reader, type FieldDef } from "@/components/forms/form-dialog";
import { StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import type { AuditOut } from "@/lib/schemas";
import { formatDate, formatNumber } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

const fields: FieldDef[] = [
  { name: "title", label: "Intitulé", required: true, wide: true },
  { name: "audit_type", label: "Type", type: "select", required: true, options: enumOptions(ENUMS.auditType) },
  { name: "status", label: "Statut", type: "select", required: true, options: enumOptions(ENUMS.auditStatus) },
  { name: "planned_date", label: "Date prévue", type: "date", required: true },
  { name: "performed_date", label: "Date de réalisation", type: "date" },
  { name: "auditor", label: "Auditeur" },
  { name: "score", label: "Score (%)", type: "number", min: 0 },
  { name: "scope", label: "Périmètre", type: "textarea" },
  { name: "findings", label: "Constats", type: "textarea" },
];

export default function AuditsPage() {
  return (
    <CrudSection<AuditOut>
      queryKey={["quality", "audits"]}
      fetch={() => api.get<AuditOut[]>("/quality/audits")}
      columns={[
        { key: "title", header: "Audit", cell: (a) => <span className="font-medium">{a.title}</span>, csv: (a) => a.title },
        { key: "type", header: "Type", cell: (a) => label(a.audit_type), csv: (a) => label(a.audit_type) },
        { key: "planned", header: "Prévu le", cell: (a) => formatDate(a.planned_date), csv: (a) => a.planned_date },
        { key: "done", header: "Réalisé le", cell: (a) => formatDate(a.performed_date), csv: (a) => a.performed_date },
        { key: "auditor", header: "Auditeur", cell: (a) => a.auditor ?? "—", csv: (a) => a.auditor },
        { key: "score", header: "Score", cell: (a) => (a.score ? `${formatNumber(a.score)} %` : "—"), csv: (a) => a.score },
        { key: "status", header: "Statut", cell: (a) => <StatusBadge status={a.status} />, csv: (a) => label(a.status) },
      ]}
      fields={fields}
      initial={{ audit_type: "internal", status: "planned" }}
      toBody={(v) => {
        const r = reader(v);
        return { title: r.str("title"), audit_type: r.str("audit_type"), status: r.str("status"), planned_date: r.str("planned_date"), performed_date: r.opt("performed_date"), auditor: r.opt("auditor"), score: r.num("score"), scope: r.opt("scope"), findings: r.opt("findings") };
      }}
      create={(b) => api.post("/quality/audits", b)}
      update={(id, b) => api.put(`/quality/audits/${id}`, b)}
      writePermission="quality.write"
      noun="Audit"
      createLabel="Nouvel audit"
      emptyDescription="Planifiez vos audits internes, fournisseurs et de certification."
      exportName="audits"
    />
  );
}
