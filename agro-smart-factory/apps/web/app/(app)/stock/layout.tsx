"use client";

import { RequirePermission, SubNav } from "@/components/layout/page-header";

export default function StockLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequirePermission anyOf={["stock.read"]}>
      <SubNav
        items={[
          { href: "/stock", label: "Synthèse", exact: true },
          { href: "/stock/lots", label: "Lots" },
          { href: "/stock/movements", label: "Mouvements" },
          { href: "/stock/receipts", label: "Réceptions" },
          { href: "/stock/inventories", label: "Inventaires" },
          { href: "/stock/alerts", label: "Alertes" },
          { href: "/stock/purchase-orders", label: "Commandes fournisseurs" },
          { href: "/stock/items", label: "Articles", perm: "catalog.read" },
          { href: "/stock/suppliers", label: "Fournisseurs", perm: "catalog.read" },
        ]}
      />
      {children}
    </RequirePermission>
  );
}
