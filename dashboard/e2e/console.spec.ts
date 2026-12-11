import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

async function signIn(page: Page) {
  const password = process.env.FORGE_TEST_PASSWORD;
  if (!password) throw new Error("Set FORGE_TEST_PASSWORD for the Compose test account.");
  await page.goto("/");
  await page.getByLabel("Username").fill("admin");
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Workflows" })).toBeVisible();
}

async function openExecution(page: Page, slug: string): Promise<string> {
  const queued = page.waitForResponse((response) =>
    response.url().endsWith(`/${slug}/executions`) && response.status() === 202
  );
  await page.getByRole("button", { name: "Run workflow" }).click();
  const { id } = await (await queued).json();
  await page.getByRole("button", { name: new RegExp(id) }).click();
  await expect(page.getByRole("heading", { name: "Execution details" })).toBeVisible();
  return id;
}

test("administrator runs a workflow and inspects history and usage", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: "Email classification" }).click();
  await page.getByLabel("Execution input JSON").fill(JSON.stringify({
    subject: "Refund from browser test", body: "Please refund the duplicate payment.",
  }));
  await openExecution(page, "email");
  await expect.poll(async () => {
    await page.getByRole("button", { name: "Refresh" }).click();
    return page.locator(".detail").innerText();
  }, { timeout: 40_000 }).toContain('"category": "billing"');
  await expect(page.locator(".detail").getByText(/"category": "billing"/)).toBeVisible();
  await page.getByRole("button", { name: "Errors", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Errors" })).toBeVisible();
  await page.getByRole("button", { name: "Usage", exact: true }).click();
  await expect(page.getByRole("row", { name: /mock/ })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("CSV upload, result download and approval review", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: "Excel and CSV report" }).click();
  await page.getByLabel("Load a CSV or Excel file").setInputFiles({
    name: "sample.csv", mimeType: "text/csv", buffer: Buffer.from("team,revenue\nWest,17\n"),
  });
  await expect(page.getByLabel("Execution input JSON")).toHaveValue(/West,17/);
  const id = await openExecution(page, "report");
  await expect.poll(async () => {
    await page.getByRole("button", { name: "Refresh" }).click();
    return page.locator(".detail").innerText();
  }, { timeout: 40_000 }).toContain('"sum": 17');
  const downloadReady = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download result JSON" }).click();
  expect((await downloadReady).suggestedFilename()).toBe(`report-${id}.json`);

  await page.getByRole("button", { name: "Workflows", exact: true }).click();
  await page.getByRole("button", { name: "Form submission processing" }).click();
  await page.getByLabel("Configuration JSON").fill(JSON.stringify({ deliver_webhook: true }));
  await openExecution(page, "form");
  const destination = process.env.FORGE_FORM_WEBHOOK_URL ?? "https://receiver.example/webhook";
  await expect(page.getByText(destination, { exact: true })).toBeVisible();
  const approve = page.getByRole("button", { name: "Approve execution" });
  await expect(approve).toBeDisabled();
  await page.getByRole("checkbox").check();
  await expect(approve).toBeEnabled();
});
