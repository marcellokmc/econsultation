import { z } from "zod";
import { decimalString, normDecimal, requiredString } from "@/lib/validation";
import { nn } from "@/lib/utils";
import { t } from "@/lib/i18n/fr";

export const receiptLineSchema = z.object({
  item_id: requiredString(),
  quantity: decimalString({ positive: true }),
  unit_id: z.string(),
  unit_price: decimalString({ required: false, min: 0 }),
  lot_number: z.string(),
  supplier_lot_number: z.string(),
  expiry_date: z.string(),
});

export const receiptSchema = z
  .object({
    supplier_id: requiredString(),
    warehouse_id: requiredString(),
    delivery_note_ref: z.string(),
    notes: z.string(),
    lines: z.array(receiptLineSchema).min(1, "Ajoutez au moins une ligne"),
  })
  .superRefine((v, ctx) => {
    const today = new Date().toISOString().slice(0, 10);
    v.lines.forEach((l, i) => {
      if (l.expiry_date && l.expiry_date < today) ctx.addIssue({ code: "custom", path: ["lines", i, "expiry_date"], message: "Date de péremption dépassée" });
    });
  });

export type ReceiptFormValues = z.infer<typeof receiptSchema>;

export const emptyReceiptLine = (): ReceiptFormValues["lines"][number] => ({ item_id: "", quantity: "", unit_id: "", unit_price: "", lot_number: "", supplier_lot_number: "", expiry_date: "" });

/** Form values → ReceiptIn body (decimal strings, nulls for empty optional fields). */
export function toReceiptBody(v: ReceiptFormValues) {
  return {
    supplier_id: v.supplier_id,
    warehouse_id: v.warehouse_id,
    delivery_note_ref: nn(v.delivery_note_ref),
    notes: nn(v.notes),
    lines: v.lines.map((l) => ({
      item_id: l.item_id,
      quantity: normDecimal(l.quantity),
      unit_id: nn(l.unit_id),
      unit_price: l.unit_price.trim() ? normDecimal(l.unit_price) : null,
      lot_number: nn(l.lot_number),
      supplier_lot_number: nn(l.supplier_lot_number),
      expiry_date: nn(l.expiry_date),
    })),
  };
}

export const RECEIPT_MESSAGES = { required: t.common.required };
