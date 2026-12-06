"use client";

import { PartnerPage } from "@/components/data/partner-page";
import { reader, type FieldDef } from "@/components/forms/form-dialog";
import { RequirePermission } from "@/components/layout/page-header";
import { Badge } from "@/components/ui";
import type { SupplierOut } from "@/lib/schemas";

const fields: FieldDef[] = [
  { name: "code", label: "Code", required: true },
  { name: "name", label: "Raison sociale", required: true },
  { name: "contact_name", label: "Contact" },
  { name: "phone", label: "Téléphone" },
  { name: "email", label: "E-mail", type: "email" },
  { name: "country", label: "Pays" },
  { name: "rating", label: "Note (1 à 5)", type: "integer", min: 1 },
  { name: "is_approved", label: "Fournisseur agréé", type: "checkbox" },
  { name: "address", label: "Adresse", type: "textarea" },
  { name: "notes", label: "Notes", type: "textarea" },
];

export default function Page() {
  return (
    <RequirePermission anyOf={["catalog.read"]}>
      <PartnerPage<SupplierOut>
        endpoint="/catalog/suppliers"
        queryKey={["catalog", "suppliers"]}
        columns={[
          { key: "code", header: "Code", cell: (s) => <code className="text-xs">{s.code}</code>, csv: (s) => s.code },
          { key: "name", header: "Nom", cell: (s) => <span className="font-medium">{s.name}</span>, csv: (s) => s.name },
          { key: "contact", header: "Contact", cell: (s) => s.contact_name ?? "—", csv: (s) => s.contact_name },
          { key: "phone", header: "Téléphone", cell: (s) => s.phone ?? "—", csv: (s) => s.phone },
          { key: "country", header: "Pays", cell: (s) => s.country ?? "—", csv: (s) => s.country },
          { key: "approved", header: "Agrément", cell: (s) => (s.is_approved ? <Badge tone="green">Agréé</Badge> : <Badge>Non agréé</Badge>), csv: (s) => (s.is_approved ? "oui" : "non") },
          { key: "rating", header: "Note", cell: (s) => (s.rating ? `${s.rating}/5` : "—"), csv: (s) => s.rating },
        ]}
        fields={fields}
        toBody={(v) => {
          const r = reader(v);
          return { code: r.str("code"), name: r.str("name"), contact_name: r.opt("contact_name"), phone: r.opt("phone"), email: r.opt("email"), country: r.opt("country"), rating: r.int("rating"), is_approved: r.bool("is_approved"), address: r.opt("address"), notes: r.opt("notes") };
        }}
        writePermission="catalog.write"
        noun="Fournisseur"
        createLabel="Nouveau fournisseur"
        emptyDescription="Ajoutez vos fournisseurs de matières premières et d'emballages."
        exportName="fournisseurs"
      />
    </RequirePermission>
  );
}
