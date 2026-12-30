import { test, expect } from "@playwright/test";
test("demo workspace from sign in to mock execution", async ({ page }) => {
  const token = process.env.DEMO_TOKEN,
    pdf = process.env.TEST_PDF;
  test.skip(
    !token || !pdf,
    "Use a fresh seeded demo workspace with DEMO_TOKEN and TEST_PDF",
  );
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const btn = (name: string) => page.getByRole("button", { name, exact: true });
  const text = (name: string) => page.getByText(name, { exact: true }).first();
  await page.goto("./");
  await page.getByLabel("Demo access token").fill("invalid");
  await btn("Sign in").click();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.getByLabel("Demo access token").fill(token!);
  await btn("Sign in").click();
  await expect(text("Workflow activity")).toBeVisible();
  await btn("Smart inbox").click();
  await btn("Import sample").click();
  await btn("Open sample draft").click();
  await expect(text("Suggested reply")).toBeVisible();
  await btn("Start or open workflow").click();
  await btn("Approve").click();
  await btn("Confirm approval").click();
  await btn("Resume workflow").click();
  await btn("Confirm resume").click();
  await expect(text("Recorded mock action")).toBeVisible();
  await btn("Close").click();
  await page.getByRole("searchbox").fill("refund");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await btn("Invoices").click();
  await btn("Upload invoice").click();
  await page.locator("input[type=file]").setInputFiles(pdf!);
  await btn("Verify PDF").click();
  await expect(text("Discrepancies (0)")).toBeVisible({ timeout: 45000 });
  await btn("Start or open workflow").click();
  await expect(btn("Approve")).toBeVisible();
  await btn("Close").click();
  await btn("Knowledge base").click();
  await expect(text("Standard refunds")).toBeVisible();
  await btn("Audit log").click();
  await expect(page.locator("tbody tr")).toHaveCount(4);
  await btn("Overview").click();
  await page.getByLabel("Activity period").selectOption("14");
  await expect(page.locator(".bars")).toHaveCount(14);
  await page.getByRole("button", { name: /Review queue/ }).click();
  await expect(page.getByLabel("Filter status")).toHaveValue("pending");
  await page.locator("tbody tr").first().click();
  await expect(btn("Reject")).toBeVisible();
  await btn("Reject").click();
  await btn("Confirm rejection").click();
  await expect(
    page.getByRole("dialog").getByText("Rejected", { exact: true }).first(),
  ).toBeVisible();
  await btn("Close").click();
  await btn("Overview").click();
  await expect(text("Workflow status")).toBeVisible();
  await page.mouse.move(0, 0);
  await page.screenshot({ path: "test-results/overview.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(text("Workflow status")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.screenshot({ path: "test-results/mobile.png", fullPage: true });
  await btn("Toggle navigation").click();
  await btn("Invoices").click();
  await expect(text("INV-7246")).toBeVisible();
  await page.locator("tbody tr").first().click();
  await expect(text("Discrepancies (0)")).toBeVisible();
  await btn("Close").click();
  await btn("Toggle navigation").click();
  await btn("Sign out").click();
  await expect(btn("Sign in")).toBeVisible();
  expect(errors).toEqual([]);
});

test("Supabase sign-in shows only finance navigation and clears expired sessions", async ({
  page,
  baseURL,
}) => {
  await page.route("**/dashboard/config", (route) =>
    route.fulfill({
      json: {
        mode: "supabase",
        origin: new URL(baseURL!).origin,
        publishable: "sb_publishable_test",
      },
    }),
  );
  await page.route("**/auth/v1/token**", (route) =>
    route.fulfill({
      headers: { "Access-Control-Allow-Origin": "*" },
      json: { access_token: "mock-session" },
    }),
  );
  await page.route("**/me", (route) =>
    route.fulfill({ json: { role: "finance", id: "test-operator" } }),
  );
  await page.route("**/dashboard/overview**", (route) =>
    route.fulfill({
      json: { totals: { invoice: 0 }, counts: {}, activity: [] },
    }),
  );
  await page.route("**/dashboard/records/audit**", (route) =>
    route.fulfill({ json: { items: [], total: 0 } }),
  );
  await page.route("**/dashboard/records/invoice**", (route) =>
    route.fulfill({ status: 401, json: { detail: "Expired" } }),
  );
  await page.goto("./");
  await page.getByLabel("Email address").fill("example@example.test");
  await page.getByLabel("Password", { exact: true }).fill("mock-input");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(
    page.getByRole("heading", { name: "Workflow activity", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Smart inbox" })).toHaveCount(
    0,
  );
  await page.getByRole("button", { name: "Invoices", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Session expired");
});
