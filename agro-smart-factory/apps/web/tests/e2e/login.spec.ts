import { expect, test } from "@playwright/test";

test("la page de connexion s'affiche avec le formulaire et le slogan", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByLabel(/E-mail/i)).toBeVisible();
  await expect(page.getByLabel(/Mot de passe/i)).toBeVisible();
  await expect(page.getByRole("button", { name: /Se connecter/i })).toBeVisible();
  await expect(page.getByText("Produire intelligemment. Contrôler efficacement. Optimiser durablement.").first()).toBeVisible();
});

test("une connexion refusée affiche le message du serveur", async ({ page }) => {
  await page.route(/\/api\/v1\/auth\/login/, (route) => route.fulfill({ status: 401, json: { error: { code: "invalid_credentials", message: "Identifiants invalides" } } }));
  await page.goto("/login");
  await page.getByLabel(/E-mail/i).fill("inconnu@example.com");
  await page.getByLabel(/Mot de passe/i).fill("mauvais-mot-de-passe");
  await page.getByRole("button", { name: /Se connecter/i }).click();
  await expect(page.getByText("Identifiants invalides")).toBeVisible();
});
