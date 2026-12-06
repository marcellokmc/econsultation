"use client";

import { CrudSection } from "@/components/data/crud-section";
import { reader, type FieldDef } from "@/components/forms/form-dialog";
import { RequirePermission } from "@/components/layout/page-header";
import { StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import type { SiteOut } from "@/lib/schemas";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

const fields: FieldDef[] = [
  { name: "code", label: "Code", required: true },
  { name: "name", label: "Nom", required: true },
  { name: "kind", label: "Type", type: "select", required: true, options: enumOptions(ENUMS.siteKind) },
  { name: "is_active", label: "Actif", type: "checkbox" },
  { name: "address", label: "Adresse", type: "textarea" },
];

export default function Page() {
  return (
    <RequirePermission anyOf={["sites.manage"]}>
      <CrudSection<SiteOut>
        queryKey={["company", "sites"]}
        fetch={() => api.get<SiteOut[]>("/company/sites")}
        columns={[
          { key: "code", header: "Code", cell: (s) => s.code, csv: (s) => s.code },
          { key: "name", header: "Nom", cell: (s) => <span className="font-medium">{s.name}</span>, csv: (s) => s.name },
          { key: "kind", header: "Type", cell: (s) => label(s.kind), csv: (s) => label(s.kind) },
          { key: "address", header: "Adresse", cell: (s) => s.address ?? "—", csv: (s) => s.address },
          { key: "active", header: "Statut", cell: (s) => <StatusBadge status={s.is_active ? "active" : "inactive"} /> },
        ]}
        fields={fields}
        initial={{ kind: "factory", is_active: true }}
        toBody={(v) => {
          const r = reader(v);
          return { code: r.str("code"), name: r.str("name"), kind: r.str("kind"), address: r.opt("address"), is_active: r.bool("is_active") };
        }}
        create={(b) => api.post("/company/sites", b)}
        update={(id, b) => api.put(`/company/sites/${id}`, b)}
        writePermission="sites.manage"
        noun="Site"
        createLabel="Nouveau site"
        emptyDescription="Déclarez vos usines, entrepôts et bureaux."
        exportName="sites"
      />
    </RequirePermission>
  );
}
