import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ReceiptForm } from "@/components/stock/receipt-form";
import { receiptSchema, toReceiptBody, emptyReceiptLine } from "@/components/stock/receipt-schema";

const opts = (p: string) => [{ value: `${p}-1`, label: `${p} 1` }];

describe("receipt form validation", () => {
  it("blocks submission and shows errors when required fields are missing", async () => {
    const onSubmit = vi.fn();
    render(<ReceiptForm suppliers={opts("sup")} warehouses={opts("wh")} items={opts("item")} units={opts("unit")} onSubmit={onSubmit} />);
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la réception" }));
    await waitFor(() => expect(screen.getAllByText("Champ obligatoire").length).toBeGreaterThanOrEqual(3));
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("submits a normalized body (comma decimals, nulls for empty optionals)", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<ReceiptForm suppliers={opts("sup")} warehouses={opts("wh")} items={opts("item")} units={opts("unit")} onSubmit={onSubmit} />);
    await userEvent.selectOptions(screen.getByLabelText(/Fournisseur/), "sup-1");
    await userEvent.selectOptions(screen.getByLabelText(/Entrepôt de réception/), "wh-1");
    await userEvent.selectOptions(document.getElementById("rc-l0-item") as HTMLSelectElement, "item-1");
    await userEvent.type(document.getElementById("rc-l0-qty") as HTMLInputElement, "12,5");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la réception" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledOnce());
    const body = onSubmit.mock.calls[0][0] as ReturnType<typeof toReceiptBody>;
    expect(body).toMatchObject({ supplier_id: "sup-1", warehouse_id: "wh-1", delivery_note_ref: null });
    expect(body.lines[0]).toMatchObject({ item_id: "item-1", quantity: "12.5", unit_price: null, expiry_date: null });
  });

  it("rejects non-positive quantities and past expiry dates", () => {
    const base = { supplier_id: "s", warehouse_id: "w", delivery_note_ref: "", notes: "" };
    expect(receiptSchema.safeParse({ ...base, lines: [{ ...emptyReceiptLine(), item_id: "i", quantity: "0" }] }).success).toBe(false);
    expect(receiptSchema.safeParse({ ...base, lines: [{ ...emptyReceiptLine(), item_id: "i", quantity: "abc" }] }).success).toBe(false);
    expect(receiptSchema.safeParse({ ...base, lines: [{ ...emptyReceiptLine(), item_id: "i", quantity: "3", expiry_date: "2000-01-01" }] }).success).toBe(false);
    expect(receiptSchema.safeParse({ ...base, lines: [{ ...emptyReceiptLine(), item_id: "i", quantity: "3" }] }).success).toBe(true);
  });
});
