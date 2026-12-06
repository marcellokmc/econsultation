import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { SidebarNav } from "@/components/layout/sidebar";
import { StaticAuthProvider } from "@/lib/auth";
import { homeFor, NAV_ITEMS, visibleNavItems } from "@/lib/nav";
import type { MeOut } from "@/lib/schemas";

vi.mock("next/navigation", () => ({ usePathname: () => "/stock/lots" }));

const me = (permissions: string[], isPlatformAdmin = false): MeOut => ({
  id: "u1", email: "op@example.com", full_name: "Opérateur", is_platform_admin: isPlatformAdmin, locale: "fr", memberships: [], active_company_id: "c1", active_company_name: "Test", permissions,
});

describe("permission-filtered navigation", () => {
  it("keeps the fixed order and only modules with a read permission", () => {
    const hrefs = visibleNavItems(["stock.read", "quality.read", "dashboard.read", "users.manage"], false).map((i) => i.href);
    expect(hrefs).toEqual(["/dashboard", "/stock", "/quality", "/settings"]);
  });

  it("shows the platform entry only to platform administrators", () => {
    expect(visibleNavItems([], false)).toHaveLength(0);
    expect(visibleNavItems([], true).map((i) => i.href)).toEqual(["/platform"]);
    expect(NAV_ITEMS.at(-1)?.href).toBe("/platform");
  });

  it("sends users to their first allowed page after login", () => {
    expect(homeFor(["sales.read", "stock.read"], false)).toBe("/stock");
    expect(homeFor([], false)).toBe("/sync");
  });

  it("renders only allowed links and marks the active section", () => {
    render(
      <StaticAuthProvider value={{ me: me(["stock.read", "production.read"]) }}>
        <SidebarNav />
      </StaticAuthProvider>,
    );
    const nav = screen.getByRole("navigation", { name: "Navigation principale" });
    const links = within(nav).getAllByRole("link").map((a) => a.getAttribute("href"));
    // The offline sync page is a utility link always available to signed-in users.
    expect(links).toEqual(["/production", "/stock", "/sync"]);
    expect(within(nav).getByRole("link", { name: /Stocks/ })).toHaveAttribute("aria-current", "page");
    expect(within(nav).queryByRole("link", { name: /Finance/ })).toBeNull();
  });
});
