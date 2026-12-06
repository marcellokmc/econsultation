"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Badge, Button, Dialog, Field, Input, Textarea } from "@/components/ui";
import { DataTable, type Column } from "@/components/data/data-table";
import { ServerError } from "@/components/forms/form-dialog";
import { RequirePermission } from "@/components/layout/page-header";
import { api, describeError } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import type { PermissionOut, RoleOut } from "@/lib/schemas";
import { PERMISSION_MODULE_LABELS } from "@/lib/i18n/fr";

interface Draft {
  id?: string;
  code: string;
  name: string;
  description: string;
  permissions: Set<string>;
}

function RoleEditor({ draft, onClose, perms }: { draft: Draft; onClose: () => void; perms: PermissionOut[] }) {
  const [d, setD] = useState<Draft>(draft);
  const [err, setErr] = useState<{ message: string; lines: string[] } | null>(null);
  const [touched, setTouched] = useState(false);
  const save = useAction(
    (body: { code: string; name: string; description: string | null; permissions: string[] }) => (d.id ? api.put<RoleOut>(`/company/roles/${d.id}`, body) : api.post<RoleOut>("/company/roles", body)),
    { success: "Rôle enregistré", invalidate: [["company", "roles"]] },
  );
  const byModule = useMemo(() => {
    const m = new Map<string, PermissionOut[]>();
    for (const p of perms) m.set(p.module, [...(m.get(p.module) ?? []), p]);
    return [...m.entries()];
  }, [perms]);
  const toggle = (code: string) =>
    setD((x) => {
      const s = new Set(x.permissions);
      if (s.has(code)) s.delete(code);
      else s.add(code);
      return { ...x, permissions: s };
    });
  const invalidCode = !/^[a-z0-9_]{2,50}$/.test(d.code);
  const invalidName = d.name.trim().length < 2;
  const submit = async () => {
    setTouched(true);
    if (invalidCode || invalidName) return;
    setErr(null);
    try {
      await save.mutateAsync({ code: d.code, name: d.name.trim(), description: d.description.trim() || null, permissions: [...d.permissions] });
      onClose();
    } catch (e) {
      setErr(describeError(e));
    }
  };
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={d.id ? `Modifier le rôle ${d.name}` : "Nouveau rôle"}
      size="lg"
      footer={
        <>
          <Button variant="outline" onClick={onClose}>
            Annuler
          </Button>
          <Button onClick={submit} loading={save.isPending}>
            Enregistrer
          </Button>
        </>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="role-code" label="Code" required error={touched && invalidCode ? "Lettres minuscules, chiffres et _ (2 à 50)" : undefined}>
          <Input id="role-code" value={d.code} disabled={Boolean(d.id)} onChange={(e) => setD({ ...d, code: e.target.value })} aria-invalid={touched && invalidCode} />
        </Field>
        <Field id="role-name" label="Libellé" required error={touched && invalidName ? "Champ obligatoire" : undefined}>
          <Input id="role-name" value={d.name} onChange={(e) => setD({ ...d, name: e.target.value })} aria-invalid={touched && invalidName} />
        </Field>
        <Field id="role-desc" label="Description" className="sm:col-span-2">
          <Textarea id="role-desc" value={d.description} onChange={(e) => setD({ ...d, description: e.target.value })} rows={2} />
        </Field>
      </div>
      <fieldset className="mt-4">
        <legend className="mb-2 text-sm font-semibold">Permissions ({d.permissions.size})</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          {byModule.map(([mod, list]) => (
            <div key={mod} className="rounded-md border border-slate-200 p-3">
              <p className="mb-2 text-sm font-medium">{PERMISSION_MODULE_LABELS[mod] ?? mod}</p>
              <ul className="space-y-1.5">
                {list.map((p) => (
                  <li key={p.code}>
                    <label className="flex cursor-pointer items-start gap-2 text-sm">
                      <input type="checkbox" className="mt-0.5 h-4 w-4 accent-brand-green" checked={d.permissions.has(p.code)} onChange={() => toggle(p.code)} />
                      <span>
                        {p.description} <span className="text-xs text-slate-400">({p.code})</span>
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </fieldset>
      {err && <ServerError error={err} />}
    </Dialog>
  );
}

function RolesPage() {
  const roles = useQuery({ queryKey: ["company", "roles"], queryFn: () => api.get<RoleOut[]>("/company/roles") });
  const perms = useQuery({ queryKey: ["company", "permissions"], queryFn: () => api.get<PermissionOut[]>("/company/permissions"), staleTime: Infinity });
  const [draft, setDraft] = useState<Draft | null>(null);
  const columns: Column<RoleOut>[] = [
    { key: "name", header: "Rôle", cell: (r) => <span className="font-medium">{r.name}</span>, csv: (r) => r.name },
    { key: "code", header: "Code", cell: (r) => <code className="text-xs">{r.code}</code>, csv: (r) => r.code },
    { key: "type", header: "Type", cell: (r) => (r.is_system ? <Badge tone="blue">Système</Badge> : <Badge tone="green">Personnalisé</Badge>) },
    { key: "perms", header: "Permissions", cell: (r) => r.permissions.length, csv: (r) => r.permissions.join(" "), align: "right" },
    {
      key: "actions",
      header: "Actions",
      cell: (r) =>
        r.is_system ? (
          <span className="text-xs text-slate-400">Non modifiable</span>
        ) : (
          <Button size="sm" variant="ghost" onClick={() => setDraft({ id: r.id, code: r.code, name: r.name, description: r.description ?? "", permissions: new Set(r.permissions) })}>
            Modifier
          </Button>
        ),
    },
  ];
  return (
    <>
      <DataTable
        columns={columns}
        rows={roles.data}
        rowKey={(r) => r.id}
        isLoading={roles.isLoading}
        error={roles.error}
        onRetry={() => roles.refetch()}
        exportName="roles"
        toolbar={
          <Button onClick={() => setDraft({ code: "", name: "", description: "", permissions: new Set() })} disabled={!perms.data}>
            <Plus className="h-4 w-4" aria-hidden /> Nouveau rôle
          </Button>
        }
      />
      {draft && perms.data && <RoleEditor draft={draft} perms={perms.data} onClose={() => setDraft(null)} />}
    </>
  );
}

export default function Page() {
  return (
    <RequirePermission anyOf={["users.manage"]}>
      <RolesPage />
    </RequirePermission>
  );
}
