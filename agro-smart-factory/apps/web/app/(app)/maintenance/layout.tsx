"use client";

import { PageHeader, RequirePermission, SubNav } from "@/components/layout/page-header";
import { t } from "@/lib/i18n/fr";

export default function MaintenanceLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequirePermission anyOf={["maintenance.read"]}>
      <PageHeader title={t.nav.maintenance} description="Parc machines, maintenance préventive et interventions." />
      <SubNav
        items={[
          { href: "/maintenance", label: "Interventions", exact: true },
          { href: "/maintenance/machines", label: "Machines" },
          { href: "/maintenance/plans", label: "Plans préventifs" },
          { href: "/maintenance/kpis", label: "Indicateurs" },
        ]}
      />
      {children}
    </RequirePermission>
  );
}
