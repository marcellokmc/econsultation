"use client";

import { PageHeader, RequirePermission, SubNav } from "@/components/layout/page-header";
import { t } from "@/lib/i18n/fr";

export default function HrLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequirePermission anyOf={["hr.read"]}>
      <PageHeader title={t.nav.hr} description="Personnel, présences, formations et habilitations." />
      <SubNav
        items={[
          { href: "/hr", label: "Employés", exact: true },
          { href: "/hr/attendance", label: "Présences" },
          { href: "/hr/trainings", label: "Formations" },
          { href: "/hr/qualifications", label: "Habilitations" },
          { href: "/hr/organisation", label: "Postes et équipes" },
        ]}
      />
      {children}
    </RequirePermission>
  );
}
