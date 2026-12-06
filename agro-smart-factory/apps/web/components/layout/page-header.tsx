"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { ShieldAlert } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { EmptyState } from "@/components/ui";
import { cn } from "@/lib/utils";

export function PageHeader({ title, description, actions, back }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; back?: { href: string; label: string } }) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        {back && (
          <Link href={back.href} className="mb-1 inline-block text-sm text-brand-green hover:underline">
            ← {back.label}
          </Link>
        )}
        <h1 className="text-xl font-bold text-brand-blue sm:text-2xl">{title}</h1>
        {description && <p className="mt-1 text-sm text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export interface SubNavItem {
  href: string;
  label: string;
  perm?: string;
  exact?: boolean;
}

/** Module sub-navigation (links, keyboard accessible, scrollable on mobile). */
export function SubNav({ items }: { items: SubNavItem[] }) {
  const pathname = usePathname();
  const { can } = useAuth();
  return (
    <nav aria-label="Sous-navigation" className="no-print mb-4 overflow-x-auto border-b border-slate-200">
      <ul className="flex gap-1">
        {items
          .filter((i) => !i.perm || can(i.perm))
          .map((i) => {
            const active = i.exact ? pathname === i.href : pathname === i.href || pathname.startsWith(`${i.href}/`);
            return (
              <li key={i.href}>
                <Link
                  href={i.href}
                  aria-current={active ? "page" : undefined}
                  className={cn("-mb-px block border-b-2 px-3 py-2 text-sm font-medium whitespace-nowrap", active ? "border-brand-green text-brand-green" : "border-transparent text-slate-600 hover:text-brand-blue")}
                >
                  {i.label}
                </Link>
              </li>
            );
          })}
      </ul>
    </nav>
  );
}

/** Renders children only when the user holds one of the permissions (UI only; the API decides). */
export function RequirePermission({ anyOf, platform, children }: { anyOf?: string[]; platform?: boolean; children: ReactNode }) {
  const { canAny, me } = useAuth();
  const ok = platform ? Boolean(me?.is_platform_admin) : canAny(...(anyOf ?? []));
  if (!ok)
    return (
      <EmptyState
        icon={<ShieldAlert className="h-6 w-6" />}
        title="Accès non autorisé"
        description="Votre rôle ne donne pas accès à ce module. Contactez l'administrateur de votre entreprise."
      />
    );
  return <>{children}</>;
}
