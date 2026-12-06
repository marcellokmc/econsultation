import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "./button";
import { t } from "@/lib/i18n/fr";

export function Pagination({ page, pageSize, total, onPageChange }: { page: number; pageSize: number; total: number; onPageChange: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <nav aria-label="Pagination" className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm text-slate-600">
      <span>
        {total} {t.common.results}
      </span>
      <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" onClick={() => onPageChange(page - 1)} disabled={page <= 1} aria-label={t.common.previous}>
          <ChevronLeft className="h-4 w-4" aria-hidden />
        </Button>
        <span aria-live="polite">
          {t.common.page} {page} {t.common.of} {pages}
        </span>
        <Button variant="outline" size="sm" onClick={() => onPageChange(page + 1)} disabled={page >= pages} aria-label={t.common.next}>
          <ChevronRight className="h-4 w-4" aria-hidden />
        </Button>
      </div>
    </nav>
  );
}
