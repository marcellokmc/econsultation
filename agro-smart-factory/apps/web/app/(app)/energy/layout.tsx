"use client";

import { PageHeader, RequirePermission, SubNav } from "@/components/layout/page-header";
import { t } from "@/lib/i18n/fr";

export default function EnergyLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequirePermission anyOf={["energy.read"]}>
      <PageHeader title={t.nav.energy} description="Consommations d'énergie et d'eau, déchets et indicateurs environnementaux." />
      <SubNav items={[{ href: "/energy", label: "Relevés", exact: true }, { href: "/energy/waste", label: "Déchets" }, { href: "/energy/indicators", label: "Indicateurs" }]} />
      {children}
    </RequirePermission>
  );
}
