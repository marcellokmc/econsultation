"use client";

import { RequirePermission, SubNav } from "@/components/layout/page-header";

export default function QualityLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequirePermission anyOf={["quality.read"]}>
      <SubNav
        items={[
          { href: "/quality", label: "Points HACCP", exact: true },
          { href: "/quality/monitoring", label: "Surveillance" },
          { href: "/quality/plans", label: "Plans de contrôle" },
          { href: "/quality/checks", label: "Contrôles" },
          { href: "/quality/nc", label: "Non-conformités" },
          { href: "/quality/lots", label: "Décision lots" },
          { href: "/quality/complaints", label: "Réclamations" },
          { href: "/quality/audits", label: "Audits" },
        ]}
      />
      {children}
    </RequirePermission>
  );
}
