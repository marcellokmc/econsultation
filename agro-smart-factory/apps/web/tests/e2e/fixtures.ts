import type { Page } from "@playwright/test";

/**
 * Signs in a synthetic user without a backend: tokens are seeded in localStorage and every API
 * call is answered by a route stub (/auth/me returns the given permissions, every list is empty).
 */
export async function signInWithStubbedApi(page: Page, permissions: string[]): Promise<void> {
  await page.route(/\/api\/v1\//, async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace(/^\/api\/v1/, "");
    if (path === "/auth/me") {
      return route.fulfill({
        json: {
          id: "u-e2e", email: "e2e@example.com", full_name: "Utilisateur E2E", is_platform_admin: false, locale: "fr",
          memberships: [{ company_id: "c-e2e", company_name: "Entreprise test", role_code: "operator", role_name: "Opérateur", sector: "spices" }],
          active_company_id: "c-e2e", active_company_name: "Entreprise test", active_company_sector: "spices", currency: "XOF", permissions,
        },
      });
    }
    if (path === "/notifications") return route.fulfill({ json: [] });
    if (route.request().method() === "GET") return route.fulfill({ json: [] });
    return route.fulfill({ status: 204, body: "" });
  });
  await page.addInitScript(() => {
    localStorage.setItem("asf.access_token", "e2e-access");
    localStorage.setItem("asf.refresh_token", "e2e-refresh");
    localStorage.setItem("asf.tenant_id", "c-e2e");
  });
}
