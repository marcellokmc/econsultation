"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, ConfirmDialog, StatCard, StatusBadge } from "@/components/ui";
import { DataTable, type Column } from "@/components/data/data-table";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { PageHeader, RequirePermission } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import { toOptions, useAction } from "@/lib/hooks";
import type { PlatformCompany, Sector } from "@/lib/types";
import { ENUMS, enumOptions, label, t } from "@/lib/i18n/fr";
import { formatDate, formatMoney } from "@/lib/format";

const KEY = ["platform", "companies"];

function PlatformPage() {
  const companies = useQuery({ queryKey: KEY, queryFn: () => api.get<PlatformCompany[]>("/platform/companies", undefined, { noTenant: true }) });
  const sectors = useQuery({ queryKey: ["platform", "sectors"], queryFn: () => api.get<Sector[]>("/platform/sectors", undefined, { noTenant: true }), staleTime: Infinity });
  const [creating, setCreating] = useState(false);
  const [suspending, setSuspending] = useState<PlatformCompany | null>(null);
  const [activating, setActivating] = useState<PlatformCompany | null>(null);
  const [subEdit, setSubEdit] = useState<PlatformCompany | null>(null);

  const create = useAction((b: Record<string, unknown>) => api.post("/platform/companies", b, { noTenant: true }), { success: "Entreprise créée avec son administrateur", invalidate: [KEY] });
  const suspend = useAction(({ id, reason }: { id: string; reason: string }) => api.post(`/platform/companies/${id}/suspend`, { reason }, { noTenant: true }), { success: "Entreprise suspendue", invalidate: [KEY] });
  const activate = useAction((id: string) => api.post(`/platform/companies/${id}/activate`, {}, { noTenant: true }), { success: "Entreprise réactivée", invalidate: [KEY] });
  const saveSub = useAction(({ id, body }: { id: string; body: Record<string, unknown> }) => api.put(`/platform/companies/${id}/subscription`, body, { noTenant: true }), { success: "Abonnement mis à jour", invalidate: [KEY] });

  const createFields = useMemo<FieldDef[]>(
    () => [
      { name: "name", label: "Nom de l'entreprise", required: true },
      { name: "legal_name", label: "Raison sociale" },
      { name: "sector", label: "Filière", type: "select", required: true, options: sectors.data ? toOptions(sectors.data, (s) => s.code, (s) => s.label) : enumOptions(ENUMS.sector) },
      { name: "plan", label: "Offre", type: "select", required: true, options: enumOptions(ENUMS.plan) },
      { name: "country", label: "Pays (ISO)", placeholder: "BF" },
      { name: "currency", label: "Devise", placeholder: "XOF" },
      { name: "phone", label: "Téléphone" },
      { name: "email", label: "E-mail de l'entreprise", type: "email" },
      { name: "admin_full_name", label: "Administrateur : nom complet", required: true },
      { name: "admin_email", label: "Administrateur : e-mail", type: "email", required: true },
      { name: "admin_password", label: "Administrateur : mot de passe initial", type: "password", required: true, minLength: 10, wide: true },
    ],
    [sectors.data],
  );
  const subFields: FieldDef[] = [
    { name: "plan", label: "Offre", type: "select", required: true, options: enumOptions(ENUMS.plan) },
    { name: "status", label: "Statut", type: "select", required: true, options: enumOptions(ENUMS.subscriptionStatus) },
    { name: "max_users", label: "Utilisateurs max.", type: "integer", required: true, min: 1 },
    { name: "max_sites", label: "Sites max.", type: "integer", required: true, min: 1 },
    { name: "monthly_price", label: "Prix mensuel (XOF)", type: "integer", required: true, min: 0 },
    { name: "ends_at", label: "Date de fin", type: "date" },
    { name: "notes", label: "Notes", type: "textarea" },
  ];

  const rows = companies.data ?? [];
  const columns: Column<PlatformCompany>[] = [
    { key: "name", header: "Entreprise", cell: (c) => <div><p className="font-medium">{c.name}</p><p className="text-xs text-slate-500">{c.slug}</p></div>, csv: (c) => c.name },
    { key: "sector", header: "Filière", cell: (c) => label(c.sector), csv: (c) => label(c.sector) },
    { key: "users", header: "Utilisateurs actifs", cell: (c) => c.active_users, csv: (c) => c.active_users, align: "right" },
    { key: "plan", header: "Offre", cell: (c) => (c.subscription ? `${label(c.subscription.plan)} · ${formatMoney(c.subscription.monthly_price, "XOF")}/mois` : "—"), csv: (c) => c.subscription?.plan ?? "" },
    { key: "sub", header: "Abonnement", cell: (c) => <StatusBadge status={c.subscription?.status} />, csv: (c) => c.subscription?.status ?? "" },
    { key: "status", header: "Statut", cell: (c) => <div><StatusBadge status={c.status} />{c.suspended_reason && <p className="mt-1 text-xs text-slate-500">{c.suspended_reason}</p>}</div>, csv: (c) => c.status },
    { key: "created", header: "Créée le", cell: (c) => formatDate(c.created_at), csv: (c) => c.created_at },
    {
      key: "actions",
      header: "Actions",
      cell: (c) => (
        <div className="flex flex-wrap gap-1">
          <Button size="sm" variant="ghost" onClick={() => setSubEdit(c)}>Abonnement</Button>
          {c.status === "suspended" ? (
            <Button size="sm" variant="ghost" onClick={() => setActivating(c)}>Réactiver</Button>
          ) : (
            <Button size="sm" variant="ghost" className="text-danger" onClick={() => setSuspending(c)}>Suspendre</Button>
          )}
        </div>
      ),
    },
  ];
  return (
    <>
      <PageHeader title={t.nav.platform} description="Gestion des entreprises clientes, abonnements et comptes administrateurs." actions={<Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" aria-hidden /> Nouvelle entreprise</Button>} />
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <StatCard label="Entreprises" value={rows.length} tone="blue" />
        <StatCard label="Actives" value={rows.filter((c) => c.status === "active").length} tone="green" />
        <StatCard label="Suspendues" value={rows.filter((c) => c.status === "suspended").length} tone="red" />
      </div>
      <DataTable columns={columns} rows={companies.data} rowKey={(c) => c.id} isLoading={companies.isLoading} error={companies.error} onRetry={() => companies.refetch()} exportName="entreprises"
        empty={{ title: "Aucune entreprise", description: "Créez la première entreprise cliente et son compte administrateur.", action: <Button onClick={() => setCreating(true)}>Nouvelle entreprise</Button> }} />
      <FormDialog open={creating} onOpenChange={setCreating} title="Nouvelle entreprise" description="La filière choisie pré-configure unités, catégories, plans de contrôle et points HACCP." fields={createFields} size="lg" initial={{ plan: "starter", country: "BF", currency: "XOF" }}
        onSubmit={async (v) => {
          const r = reader(v);
          await create.mutateAsync({ name: r.str("name"), legal_name: r.opt("legal_name"), sector: r.str("sector"), plan: r.str("plan"), country: r.opt("country") ?? "BF", currency: r.opt("currency") ?? "XOF", phone: r.opt("phone"), email: r.opt("email"), admin_full_name: r.str("admin_full_name"), admin_email: r.str("admin_email"), admin_password: r.str("admin_password") });
        }} />
      <FormDialog open={Boolean(subEdit)} onOpenChange={(o) => !o && setSubEdit(null)} title={`Abonnement — ${subEdit?.name ?? ""}`} fields={subFields}
        initial={subEdit?.subscription ? { ...subEdit.subscription, ends_at: subEdit.subscription.ends_at?.slice(0, 10) } : { plan: "starter", status: "trial", max_users: 5, max_sites: 1, monthly_price: 0 }}
        onSubmit={async (v) => {
          if (!subEdit) return;
          const r = reader(v);
          await saveSub.mutateAsync({ id: subEdit.id, body: { plan: r.str("plan"), status: r.str("status"), max_users: r.int("max_users"), max_sites: r.int("max_sites"), monthly_price: r.int("monthly_price"), ends_at: r.opt("ends_at") ? `${r.str("ends_at")}T23:59:59Z` : null, notes: r.opt("notes") } });
        }} />
      <ConfirmDialog open={Boolean(suspending)} onOpenChange={(o) => !o && setSuspending(null)} title={`Suspendre ${suspending?.name ?? ""}`} description="Les utilisateurs de cette entreprise ne pourront plus se connecter." tone="danger" reason="required" confirmLabel="Suspendre" loading={suspend.isPending}
        onConfirm={async (reason) => {
          if (!suspending) return;
          await suspend.mutateAsync({ id: suspending.id, reason });
          setSuspending(null);
        }} />
      <ConfirmDialog open={Boolean(activating)} onOpenChange={(o) => !o && setActivating(null)} title={`Réactiver ${activating?.name ?? ""}`} confirmLabel="Réactiver" loading={activate.isPending}
        onConfirm={async () => {
          if (!activating) return;
          await activate.mutateAsync(activating.id);
          setActivating(null);
        }} />
    </>
  );
}

export default function Page() {
  return (
    <RequirePermission platform>
      <PlatformPage />
    </RequirePermission>
  );
}
