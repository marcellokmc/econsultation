"use client";

import { CrudSection } from "@/components/data/crud-section";
import { reader } from "@/components/forms/form-dialog";
import { api } from "@/lib/api";
import type { Position, Team } from "@/lib/types";
import { ENUMS, enumOptions, label } from "@/lib/i18n/fr";

export default function OrganisationPage() {
  return (
    <div className="space-y-6">
      <section>
        <h2 className="mb-2 text-base font-semibold">Postes</h2>
        <CrudSection<Position>
          queryKey={["hr", "positions"]}
          fetch={() => api.get<Position[]>("/hr/positions")}
          columns={[
            { key: "t", header: "Intitulé", cell: (p) => <span className="font-medium">{p.title}</span>, csv: (p) => p.title },
            { key: "d", header: "Service", cell: (p) => p.department ?? "—", csv: (p) => p.department },
          ]}
          fields={[{ name: "title", label: "Intitulé", required: true }, { name: "department", label: "Service" }]}
          toBody={(v) => { const r = reader(v); return { title: r.str("title"), department: r.opt("department") }; }}
          create={(b) => api.post("/hr/positions", b)}
          writePermission="hr.write"
          noun="Poste"
          createLabel="Nouveau poste"
          emptyDescription="Définissez les postes de travail (opérateur, chef d'équipe…)."
          exportName="postes"
        />
      </section>
      <section>
        <h2 className="mb-2 text-base font-semibold">Équipes</h2>
        <CrudSection<Team>
          queryKey={["hr", "teams"]}
          fetch={() => api.get<Team[]>("/hr/teams")}
          columns={[
            { key: "n", header: "Équipe", cell: (t) => <span className="font-medium">{t.name}</span>, csv: (t) => t.name },
            { key: "s", header: "Poste horaire", cell: (t) => (t.shift ? label(t.shift) : "—"), csv: (t) => (t.shift ? label(t.shift) : "") },
            { key: "h", header: "Horaires", cell: (t) => (t.shift_start && t.shift_end ? `${t.shift_start} – ${t.shift_end}` : "—"), csv: (t) => (t.shift_start ? `${t.shift_start}-${t.shift_end}` : "") },
          ]}
          fields={[
            { name: "name", label: "Nom", required: true },
            { name: "shift", label: "Poste horaire", type: "select", options: enumOptions(ENUMS.shift) },
            { name: "shift_start", label: "Début", type: "time" },
            { name: "shift_end", label: "Fin", type: "time" },
          ]}
          toBody={(v) => { const r = reader(v); return { name: r.str("name"), shift: r.opt("shift"), shift_start: r.opt("shift_start"), shift_end: r.opt("shift_end") }; }}
          create={(b) => api.post("/hr/teams", b)}
          writePermission="hr.write"
          noun="Équipe"
          createLabel="Nouvelle équipe"
          emptyDescription="Organisez votre personnel en équipes et postes horaires."
          exportName="equipes"
        />
      </section>
    </div>
  );
}
