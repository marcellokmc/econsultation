"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button, Input, StatusBadge } from "@/components/ui";
import { DataTable } from "@/components/data/data-table";
import { PageHeader, RequirePermission } from "@/components/layout/page-header";
import { RecipeVersionDialog, type RecipeCreateBody } from "@/components/recipes/recipe-version-dialog";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction, useById, useItems, usePaging } from "@/lib/hooks";
import type { RecipeOut } from "@/lib/schemas";
import type { Page } from "@/lib/types";
import { t } from "@/lib/i18n/fr";

function RecipesPage() {
  const { can } = useAuth();
  const router = useRouter();
  const paging = usePaging(25);
  const [q, setQ] = useState("");
  const list = useQuery({ queryKey: ["recipes", paging.page, q], queryFn: () => api.get<Page<RecipeOut>>("/recipes", { page: paging.page, page_size: paging.pageSize, q }) });
  const items = useById(useItems().data);
  const [open, setOpen] = useState(false);
  const create = useAction((b: RecipeCreateBody) => api.post<RecipeOut>("/recipes", b), { success: "Recette créée (version 1 en brouillon)", invalidate: [["recipes"]], onSuccess: (r) => router.push(`/recipes/${r.id}`) });
  const btn = can("recipes.write") ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" aria-hidden /> Nouvelle recette</Button> : null;
  return (
    <>
      <PageHeader title={t.nav.recipes} description="Nomenclatures versionnées, coûts théoriques et calcul de besoins. Données confidentielles." actions={btn} />
      <DataTable
        columns={[
          { key: "code", header: "Code", cell: (r) => <code className="text-xs">{r.code}</code>, csv: (r) => r.code },
          { key: "name", header: "Recette", cell: (r) => <span className="font-medium">{r.name}</span>, csv: (r) => r.name },
          { key: "product", header: "Produit", cell: (r) => items.get(r.product_item_id)?.name ?? "—", csv: (r) => items.get(r.product_item_id)?.name },
          { key: "versions", header: "Versions", cell: (r) => r.versions.length, align: "right", csv: (r) => r.versions.length },
          { key: "approved", header: "Version approuvée", cell: (r) => { const a = r.versions.find((v) => v.status === "approved"); return a ? <span>v{a.version} <StatusBadge status="approved" /></span> : <StatusBadge status="draft" />; } },
        ]}
        rows={list.data?.items}
        rowKey={(r) => r.id}
        isLoading={list.isLoading}
        error={list.error}
        onRetry={() => list.refetch()}
        onRowClick={(r) => router.push(`/recipes/${r.id}`)}
        exportName="recettes"
        pagination={list.data ? { page: paging.page, pageSize: paging.pageSize, total: list.data.total, onPageChange: paging.setPage } : undefined}
        toolbar={<div><label htmlFor="rc-q" className="sr-only">Rechercher</label><Input id="rc-q" placeholder="Code ou nom" value={q} onChange={(e) => { setQ(e.target.value); paging.reset(); }} className="w-56" /></div>}
        empty={{ title: "Aucune recette", description: "Créez la nomenclature de vos produits finis : ingrédients, quantités et pertes prévues.", action: btn }}
      />
      <RecipeVersionDialog open={open} onOpenChange={setOpen} mode={{ kind: "recipe" }} onSubmit={async (b) => { await create.mutateAsync(b as RecipeCreateBody); }} />
    </>
  );
}

export default function Page() {
  return (
    <RequirePermission anyOf={["recipes.read"]}>
      <RecipesPage />
    </RequirePermission>
  );
}
