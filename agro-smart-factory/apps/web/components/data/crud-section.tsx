"use client";

import { useState, type ReactNode } from "react";
import { useQuery, type QueryKey } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui";
import { DataTable, type Column } from "./data-table";
import { FormDialog, type FieldDef, type FormValues } from "@/components/forms/form-dialog";
import { useAction } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";

export interface CrudSectionProps<T extends { id: string }> {
  queryKey: QueryKey;
  fetch: () => Promise<T[]>;
  columns: Column<T>[];
  fields: FieldDef[];
  /** Fields for editing (defaults to `fields`). */
  editFields?: FieldDef[];
  toBody: (v: FormValues, editing: T | null) => unknown;
  create?: (body: unknown) => Promise<unknown>;
  update?: (id: string, body: unknown) => Promise<unknown>;
  writePermission: string;
  noun: string;
  createLabel: string;
  emptyDescription: string;
  exportName: string;
  toolbar?: ReactNode;
  initial?: Record<string, unknown>;
}

/** List + create/edit dialog for simple reference entities. */
export function CrudSection<T extends { id: string }>(props: CrudSectionProps<T>) {
  const { can } = useAuth();
  const q = useQuery({ queryKey: props.queryKey, queryFn: props.fetch });
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<T | null>(null);
  const writable = can(props.writePermission);
  const save = useAction(
    async ({ body, id }: { body: unknown; id?: string }) => (id && props.update ? props.update(id, body) : props.create?.(body)),
    { success: `${props.noun} enregistré(e)`, invalidate: [props.queryKey] },
  );
  const columns: Column<T>[] =
    writable && props.update
      ? [
          ...props.columns,
          {
            key: "_actions",
            header: "Actions",
            cell: (row) => (
              <Button
                size="sm"
                variant="ghost"
                onClick={(e) => {
                  e.stopPropagation();
                  setEditing(row);
                  setOpen(true);
                }}
              >
                Modifier
              </Button>
            ),
          },
        ]
      : props.columns;
  const openCreate = () => {
    setEditing(null);
    setOpen(true);
  };
  const createBtn =
    writable && props.create ? (
      <Button onClick={openCreate}>
        <Plus className="h-4 w-4" aria-hidden /> {props.createLabel}
      </Button>
    ) : null;
  return (
    <>
      <DataTable
        columns={columns}
        rows={q.data}
        rowKey={(r) => r.id}
        isLoading={q.isLoading}
        error={q.error}
        onRetry={() => q.refetch()}
        exportName={props.exportName}
        toolbar={
          <>
            {createBtn}
            {props.toolbar}
          </>
        }
        empty={{ title: `Aucun(e) ${props.noun.toLowerCase()}`, description: props.emptyDescription, action: createBtn }}
      />
      <FormDialog
        open={open}
        onOpenChange={setOpen}
        title={editing ? `Modifier : ${props.noun.toLowerCase()}` : props.createLabel}
        fields={editing ? (props.editFields ?? props.fields) : props.fields}
        initial={(editing as unknown as Record<string, unknown>) ?? props.initial}
        onSubmit={async (v) => {
          await save.mutateAsync({ body: props.toBody(v, editing), id: editing?.id });
        }}
      />
    </>
  );
}
