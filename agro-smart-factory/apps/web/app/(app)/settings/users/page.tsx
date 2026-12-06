"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, ConfirmDialog, StatusBadge } from "@/components/ui";
import { DataTable, type Column } from "@/components/data/data-table";
import { FormDialog, reader, type FieldDef } from "@/components/forms/form-dialog";
import { RequirePermission } from "@/components/layout/page-header";
import { api } from "@/lib/api";
import { namedOptions, toOptions, useAction, useSites } from "@/lib/hooks";
import type { CompanyUserOut, RoleOut } from "@/lib/schemas";
import { formatDateTime } from "@/lib/format";

function UsersPage() {
  const users = useQuery({ queryKey: ["company", "users"], queryFn: () => api.get<CompanyUserOut[]>("/company/users") });
  const roles = useQuery({ queryKey: ["company", "roles"], queryFn: () => api.get<RoleOut[]>("/company/roles") });
  const sites = useSites();
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<CompanyUserOut | null>(null);
  const [toggling, setToggling] = useState<CompanyUserOut | null>(null);
  const roleOpts = toOptions(roles.data, (r) => r.code, (r) => r.name);
  const siteOpts = namedOptions(sites.data);
  const create = useAction((b: Record<string, unknown>) => api.post<CompanyUserOut>("/company/users", b), { success: "Utilisateur créé", invalidate: [["company", "users"]] });
  const update = useAction(({ id, body }: { id: string; body: Record<string, unknown> }) => api.patch<CompanyUserOut>(`/company/users/${id}`, body), { success: "Utilisateur mis à jour", invalidate: [["company", "users"]] });

  const createFields = useMemo<FieldDef[]>(
    () => [
      { name: "full_name", label: "Nom complet", required: true },
      { name: "email", label: "E-mail", type: "email", required: true },
      { name: "phone", label: "Téléphone" },
      { name: "role_code", label: "Rôle", type: "select", required: true, options: roleOpts },
      { name: "site_id", label: "Site", type: "select", options: siteOpts },
      { name: "password", label: "Mot de passe initial", type: "password", required: true, minLength: 10, hint: "10 caractères minimum, à changer à la première connexion" },
    ],
    [roleOpts, siteOpts],
  );
  const editFields = useMemo<FieldDef[]>(
    () => [
      { name: "full_name", label: "Nom complet", required: true },
      { name: "phone", label: "Téléphone" },
      { name: "role_code", label: "Rôle", type: "select", required: true, options: roleOpts },
      { name: "site_id", label: "Site", type: "select", options: siteOpts },
    ],
    [roleOpts, siteOpts],
  );

  const columns: Column<CompanyUserOut>[] = [
    { key: "name", header: "Nom", cell: (u) => <span className="font-medium">{u.full_name}</span>, csv: (u) => u.full_name },
    { key: "email", header: "E-mail", cell: (u) => u.email, csv: (u) => u.email },
    { key: "role", header: "Rôle", cell: (u) => u.role_name, csv: (u) => u.role_name },
    { key: "status", header: "Statut", cell: (u) => <StatusBadge status={u.is_active ? "active" : "inactive"} />, csv: (u) => (u.is_active ? "Actif" : "Inactif") },
    { key: "login", header: "Dernière connexion", cell: (u) => formatDateTime(u.last_login_at), csv: (u) => u.last_login_at ?? "" },
    {
      key: "actions",
      header: "Actions",
      cell: (u) => (
        <div className="flex gap-1">
          <Button size="sm" variant="ghost" onClick={() => setEditing(u)}>
            Modifier
          </Button>
          <Button size="sm" variant="ghost" className={u.is_active ? "text-danger" : ""} onClick={() => setToggling(u)}>
            {u.is_active ? "Désactiver" : "Réactiver"}
          </Button>
        </div>
      ),
    },
  ];

  return (
    <>
      <DataTable
        columns={columns}
        rows={users.data}
        rowKey={(u) => u.user_id}
        isLoading={users.isLoading}
        error={users.error}
        onRetry={() => users.refetch()}
        exportName="utilisateurs"
        toolbar={
          <Button onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" aria-hidden /> Nouvel utilisateur
          </Button>
        }
        empty={{ title: "Aucun utilisateur", description: "Créez les comptes de vos collaborateurs et attribuez-leur un rôle.", action: <Button onClick={() => setCreating(true)}>Nouvel utilisateur</Button> }}
      />
      <FormDialog
        open={creating}
        onOpenChange={setCreating}
        title="Nouvel utilisateur"
        description="Crée un nouveau compte. Une adresse e-mail déjà utilisée est refusée : le rattachement d'un compte existant se fait par l'administration de la plateforme."
        fields={createFields}
        onSubmit={async (v) => {
          const r = reader(v);
          await create.mutateAsync({ full_name: r.str("full_name"), email: r.str("email"), phone: r.opt("phone"), role_code: r.str("role_code"), site_id: r.opt("site_id"), password: r.str("password") });
        }}
      />
      <FormDialog
        open={Boolean(editing)}
        onOpenChange={(o) => !o && setEditing(null)}
        title={`Modifier ${editing?.full_name ?? ""}`}
        fields={editFields}
        initial={editing ?? undefined}
        onSubmit={async (v) => {
          if (!editing) return;
          const r = reader(v);
          await update.mutateAsync({ id: editing.user_id, body: { full_name: r.str("full_name"), phone: r.opt("phone"), role_code: r.str("role_code"), site_id: r.opt("site_id") } });
        }}
      />
      <ConfirmDialog
        open={Boolean(toggling)}
        onOpenChange={(o) => !o && setToggling(null)}
        title={toggling?.is_active ? "Désactiver l'utilisateur" : "Réactiver l'utilisateur"}
        description={toggling?.is_active ? `${toggling.full_name} ne pourra plus se connecter à cette entreprise.` : `${toggling?.full_name ?? ""} pourra de nouveau se connecter.`}
        tone={toggling?.is_active ? "danger" : "primary"}
        loading={update.isPending}
        onConfirm={async () => {
          if (!toggling) return;
          await update.mutateAsync({ id: toggling.user_id, body: { is_active: !toggling.is_active } });
          setToggling(null);
        }}
      />
    </>
  );
}

export default function Page() {
  return (
    <RequirePermission anyOf={["users.manage"]}>
      <UsersPage />
    </RequirePermission>
  );
}
