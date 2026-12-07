import { expect, test } from "@playwright/test"

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    sessionStorage.setItem("caredocs-welcome", "seen")
  })
})

test("shows the CareDocs shell", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.goto("/")
  await expect(page).toHaveTitle(/CareDocs/)
  await expect(
    page.getByRole("heading", { name: "System status" })
  ).toBeVisible()
  await expect(page.getByRole("navigation", { name: "Primary" })).toBeVisible()
  await expect(page.getByRole("link", { name: "Upload" })).toBeVisible()
  await expect(
    page.getByText(/CareDocs API is unreachable|PostgreSQL|timed out/)
  ).toBeVisible()
})

test("opens navigation on a narrow viewport", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto("/")
  await page.getByRole("button", { name: "Open navigation" }).click()
  const dialog = page.getByRole("dialog")
  await expect(dialog).toBeVisible()
  await expect(dialog.getByRole("link", { name: "Overview" })).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(dialog).toBeHidden()
})
