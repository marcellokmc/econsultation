"use client";

import { PageHeader, RequirePermission, SubNav } from "@/components/layout/page-header";
import { t } from "@/lib/i18n/fr";

export default function SettingsLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequirePermission anyOf={["users.manage", "company.manage"]}>
      <PageHeader title={t.nav.settings} description="Entreprise, utilisateurs, rôles, sites, entrepôts et unités." />
      <SubNav
        items={[
          { href: "/settings", label: "Entreprise", perm: "company.manage", exact: true },
          { href: "/settings/users", label: "Utilisateurs", perm: "users.manage" },
          { href: "/settings/roles", label: "Rôles", perm: "users.manage" },
          { href: "/settings/sites", label: "Sites", perm: "sites.manage" },
          { href: "/settings/warehouses", label: "Entrepôts", perm: "sites.manage" },
          { href: "/settings/units", label: "Unités et catégories", perm: "catalog.read" },
          { href: "/settings/audit", label: "Journal d'audit", perm: "audit.read" },
        ]}
      />
      {children}
    </RequirePermission>
  );
}
