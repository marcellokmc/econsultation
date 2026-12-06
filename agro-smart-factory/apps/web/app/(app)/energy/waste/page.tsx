"use client";

import { CrudSection } from "@/components/data/crud-section";
import { reader } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import type { Waste } from "@/lib/types";
import { formatDate, formatQty } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";
import { todayIso } from "@/lib/utils";

export default function WastePage() {
  return (
    <CrudSection<Waste>
      queryKey={["energy", "waste"]}
      fetch={() => api.get<Waste[]>("/energy/waste")}
      columns={[
        { key: "d", header: "Date", cell: (w) => formatDate(w.recorded_on), csv: (w) => w.recorded_on },
        { key: "t", header: "Type", cell: (w) => <span className="font-medium">{label(w.waste_type)}</span>, csv: (w) => label(w.waste_type) },
        { key: "q", header: "Quantité", cell: (w) => formatQty(w.quantity_kg, "kg"), align: "right", csv: (w) => w.quantity_kg },
        { key: "dest", header: "Destination", cell: (w) => label(w.destination), csv: (w) => label(w.destination) },
        { key: "n", header: "Notes", cell: (w) => w.notes ?? "", csv: (w) => w.notes },
      ]}
      fields={[
        { name: "waste_type", label: "Type de déchet", type: "select", required: true, options: enumOptions(ENUMS.wasteType) },
        { name: "destination", label: "Destination", type: "select", required: true, options: enumOptions(ENUMS.wasteDestination) },
        { name: "quantity_kg", label: "Quantité (kg)", type: "number", required: true, positive: true },
        { name: "recorded_on", label: "Date", type: "date", required: true },
        { name: "notes", label: "Notes", type: "textarea", wide: true },
      ]}
      initial={{ waste_type: "organic", destination: "composting", recorded_on: todayIso() }}
      toBody={(v) => { const r = reader(v); return { waste_type: r.str("waste_type"), destination: r.str("destination"), quantity_kg: r.num("quantity_kg"), recorded_on: r.str("recorded_on"), notes: r.opt("notes") }; }}
      create={(b) => api.post("/energy/waste", b)}
      writePermission="energy.write"
      noun="Déchet"
      createLabel="Déclarer des déchets"
      emptyDescription="Déclarez les déchets produits et leur valorisation (compostage, alimentation animale…)."
      exportName="dechets"
    />
  );
}
