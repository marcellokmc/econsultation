"use client";

import { RequirePermission, SubNav } from "@/components/layout/page-header";

export default function SalesLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequirePermission anyOf={["sales.read"]}>
      <SubNav
        items={[
          { href: "/sales", label: "Commandes", exact: true },
          { href: "/sales/shipments", label: "Livraisons" },
          { href: "/sales/invoices", label: "Factures" },
          { href: "/sales/customers", label: "Clients" },
          { href: "/sales/prices", label: "Tarifs" },
          { href: "/sales/analytics", label: "Analyses" },
        ]}
      />
      {children}
    </RequirePermission>
  );
}
