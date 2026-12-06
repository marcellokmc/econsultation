"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus, UserPlus } from "lucide-react";
import { Button, Card, CardContent, CardHeader, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { FormDialog, reader } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useById, useEmployees } from "@/lib/hooks";
import { employeeName, employeeOptions } from "@/lib/hr-hooks";
import type { Participant, Training } from "@/lib/types";
import { formatDate, formatNumber } from "@/lib/format";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";
import { cn, todayIso } from "@/lib/utils";

export default function TrainingsPage() {
  const { can } = useAuth();
  const writable = can("hr.write");
  const list = useQuery({ queryKey: ["hr", "trainings"], queryFn: () => api.get<Training[]>("/hr/trainings") });
  const [selected, setSelected] = useState<Training | null>(null);
  const participants = useQuery({ queryKey: ["hr", "trainings", selected?.id, "participants"], queryFn: () => api.get<Participant[]>(`/hr/trainings/${selected?.id}/participants`), enabled: Boolean(selected) });
  const employees = useEmployees().data;
  const empMap = useById(employees);
  const [creating, setCreating] = useState(false);
  const [adding, setAdding] = useState(false);
  const create = useAction((b: unknown) => api.post<Training>("/hr/trainings", b), { success: "Formation enregistrée", invalidate: [["hr", "trainings"]], onSuccess: (t) => setSelected(t) });
  const addP = useAction((b: unknown) => api.post<Participant>(`/hr/trainings/${selected?.id}/participants`, b), { success: "Participant ajouté", invalidate: [["hr", "trainings"]] });
  return (
    <div className="grid gap-4 xl:grid-cols-5">
      <div className="xl:col-span-3">
        <DataTable
          columns={[
            { key: "d", header: "Date", cell: (t) => formatDate(t.session_date), csv: (t) => t.session_date },
            { key: "t", header: "Formation", cell: (t) => <div><p className="font-medium">{t.title}</p><p className="text-xs text-slate-500">{t.topic ?? ""}</p></div>, csv: (t) => t.title },
            { key: "p", header: "Organisme", cell: (t) => t.provider ?? "—", csv: (t) => t.provider },
            { key: "h", header: "Durée", cell: (t) => `${formatNumber(t.duration_hours)} h`, align: "right", csv: (t) => t.duration_hours },
            { key: "v", header: "Validité", cell: (t) => (t.validity_months ? `${t.validity_months} mois` : "—"), csv: (t) => t.validity_months },
          ]}
          rows={list.data}
          rowKey={(t) => t.id}
          isLoading={list.isLoading}
          error={list.error}
          onRetry={() => list.refetch()}
          onRowClick={(t) => setSelected(t)}
          rowClassName={(t) => cn(selected?.id === t.id && "bg-brand-green/5")}
          exportName="formations"
          toolbar={writable && <Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" aria-hidden /> Nouvelle formation</Button>}
          empty={{ title: "Aucune formation", description: "Enregistrez les sessions de formation (hygiène, sécurité, HACCP…)." }}
        />
      </div>
      <Card className="xl:col-span-2">
        <CardHeader
          title={selected ? `Participants — ${selected.title}` : "Participants"}
          description={selected ? `Session du ${formatDate(selected.session_date)}` : "Sélectionnez une formation dans la liste."}
          actions={selected && writable ? <Button size="sm" onClick={() => setAdding(true)}><UserPlus className="h-4 w-4" aria-hidden /> Ajouter</Button> : undefined}
        />
        <CardContent>
          {selected && (
            <DataTable
              columns={[
                { key: "e", header: "Employé", cell: (p) => employeeName(empMap.get(p.employee_id)), csv: (p) => employeeName(empMap.get(p.employee_id)) },
                { key: "r", header: "Résultat", cell: (p) => <StatusBadge status={p.result} />, csv: (p) => label(p.result) },
                { key: "v", header: "Valide jusqu'au", cell: (p) => formatDate(p.valid_until), csv: (p) => p.valid_until },
              ]}
              rows={participants.data}
              rowKey={(p) => p.id}
              isLoading={participants.isLoading}
              error={participants.error}
              onRetry={() => participants.refetch()}
              empty={{ title: "Aucun participant", description: "Ajoutez les employés ayant suivi la session." }}
            />
          )}
        </CardContent>
      </Card>
      <FormDialog open={creating} onOpenChange={setCreating} title="Nouvelle formation" initial={{ session_date: todayIso() }}
        fields={[
          { name: "title", label: "Intitulé", required: true, wide: true },
          { name: "topic", label: "Thème" },
          { name: "provider", label: "Organisme" },
          { name: "session_date", label: "Date", type: "date", required: true },
          { name: "duration_hours", label: "Durée (heures)", type: "number", required: true, positive: true },
          { name: "validity_months", label: "Validité (mois)", type: "integer", min: 1, hint: "Calcule automatiquement la date de fin de validité des participants." },
        ]}
        onSubmit={async (v) => { const r = reader(v); await create.mutateAsync({ title: r.str("title"), topic: r.opt("topic"), provider: r.opt("provider"), session_date: r.str("session_date"), duration_hours: r.num("duration_hours"), validity_months: r.int("validity_months") }); }} />
      <FormDialog open={adding} onOpenChange={setAdding} title="Ajouter un participant" initial={{ result: "attended" }}
        fields={[
          { name: "employee_id", label: "Employé", type: "select", required: true, options: employeeOptions(employees), wide: true },
          { name: "result", label: "Résultat", type: "select", required: true, options: enumOptions(ENUMS.participantResult) },
          { name: "valid_until", label: "Valide jusqu'au", type: "date", hint: "Laisser vide pour la calculer depuis la validité de la formation." },
        ]}
        onSubmit={async (v) => { const r = reader(v); await addP.mutateAsync({ employee_id: r.str("employee_id"), result: r.str("result"), valid_until: r.opt("valid_until") }); }} />
    </div>
  );
}
