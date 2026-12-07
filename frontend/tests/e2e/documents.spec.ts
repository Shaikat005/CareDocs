import { expect, test } from "@playwright/test"

const email = process.env.CAREDOCS_E2E_EMAIL
const password = process.env.CAREDOCS_E2E_PASSWORD

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    sessionStorage.setItem("caredocs-welcome", "seen")
  })
})

test.skip(
  !email || !password,
  "Set CAREDOCS_E2E_EMAIL and CAREDOCS_E2E_PASSWORD"
)

test("signs in and inspects a parsed document", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.goto("/login")
  await page.getByLabel("Email").fill(email ?? "")
  await page.getByLabel("Password").fill(password ?? "")
  await page.getByRole("button", { name: "Sign in" }).click()
  await expect(page.getByRole("heading", { name: "Documents" })).toBeVisible()
  await expect(page.getByRole("link", { name: "invoice.pdf" })).toBeVisible()
  await page.screenshot({
    path: "test-results/documents-desktop.png",
    fullPage: true,
  })

  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({
    path: "test-results/documents-mobile.png",
    fullPage: true,
  })

  await page.setViewportSize({ width: 1280, height: 800 })
  await page.getByRole("link", { name: "invoice.pdf" }).click()
  await expect(page.getByText("Invoice INV-42 Total 10.00")).toBeVisible()
  await expect(page.getByText("native_pdf")).toBeVisible()
  const canvas = page.getByLabel("Document preview")
  await expect(canvas).toBeVisible()
  await expect
    .poll(async () =>
      canvas.evaluate((element) => {
        const preview = element as HTMLCanvasElement
        if (preview.width === 0 || preview.height === 0) {
          return 0
        }
        const context = preview.getContext("2d")
        if (context === null) {
          return 0
        }
        const pixels = context.getImageData(
          0,
          0,
          preview.width,
          preview.height
        ).data
        let ink = 0
        for (let index = 0; index < pixels.length; index += 16) {
          if (
            pixels[index] < 250 ||
            pixels[index + 1] < 250 ||
            pixels[index + 2] < 250
          ) {
            ink += 1
          }
        }
        return ink
      })
    )
    .toBeGreaterThan(10)
  await page.screenshot({
    path: "test-results/document-detail-desktop.png",
    fullPage: true,
  })
})

test("uploads a CSV from the upload screen", async ({ page }) => {
  await page.goto("/login")
  await page.getByLabel("Email").fill(email ?? "")
  await page.getByLabel("Password").fill(password ?? "")
  await page.getByRole("button", { name: "Sign in" }).click()
  await page.getByRole("link", { name: "Upload" }).click()
  await page.getByLabel("Choose documents").setInputFiles({
    name: "records.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("invoice,amount\nINV-9,10.00\n"),
  })
  await page.getByRole("button", { name: "Upload", exact: true }).click()
  await expect(page.getByText("records.csv")).toBeVisible()
  await expect(
    page.getByText("The document was stored and queued for parsing.")
  ).toBeVisible()
})
