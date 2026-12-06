import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DataTable, type Column } from "@/components/data/data-table";

interface Row { id: string; name: string }
const columns: Column<Row>[] = [{ key: "name", header: "Nom", cell: (r) => r.name, csv: (r) => r.name }];

describe("DataTable", () => {
  it("shows a loading state", () => {
    render(<DataTable columns={columns} rows={undefined} rowKey={(r) => r.id} isLoading />);
    expect(screen.getByTestId("table-loading")).toBeInTheDocument();
  });

  it("shows the empty state with its description", () => {
    render(<DataTable columns={columns} rows={[]} rowKey={(r) => r.id} empty={{ title: "Aucun lot", description: "Rien en stock." }} />);
    expect(screen.getByText("Aucun lot")).toBeInTheDocument();
    expect(screen.getByText("Rien en stock.")).toBeInTheDocument();
  });

  it("renders rows and pagination, and changes page", async () => {
    const onPageChange = vi.fn();
    render(<DataTable columns={columns} rows={[{ id: "1", name: "Piment" }]} rowKey={(r) => r.id} pagination={{ page: 1, pageSize: 25, total: 60, onPageChange }} />);
    expect(screen.getByRole("cell", { name: "Piment" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /suivant/i }));
    expect(onPageChange).toHaveBeenCalledWith(2);
  });
});
