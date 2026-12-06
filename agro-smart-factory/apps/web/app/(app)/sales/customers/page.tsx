"use client";

import { PartnerPage } from "@/components/data/partner-page";
import { reader, type FieldDef } from "@/components/forms/form-dialog";
import { useAuth } from "@/lib/auth";
import type { CustomerOut } from "@/lib/schemas";
import { formatMoney } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

const fields: FieldDef[] = [
  { name: "code", label: "Code", required: true },
  { name: "name", label: "Nom", required: true },
  { name: "customer_type", label: "Type de client", type: "select", required: true, options: enumOptions(ENUMS.customerType) },
  { name: "contact_name", label: "Contact" },
  { name: "phone", label: "Téléphone" },
  { name: "email", label: "E-mail", type: "email" },
  { name: "city", label: "Ville" },
  { name: "country", label: "Pays" },
  { name: "credit_limit", label: "Plafond de crédit", type: "number", min: 0 },
  { name: "address", label: "Adresse", type: "textarea" },
  { name: "notes", label: "Notes", type: "textarea" },
];

export default function CustomersPage() {
  const { currency } = useAuth();
  return (
    <PartnerPage<CustomerOut>
      endpoint="/catalog/customers"
      queryKey={["catalog", "customers"]}
      columns={[
        { key: "code", header: "Code", cell: (c) => <code className="text-xs">{c.code}</code>, csv: (c) => c.code },
        { key: "name", header: "Nom", cell: (c) => <span className="font-medium">{c.name}</span>, csv: (c) => c.name },
        { key: "type", header: "Type", cell: (c) => label(c.customer_type), csv: (c) => label(c.customer_type) },
        { key: "contact", header: "Contact", cell: (c) => c.contact_name ?? "—", csv: (c) => c.contact_name },
        { key: "phone", header: "Téléphone", cell: (c) => c.phone ?? "—", csv: (c) => c.phone },
        { key: "city", header: "Ville", cell: (c) => c.city ?? "—", csv: (c) => c.city },
        { key: "credit", header: "Plafond crédit", cell: (c) => formatMoney(c.credit_limit, currency), align: "right", csv: (c) => c.credit_limit },
      ]}
      fields={fields}
      initial={{ customer_type: "retailer" }}
      toBody={(v) => {
        const r = reader(v);
        return { code: r.str("code"), name: r.str("name"), customer_type: r.str("customer_type"), contact_name: r.opt("contact_name"), phone: r.opt("phone"), email: r.opt("email"), city: r.opt("city"), country: r.opt("country"), credit_limit: r.num("credit_limit"), address: r.opt("address"), notes: r.opt("notes") };
      }}
      writePermission="sales.write"
      noun="Client"
      createLabel="Nouveau client"
      emptyDescription="Ajoutez vos distributeurs, grossistes, détaillants et clients export."
      exportName="clients"
    />
  );
}
