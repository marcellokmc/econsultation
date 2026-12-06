"use client";

import { useRouter } from "next/navigation";
import { PageHeader, RequirePermission } from "@/components/layout/page-header";
import { InlineAlert } from "@/components/ui";
import { ReceiptForm } from "@/components/stock/receipt-form";
import { api } from "@/lib/api";
import { itemOptions, namedOptions, toOptions, useAction, useItems, useSuppliers, useUnits, useWarehouses } from "@/lib/hooks";
import { useOfflineSubmit, useOnline } from "@/lib/offline/hooks";
import type { ReceiptOut } from "@/lib/schemas";
import { t } from "@/lib/i18n/fr";

export default function NewReceiptPage() {
  const router = useRouter();
  const online = useOnline();
  const items = useItems();
  const suppliers = useSuppliers();
  const whs = useWarehouses();
  const units = useUnits();
  const submitOffline = useOfflineSubmit();
  const create = useAction((b: Record<string, unknown>) => api.post<ReceiptOut>("/stock/receipts", b), { success: (r) => `Réception ${r.number} enregistrée`, invalidate: [["stock"]] });
  return (
    <RequirePermission anyOf={["stock.write"]}>
      <PageHeader title="Nouvelle réception" description="Chaque ligne crée un lot (en quarantaine si l'article exige une libération qualité)." back={{ href: "/stock/receipts", label: "Réceptions" }} />
      {!online && <div className="mb-4"><InlineAlert tone="warning" title={t.topbar.offline}>{t.common.queuedOfflineDesc}</InlineAlert></div>}
      <ReceiptForm
        suppliers={namedOptions(suppliers.data)}
        warehouses={namedOptions(whs.data)}
        items={itemOptions(items.data)}
        units={toOptions(units.data, (u) => u.id, (u) => `${u.code} — ${u.name}`)}
        onSubmit={async (body) => {
          const res = await submitOffline("stock.receipt", body, () => create.mutateAsync(body), "Réception de stock");
          if (!res.queued) router.push("/stock/receipts");
        }}
      />
    </RequirePermission>
  );
}
