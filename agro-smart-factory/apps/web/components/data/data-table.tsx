"use client";

import type { ReactNode } from "react";
import { Download } from "lucide-react";
import { Button, EmptyState, ErrorState, Pagination, Skeleton, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { downloadBlob, toCsv, cn } from "@/lib/utils";
import { t } from "@/lib/i18n/fr";

export interface Column<T> {
  key: string;
  header: string;
  cell: (row: T) => ReactNode;
  /** Plain value used for CSV export; defaults to no export of this column when absent and cell is not text. */
  csv?: (row: T) => string | number | null | undefined;
  className?: string;
  align?: "left" | "right";
}

export interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[] | undefined;
  rowKey: (row: T) => string;
  isLoading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  empty?: { title: string; description?: string; action?: ReactNode };
  pagination?: { page: number; pageSize: number; total: number; onPageChange: (p: number) => void };
  toolbar?: ReactNode;
  exportName?: string;
  onRowClick?: (row: T) => void;
  rowClassName?: (row: T) => string | undefined;
  caption?: string;
}

export function DataTable<T>({ columns, rows, rowKey, isLoading, error, onRetry, empty, pagination, toolbar, exportName, onRowClick, rowClassName, caption }: DataTableProps<T>) {
  const exportCsv = () => {
    if (!rows) return;
    const cols = columns.filter((c) => c.csv);
    const csv = toCsv(
      cols.map((c) => c.header),
      rows.map((r) => cols.map((c) => (c.csv ? c.csv(r) : ""))),
    );
    downloadBlob(new Blob([csv], { type: "text/csv;charset=utf-8" }), `${exportName ?? "export"}.csv`);
  };
  const canExport = Boolean(exportName && rows && rows.length > 0 && columns.some((c) => c.csv));
  return (
    <div className="rounded-lg border border-slate-200 bg-white">
      {(toolbar || exportName) && (
        <div className="flex flex-wrap items-end justify-between gap-2 border-b border-slate-100 p-3">
          <div className="flex flex-1 flex-wrap items-end gap-2">{toolbar}</div>
          {exportName && (
            <Button variant="outline" size="sm" onClick={exportCsv} disabled={!canExport}>
              <Download className="h-4 w-4" aria-hidden />
              {t.common.exportCsv}
            </Button>
          )}
        </div>
      )}
      {error ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : isLoading ? (
        <div role="status" aria-label={t.common.loading} className="space-y-2 p-3" data-testid="table-loading">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-8 w-full" />
          ))}
        </div>
      ) : !rows || rows.length === 0 ? (
        <EmptyState title={empty?.title ?? t.empty.title} description={empty?.description} action={empty?.action} />
      ) : (
        <Table>
          {caption && <caption className="sr-only">{caption}</caption>}
          <THead>
            <tr>
              {columns.map((c) => (
                <TH key={c.key} className={cn(c.align === "right" && "text-right", c.className)}>
                  {c.header}
                </TH>
              ))}
            </tr>
          </THead>
          <TBody>
            {rows.map((r) => (
              <TR
                key={rowKey(r)}
                className={cn(onRowClick && "cursor-pointer", rowClassName?.(r))}
                onClick={onRowClick ? () => onRowClick(r) : undefined}
              >
                {columns.map((c) => (
                  <TD key={c.key} className={cn(c.align === "right" && "text-right tabular-nums", c.className)}>
                    {c.cell(r)}
                  </TD>
                ))}
              </TR>
            ))}
          </TBody>
        </Table>
      )}
      {pagination && !error && pagination.total > 0 && <Pagination {...pagination} />}
    </div>
  );
}
