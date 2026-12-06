"use client";

import { useMemo } from "react";
import { CrudSection } from "@/components/data/crud-section";
import { reader, type FieldDef } from "@/components/forms/form-dialog";
import { StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { namedOptions, useById, useSites } from "@/lib/hooks";
import type { ProductionLineOut } from "@/lib/schemas";
import { formatNumber } from "@/lib/format";

export default function LinesPage() {
  const sites = useSites();
  const siteById = useById(sites.data);
  const fields = useMemo<FieldDef[]>(
    () => [
      { name: "code", label: "Code", required: true },
      { name: "name", label: "Nom", required: true },
      { name: "site_id", label: "Site", type: "select", options: namedOptions(sites.data) },
      { name: "capacity_per_hour", label: "Capacité horaire (unité de base)", type: "number", min: 0 },
      { name: "is_active", label: "Active", type: "checkbox" },
    ],
    [sites.data],
  );
  return (
    <CrudSection<ProductionLineOut>
      queryKey={["production", "lines"]}
      fetch={() => api.get<ProductionLineOut[]>("/production/lines")}
      columns={[
        { key: "code", header: "Code", cell: (l) => l.code, csv: (l) => l.code },
        { key: "name", header: "Nom", cell: (l) => <span className="font-medium">{l.name}</span>, csv: (l) => l.name },
        { key: "site", header: "Site", cell: (l) => (l.site_id ? (siteById.get(l.site_id)?.name ?? "—") : "—") },
        { key: "cap", header: "Capacité / h", cell: (l) => formatNumber(l.capacity_per_hour), align: "right", csv: (l) => l.capacity_per_hour },
        { key: "active", header: "Statut", cell: (l) => <StatusBadge status={l.is_active ? "active" : "inactive"} /> },
      ]}
      fields={fields}
      initial={{ is_active: true }}
      toBody={(v) => {
        const r = reader(v);
        return { code: r.str("code"), name: r.str("name"), site_id: r.opt("site_id"), capacity_per_hour: r.num("capacity_per_hour"), is_active: r.bool("is_active") };
      }}
      create={(b) => api.post("/production/lines", b)}
      update={(id, b) => api.put(`/production/lines/${id}`, b)}
      writePermission="production.write"
      noun="Ligne"
      createLabel="Nouvelle ligne"
      emptyDescription="Déclarez vos lignes de production (broyage, conditionnement…)."
      exportName="lignes-production"
    />
  );
}
