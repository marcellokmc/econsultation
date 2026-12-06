"use client";

import { CrudSection } from "@/components/data/crud-section";
import { reader, type FieldDef } from "@/components/forms/form-dialog";
import { RequirePermission } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import type { CategoryOut, UnitOut } from "@/lib/schemas";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";
import { formatNumber } from "@/lib/format";

const unitFields: FieldDef[] = [
  { name: "code", label: "Code (ex. sac50)", required: true },
  { name: "name", label: "Nom", required: true },
  { name: "dimension", label: "Dimension", type: "select", required: true, options: enumOptions(ENUMS.unitDimension) },
  { name: "factor_to_base", label: "Facteur vers l'unité de base (kg, L ou unité)", type: "number", required: true, positive: true },
];
const catFields: FieldDef[] = [
  { name: "name", label: "Nom", required: true },
  { name: "kind", label: "Type d'article", type: "select", options: enumOptions(ENUMS.itemKind) },
];

export default function Page() {
  return (
    <RequirePermission anyOf={["catalog.read"]}>
      <div className="space-y-6">
        <section>
          <h2 className="mb-2 text-lg font-semibold">Unités de mesure</h2>
          <CrudSection<UnitOut>
            queryKey={["catalog", "units"]}
            fetch={() => api.get<UnitOut[]>("/catalog/units")}
            columns={[
              { key: "code", header: "Code", cell: (u) => <code>{u.code}</code>, csv: (u) => u.code },
              { key: "name", header: "Nom", cell: (u) => u.name, csv: (u) => u.name },
              { key: "dim", header: "Dimension", cell: (u) => label(u.dimension), csv: (u) => label(u.dimension) },
              { key: "factor", header: "Facteur", cell: (u) => formatNumber(u.factor_to_base, 6), csv: (u) => u.factor_to_base, align: "right" },
            ]}
            fields={unitFields}
            initial={{ dimension: "mass" }}
            toBody={(v) => {
              const r = reader(v);
              return { code: r.str("code"), name: r.str("name"), dimension: r.str("dimension"), factor_to_base: r.num("factor_to_base") };
            }}
            create={(b) => api.post("/catalog/units", b)}
            writePermission="catalog.write"
            noun="Unité"
            createLabel="Nouvelle unité"
            emptyDescription="Ajoutez vos conditionnements (sac de 50 kg, bidon de 20 L…)."
            exportName="unites"
          />
        </section>
        <section>
          <h2 className="mb-2 text-lg font-semibold">Catégories d&apos;articles</h2>
          <CrudSection<CategoryOut>
            queryKey={["catalog", "categories"]}
            fetch={() => api.get<CategoryOut[]>("/catalog/categories")}
            columns={[
              { key: "name", header: "Nom", cell: (c) => c.name, csv: (c) => c.name },
              { key: "kind", header: "Type", cell: (c) => label(c.kind), csv: (c) => label(c.kind) },
            ]}
            fields={catFields}
            toBody={(v) => {
              const r = reader(v);
              return { name: r.str("name"), kind: r.opt("kind") };
            }}
            create={(b) => api.post("/catalog/categories", b)}
            writePermission="catalog.write"
            noun="Catégorie"
            createLabel="Nouvelle catégorie"
            emptyDescription="Regroupez vos articles par familles."
            exportName="categories"
          />
        </section>
      </div>
    </RequirePermission>
  );
}
