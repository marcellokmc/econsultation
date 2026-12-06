import type { LucideIcon } from "lucide-react";
import { Bot, Boxes, ClipboardCheck, Factory, FileText, Gauge, GitBranch, LayoutDashboard, Settings, ShieldCheck, ShoppingCart, Users, Wallet, Wrench, Zap, BookOpen } from "lucide-react";
import { t } from "./i18n/fr";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  /** Shown if the user has ANY of these permissions. */
  anyOf: string[];
  platformOnly?: boolean;
}

/** Sidebar order is fixed by the product specification. */
export const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: t.nav.dashboard, icon: LayoutDashboard, anyOf: ["dashboard.read"] },
  { href: "/production", label: t.nav.production, icon: Factory, anyOf: ["production.read"] },
  { href: "/stock", label: t.nav.stock, icon: Boxes, anyOf: ["stock.read"] },
  { href: "/quality", label: t.nav.quality, icon: ClipboardCheck, anyOf: ["quality.read"] },
  { href: "/maintenance", label: t.nav.maintenance, icon: Wrench, anyOf: ["maintenance.read"] },
  { href: "/recipes", label: t.nav.recipes, icon: BookOpen, anyOf: ["recipes.read"] },
  { href: "/sales", label: t.nav.sales, icon: ShoppingCart, anyOf: ["sales.read"] },
  { href: "/finance", label: t.nav.finance, icon: Wallet, anyOf: ["finance.read"] },
  { href: "/hr", label: t.nav.hr, icon: Users, anyOf: ["hr.read"] },
  { href: "/traceability", label: t.nav.traceability, icon: GitBranch, anyOf: ["traceability.read"] },
  { href: "/energy", label: t.nav.energy, icon: Zap, anyOf: ["energy.read"] },
  { href: "/documents", label: t.nav.documents, icon: FileText, anyOf: ["documents.read"] },
  { href: "/ai", label: t.nav.ai, icon: Bot, anyOf: ["ai.use"] },
  { href: "/settings", label: t.nav.settings, icon: Settings, anyOf: ["users.manage", "company.manage"] },
  { href: "/platform", label: t.nav.platform, icon: ShieldCheck, anyOf: [], platformOnly: true },
];

export function visibleNavItems(permissions: ReadonlySet<string> | readonly string[], isPlatformAdmin: boolean): NavItem[] {
  const set = permissions instanceof Set ? permissions : new Set(permissions as readonly string[]);
  return NAV_ITEMS.filter((it) => (it.platformOnly ? isPlatformAdmin : it.anyOf.some((p) => set.has(p))));
}

/** First page the user can open (used after login). */
export function homeFor(permissions: ReadonlySet<string> | readonly string[], isPlatformAdmin: boolean): string {
  return visibleNavItems(permissions, isPlatformAdmin)[0]?.href ?? "/sync";
}

export const SYNC_ICON = Gauge;
