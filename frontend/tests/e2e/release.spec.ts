import { randomBytes } from "node:crypto"
import { existsSync } from "node:fs"
import path from "node:path"

import { expect, test, type Page } from "@playwright/test"

const pack =
  process.env.CAREDOCS_DEMO_PACK ??
  "/home/shaikat/Downloads/CareDocs_Neutral_Demo_Test_Pack/documents"

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    sessionStorage.setItem("caredocs-welcome", "seen")
  })
})

test("runs the authenticated document workflow", async ({ page }) => {
  test.skip(
    !existsSync(path.join(pack, "DOC_012.xlsx")),
    "The neutral demo pack is not available beside this checkout"
  )
  test.setTimeout(420_000)
  const email = `release-${randomBytes(3).toString("hex")}@example.com`
  const password = randomBytes(12).toString("base64url")

  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto("/login")
  await page.getByRole("button", { name: "Create an account" }).click()
  await page.getByLabel("Email").fill(email)
  await page.getByRole("textbox", { name: "Password", exact: true }).fill(password)
  await page.getByLabel("Confirm password").fill(password)
  await page.getByRole("button", { name: "Create account" }).click()
  await expect(page.getByRole("heading", { name: "Documents", exact: true })).toBeVisible()

  const doc12 = await upload(page, "DOC_012.xlsx")
  await page.goto(`/documents/${doc12}`)
  const review = page.getByRole("region", { name: "Invoice review" })
  await expect(review.getByText("INV-2026-0101")).toBeVisible({ timeout: 120_000 })
  await expect(review.getByText("INV-2026-0102")).toBeVisible()
  await expect(review.getByText("INV-2026-0199")).toBeVisible()
  await expect(review.getByText("Blue Harbor Networks Ltd")).toBeVisible()
  await expect(review.getByText("Maple Office Supplies Ltd")).toBeVisible()
  await expect(review.getByText("Redwood Stationery Ltd")).toBeVisible()
  await page.screenshot({ path: "test-results/xlsx-invoices.png", fullPage: true })

  const doc3 = await upload(page, "DOC_003.pdf")
  await page.goto(`/documents/${doc3}`)
  await expect(page.getByText(/difference 25\.00/)).toBeVisible({ timeout: 120_000 })
  await page.getByRole("combobox").first().selectOption("tax")
  await page.getByLabel("Corrected value").first().fill("50.00")
  await page.getByRole("button", { name: "Save correction" }).first().click()
  await expect(page.getByText(/Tax: .*changed to 50\.00/)).toBeVisible()
  await expect(page.getByText(/difference 25\.00/)).toHaveCount(0)

  await upload(page, "DOC_001.pdf")
  await upload(page, "DOC_011.pdf")
  await page.goto("/reconciliation")
  await page.getByLabel("Source").selectOption({ label: "DOC_001.pdf" })
  await page.getByLabel("Reference").selectOption({ label: "DOC_011.pdf" })
  await page.getByRole("button", { name: "Compare" }).click()
  await expect(page.getByText("55.00")).toBeVisible({ timeout: 60_000 })

  await page.getByLabel("Reference").selectOption({ label: "DOC_012.xlsx" })
  await page.getByRole("button", { name: "Compare" }).click()
  await expect(page.getByText(/Matched 1/)).toBeVisible({ timeout: 60_000 })
  await expect(page.getByText(/Unmatched reference 2/)).toBeVisible()

  await page.goto("/search")
  await page.getByLabel("Query").fill("INV-2026-0101")
  await page.getByRole("button", { name: "Search" }).click()
  await expect(page.getByRole("link", { name: "DOC_012.xlsx" }).first()).toBeVisible()
  await page.getByLabel("Mode").selectOption("semantic")
  await page.getByRole("button", { name: "Search" }).click()
  await page.getByLabel("Mode").selectOption("hybrid")
  await page.getByRole("button", { name: "Search" }).click()

  await page.goto("/analytics")
  await expect(page.getByRole("heading", { name: "Analytics" })).toBeVisible()

  await page.getByRole("button", { name: /switch theme/i }).click()
  await page.getByRole("button", { name: /switch theme/i }).click()
  await page.reload()
  await expect
    .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
    .toBe(true)

  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole("button", { name: "Open navigation" }).click()
  await expect(page.getByRole("link", { name: "Documents" })).toBeVisible()
  await page.keyboard.press("Escape")

  await page.setViewportSize({ width: 1440, height: 900 })
  await page.getByRole("button", { name: "Sign out" }).click()
  await expect(page.getByRole("heading", { name: "Sign in to CareDocs" })).toBeVisible()
})

async function upload(page: Page, filename: string) {
  await page.goto("/upload")
  await page.getByLabel("Choose documents").setInputFiles(path.join(pack, filename))
  await page.getByRole("button", { name: "Upload", exact: true }).click()
  const link = page.getByRole("link", { name: "Open document" })
  await expect(link).toBeVisible()
  const href = await link.getAttribute("href")
  const id = href?.split("/").pop()
  if (!id) {
    throw new Error("The upload did not return a document")
  }
  return id
}
