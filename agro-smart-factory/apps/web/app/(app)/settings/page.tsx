"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, Card, CardContent, CardHeader, ErrorState, PageSkeleton, StatusBadge } from "@/components/ui";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { RequirePermission } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction } from "@/lib/hooks";
import type { CompanyOut, SubscriptionOut } from "@/lib/schemas";
import { formatDate, formatMoney, formatNumber } from "@/lib/format";
import { label } from "@/lib/i18n/fr";

const companyFields: FieldDef[] = [
  { name: "name", label: "Nom commercial", required: true },
  { name: "legal_name", label: "Raison sociale" },
  { name: "tax_id", label: "IFU / N° fiscal" },
  { name: "phone", label: "Téléphone" },
  { name: "email", label: "E-mail", type: "email" },
  { name: "currency", label: "Devise (code ISO)", placeholder: "XOF" },
  { name: "address", label: "Adresse", type: "textarea" },
];

const settingsFields: FieldDef[] = [
  { name: "labor_rate_per_hour", label: "Taux main-d'œuvre (par heure)", type: "number", min: 0 },
  { name: "energy_cost_per_kwh", label: "Coût de l'énergie (par kWh)", type: "number", min: 0 },
  { name: "machine_rate_per_hour", label: "Taux machine (par heure)", type: "number", min: 0 },
  { name: "overhead_rate_pct", label: "Frais généraux (%)", type: "number", min: 0 },
  { name: "default_tax_rate_pct", label: "TVA par défaut (%)", type: "number", min: 0 },
  { name: "expiry_alert_days", label: "Alerte péremption (jours)", type: "integer", min: 1 },
];

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b border-slate-50 py-1.5 text-sm last:border-0">
      <dt className="text-slate-500">{k}</dt>
      <dd className="text-right font-medium">{v ?? "—"}</dd>
    </div>
  );
}

function CompanyPage() {
  const { refreshMe } = useAuth();
  const company = useQuery({ queryKey: ["company"], queryFn: () => api.get<CompanyOut>("/company") });
  const sub = useQuery({ queryKey: ["company", "subscription"], queryFn: () => api.get<SubscriptionOut | null>("/company/subscription") });
  const [editInfo, setEditInfo] = useState(false);
  const [editSettings, setEditSettings] = useState(false);
  const update = useAction((body: Record<string, unknown>) => api.patch<CompanyOut>("/company", body), { success: "Entreprise mise à jour", invalidate: [["company"]], onSuccess: () => void refreshMe() });
  const updateSettings = useAction((body: Record<string, unknown>) => api.put<CompanyOut>("/company/settings", body), { success: "Paramètres de coûts enregistrés", invalidate: [["company"]] });

  if (company.isLoading) return <PageSkeleton />;
  if (company.error || !company.data) return <ErrorState error={company.error} onRetry={() => company.refetch()} />;
  const c = company.data;
  const s = c.settings as Record<string, number | string | null | undefined>;
  const cur = c.currency;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader title="Informations de l'entreprise" actions={<Button size="sm" variant="outline" onClick={() => setEditInfo(true)}>Modifier</Button>} />
        <CardContent>
          <dl>
            <Row k="Nom" v={c.name} />
            <Row k="Raison sociale" v={c.legal_name} />
            <Row k="Filière" v={label(c.sector)} />
            <Row k="Pays" v={c.country} />
            <Row k="Devise" v={c.currency} />
            <Row k="IFU" v={c.tax_id} />
            <Row k="Téléphone" v={c.phone} />
            <Row k="E-mail" v={c.email} />
            <Row k="Adresse" v={c.address} />
            <Row k="Statut" v={<StatusBadge status={c.status} />} />
          </dl>
        </CardContent>
      </Card>
      <Card>
        <CardHeader title="Paramètres de coûts de revient" description="Utilisés pour le calcul du coût réel des ordres de fabrication." actions={<Button size="sm" variant="outline" onClick={() => setEditSettings(true)}>Modifier</Button>} />
        <CardContent>
          <dl>
            <Row k="Taux main-d'œuvre / h" v={formatMoney(s.labor_rate_per_hour, cur)} />
            <Row k="Énergie / kWh" v={formatMoney(s.energy_cost_per_kwh, cur)} />
            <Row k="Taux machine / h" v={formatMoney(s.machine_rate_per_hour, cur)} />
            <Row k="Frais généraux" v={`${formatNumber(s.overhead_rate_pct)} %`} />
            <Row k="TVA par défaut" v={`${formatNumber(s.default_tax_rate_pct)} %`} />
            <Row k="Alerte péremption" v={`${formatNumber(s.expiry_alert_days)} jours`} />
          </dl>
        </CardContent>
      </Card>
      <Card className="lg:col-span-2">
        <CardHeader title="Abonnement" />
        <CardContent>
          {sub.data ? (
            <dl className="grid gap-x-8 sm:grid-cols-2">
              <Row k="Offre" v={label(sub.data.plan)} />
              <Row k="Statut" v={<StatusBadge status={sub.data.status} />} />
              <Row k="Début" v={formatDate(sub.data.starts_at)} />
              <Row k="Fin" v={formatDate(sub.data.ends_at)} />
              <Row k="Utilisateurs max." v={sub.data.max_users} />
              <Row k="Sites max." v={sub.data.max_sites} />
              <Row k="Prix mensuel" v={formatMoney(sub.data.monthly_price, cur)} />
            </dl>
          ) : (
            <p className="text-sm text-slate-500">{sub.isLoading ? "Chargement…" : "Aucun abonnement enregistré."}</p>
          )}
        </CardContent>
      </Card>
      <FormDialog
        open={editInfo}
        onOpenChange={setEditInfo}
        title="Modifier l'entreprise"
        fields={companyFields}
        initial={c}
        onSubmit={async (v) => {
          const r = reader(v);
          await update.mutateAsync({ name: r.str("name"), legal_name: r.opt("legal_name"), tax_id: r.opt("tax_id"), phone: r.opt("phone"), email: r.opt("email"), currency: r.opt("currency"), address: r.opt("address") });
        }}
      />
      <FormDialog
        open={editSettings}
        onOpenChange={setEditSettings}
        title="Paramètres de coûts"
        fields={settingsFields}
        initial={s}
        onSubmit={async (v) => {
          const r = reader(v);
          const num = (k: string) => (r.num(k) === null ? null : Number(r.num(k)));
          await updateSettings.mutateAsync({
            labor_rate_per_hour: num("labor_rate_per_hour"),
            energy_cost_per_kwh: num("energy_cost_per_kwh"),
            machine_rate_per_hour: num("machine_rate_per_hour"),
            overhead_rate_pct: num("overhead_rate_pct"),
            default_tax_rate_pct: num("default_tax_rate_pct"),
            expiry_alert_days: r.int("expiry_alert_days"),
          });
        }}
      />
    </div>
  );
}

export default function Page() {
  return (
    <RequirePermission anyOf={["company.manage"]}>
      <CompanyPage />
    </RequirePermission>
  );
}
