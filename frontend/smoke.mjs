import { chromium, expect } from "@playwright/test";

const origin = new URL(process.env.DEMO_URL || "http://127.0.0.1:8000");
if (origin.protocol !== "https:" && origin.hostname !== "127.0.0.1")
  throw Error("Expected HTTPS or loopback");
const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "chrome" });
try {
  const page = await browser.newPage({ baseURL: origin.origin });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.setDefaultTimeout(15000);
  const button = (name) => page.getByRole("button", { name, exact: true });
  await page.goto("/", {timeout: 90000});
  await button("Explore demo").click();
  await expect(
    page.getByRole("heading", { name: "Workflow activity", exact: true }),
  ).toBeVisible();
  await button("Smart inbox").click();
  await expect(button("Import sample")).toHaveCount(0);
  await page.getByText("Refund request ORD-1001", {exact:true}).first().click();
  await expect(page.getByText("Suggested reply")).toBeVisible();
  await button("Review workflow").click();
  await expect(page.getByText("Read-only sample. Decisions are disabled.")).toBeVisible();
  await expect(button("Approve")).toHaveCount(0);
  await button("Close").click();
  await button("Invoices").click();
  await expect(button("Upload invoice")).toHaveCount(0);
  await page.getByText("INV-7246", {exact:true}).first().click();
  await expect(page.getByText("Discrepancies (0)")).toBeVisible();
  await button("Close").click();
  await button("Knowledge base").click();
  await expect(page.getByText("Standard refunds")).toBeVisible();
  await button("Audit log").click();
  await expect(page.locator("tbody tr")).toHaveCount(2);
  expect(errors).toEqual([]);
  console.log("Showcase smoke passed");
} finally {
  await browser.close();
}
