"use client";

import { RequirePermission, SubNav } from "@/components/layout/page-header";

export default function ProductionLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequirePermission anyOf={["production.read"]}>
      <SubNav items={[{ href: "/production", label: "Ordres de fabrication", exact: true }, { href: "/production/lines", label: "Lignes de production" }]} />
      {children}
    </RequirePermission>
  );
}
