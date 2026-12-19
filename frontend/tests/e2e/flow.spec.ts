import { expect, test } from "@playwright/test";

test("sample document runs end to end: upload, progress, review, report", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Check your privacy policy against PIPEDA/ })).toBeVisible();
  await expect(page.getByText("Not legal advice.")).toBeVisible();

  await page.getByRole("button", { name: "Try a sample document" }).click();
  await expect(page).toHaveURL(/\/analyses\/an_[a-f0-9]+$/, { timeout: 45_000 });
  await expect(page.getByRole("heading", { name: "Results" })).toBeVisible();
  await expect(page.getByRole("img", { name: /Compliance score/ })).toBeVisible();

  await page.getByRole("link", { name: "Review findings" }).click();
  await expect(page.getByTestId("review-counter")).toContainText("0 of 32 reviewed");
  await page.getByRole("button", { name: /^Approve/ }).click();
  await expect(page.getByTestId("review-counter")).toContainText("1 of 32 reviewed");

  // Reject needs a reason
  await page.getByRole("button", { name: /^Reject/ }).click();
  const reject = page.getByRole("button", { name: "Reject finding" });
  await expect(reject).toBeDisabled();
  await page.getByLabel("Why are you rejecting this finding?").fill("Not relevant to this document");
  await reject.click();
  await expect(page.getByTestId("review-counter")).toContainText("2 of 32 reviewed");

  await page.getByRole("link", { name: "View report" }).first().click();
  await expect(page.getByRole("heading", { name: "Compliance report" })).toBeVisible();
  await expect(page.locator("article")).toHaveCount(1);
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "Download Markdown" }).click()]);
  expect(download.suggestedFilename()).toBe("privacylens-report.md");
});

test("upload validation: wrong file type shows an error and Analyze stays disabled", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("file-input").setInputFiles({ name: "virus.exe", mimeType: "application/octet-stream", buffer: Buffer.from("x") });
  await expect(page.getByRole("alert")).toContainText("not a supported file type");
  await expect(page.getByRole("button", { name: "Analyze" })).toBeDisabled();
});

test("keyboard review shortcuts", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Try a sample document" }).click();
  await expect(page).toHaveURL(/\/analyses\/an_[a-f0-9]+$/, { timeout: 45_000 });
  await page.getByRole("link", { name: "Review findings" }).click();
  await expect(page.getByTestId("finding-card")).toContainText("Finding 1 of 32");
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId("finding-card")).toContainText("Finding 2 of 32");
  await page.keyboard.press("a");
  await expect(page.getByTestId("review-counter")).toContainText("1 of 32 reviewed");
});
