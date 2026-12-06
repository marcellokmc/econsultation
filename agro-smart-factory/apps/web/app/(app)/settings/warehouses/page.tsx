"use client";

import { useMemo } from "react";
import { CrudSection } from "@/components/data/crud-section";
import { reader, type FieldDef } from "@/components/forms/form-dialog";
import { RequirePermission } from "@/components/layout/page-header";
import { StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { namedOptions, useById, useSites } from "@/lib/hooks";
import type { WarehouseOut } from "@/lib/schemas";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";
import { formatNumber } from "@/lib/format";

export default function Page() {
  const sites = useSites();
  const siteById = useById(sites.data);
  const fields = useMemo<FieldDef[]>(
    () => [
      { name: "code", label: "Code", required: true },
      { name: "name", label: "Nom", required: true },
      { name: "kind", label: "Type", type: "select", required: true, options: enumOptions(ENUMS.warehouseKind) },
      { name: "site_id", label: "Site", type: "select", options: namedOptions(sites.data) },
      { name: "temperature_min", label: "Température min. (°C)", type: "number" },
      { name: "temperature_max", label: "Température max. (°C)", type: "number" },
      { name: "is_active", label: "Actif", type: "checkbox" },
    ],
    [sites.data],
  );
  return (
    <RequirePermission anyOf={["sites.manage"]}>
      <CrudSection<WarehouseOut>
        queryKey={["catalog", "warehouses"]}
        fetch={() => api.get<WarehouseOut[]>("/catalog/warehouses")}
        columns={[
          { key: "code", header: "Code", cell: (w) => w.code, csv: (w) => w.code },
          { key: "name", header: "Nom", cell: (w) => <span className="font-medium">{w.name}</span>, csv: (w) => w.name },
          { key: "kind", header: "Type", cell: (w) => label(w.kind), csv: (w) => label(w.kind) },
          { key: "site", header: "Site", cell: (w) => (w.site_id ? (siteById.get(w.site_id)?.name ?? "—") : "—") },
          { key: "temp", header: "Température", cell: (w) => (w.temperature_min || w.temperature_max ? `${formatNumber(w.temperature_min)} → ${formatNumber(w.temperature_max)} °C` : "—") },
          { key: "active", header: "Statut", cell: (w) => <StatusBadge status={w.is_active ? "active" : "inactive"} /> },
        ]}
        fields={fields}
        initial={{ kind: "general", is_active: true }}
        toBody={(v) => {
          const r = reader(v);
          return { code: r.str("code"), name: r.str("name"), kind: r.str("kind"), site_id: r.opt("site_id"), temperature_min: r.num("temperature_min"), temperature_max: r.num("temperature_max"), is_active: r.bool("is_active") };
        }}
        create={(b) => api.post("/catalog/warehouses", b)}
        update={(id, b) => api.put(`/catalog/warehouses/${id}`, b)}
        writePermission="sites.manage"
        noun="Entrepôt"
        createLabel="Nouvel entrepôt"
        emptyDescription="Créez vos magasins : matières premières, quarantaine, produits finis."
        exportName="entrepots"
      />
    </RequirePermission>
  );
}
