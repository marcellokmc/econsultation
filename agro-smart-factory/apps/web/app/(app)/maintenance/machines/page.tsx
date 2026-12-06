"use client";

import { CrudSection } from "@/components/data/crud-section";
import { reader, type FieldDef } from "@/components/forms/form-dialog";
import { StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { namedOptions, useById, useLines } from "@/lib/hooks";
import type { Machine } from "@/lib/types";
import { formatDate, formatNumber } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

export default function MachinesPage() {
  const lines = useLines().data;
  const lineMap = useById(lines);
  const fields: FieldDef[] = [
    { name: "code", label: "Code", required: true },
    { name: "name", label: "Nom", required: true },
    { name: "category", label: "Catégorie", placeholder: "Broyeur, ensacheuse…" },
    { name: "status", label: "État", type: "select", required: true, options: enumOptions(ENUMS.machineStatus) },
    { name: "line_id", label: "Ligne de production", type: "select", options: namedOptions(lines) },
    { name: "power_kw", label: "Puissance (kW)", type: "number" },
    { name: "manufacturer", label: "Fabricant" },
    { name: "model", label: "Modèle" },
    { name: "serial_number", label: "N° de série" },
    { name: "commissioned_at", label: "Mise en service", type: "date" },
    { name: "notes", label: "Notes", type: "textarea", wide: true },
  ];
  return (
    <CrudSection<Machine>
      queryKey={["maintenance", "machines"]}
      fetch={() => api.get<Machine[]>("/maintenance/machines")}
      columns={[
        { key: "code", header: "Code", cell: (m) => m.code, csv: (m) => m.code },
        { key: "name", header: "Nom", cell: (m) => <span className="font-medium">{m.name}</span>, csv: (m) => m.name },
        { key: "cat", header: "Catégorie", cell: (m) => m.category ?? "—", csv: (m) => m.category },
        { key: "line", header: "Ligne", cell: (m) => (m.line_id ? lineMap.get(m.line_id)?.name ?? "—" : "—"), csv: (m) => (m.line_id ? lineMap.get(m.line_id)?.name : "") },
        { key: "kw", header: "kW", cell: (m) => formatNumber(m.power_kw), align: "right", csv: (m) => m.power_kw },
        { key: "since", header: "Mise en service", cell: (m) => formatDate(m.commissioned_at), csv: (m) => m.commissioned_at },
        { key: "status", header: "État", cell: (m) => <StatusBadge status={m.status} />, csv: (m) => label(m.status) },
      ]}
      fields={fields}
      initial={{ status: "operational" }}
      toBody={(v) => {
        const r = reader(v);
        return {
          code: r.str("code"), name: r.str("name"), category: r.opt("category"), status: r.str("status"), line_id: r.opt("line_id"),
          power_kw: r.num("power_kw"), manufacturer: r.opt("manufacturer"), model: r.opt("model"), serial_number: r.opt("serial_number"),
          commissioned_at: r.opt("commissioned_at"), notes: r.opt("notes"),
        };
      }}
      create={(b) => api.post("/maintenance/machines", b)}
      update={(id, b) => api.put(`/maintenance/machines/${id}`, b)}
      writePermission="maintenance.write"
      noun="Machine"
      createLabel="Nouvelle machine"
      emptyDescription="Enregistrez vos équipements pour planifier leur maintenance."
      exportName="machines"
    />
  );
}
