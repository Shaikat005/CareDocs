import { randomBytes } from "node:crypto"
import path from "node:path"
import { fileURLToPath } from "node:url"

import { chromium } from "@playwright/test"

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..")
const pack =
  process.env.CAREDOCS_DEMO_PACK ??
  "/home/shaikat/Downloads/CareDocs_Neutral_Demo_Test_Pack/documents"
const out = path.join(root, "docs/ui")
const base = process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:8080"

const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_EXECUTABLE ?? "/usr/bin/google-chrome",
  headless: true,
})
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
await page.addInitScript(() => {
  sessionStorage.setItem("caredocs-welcome", "seen")
})
const email = `readme-${randomBytes(3).toString("hex")}@example.com`
const password = randomBytes(12).toString("base64url")

await page.goto(`${base}/login`)
await page.getByRole("button", { name: "Create an account" }).click()
await page.getByLabel("Email").fill(email)
await page.getByRole("textbox", { name: "Password", exact: true }).fill(password)
await page.getByLabel("Confirm password").fill(password)
await page.getByRole("button", { name: "Create account" }).click()
await page.getByRole("heading", { name: "Documents", exact: true }).waitFor()

async function hideAccount() {
  await page.evaluate((value) => {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
    const nodes = []
    while (walker.nextNode()) {
      nodes.push(walker.currentNode)
    }
    for (const node of nodes) {
      if (node.textContent?.includes("@") || node.textContent?.includes(value)) {
        node.textContent = "Synthetic account"
      }
    }
  }, email)
  const text = await page.locator("body").innerText()
  if (text.includes(email) || text.includes("@")) {
    throw new Error("A screenshot still contained an email address")
  }
}

async function upload(filename) {
  await page.goto(`${base}/upload`)
  await page.getByLabel("Choose documents").setInputFiles(path.join(pack, filename))
  await page.getByRole("button", { name: "Upload", exact: true }).click()
  const link = page.getByRole("link", { name: "Open document" })
  await link.waitFor()
  const href = await link.getAttribute("href")
  const id = href?.split("/").pop()
  if (!id) {
    throw new Error(`Upload did not open ${filename}`)
  }
  return id
}

async function shot(name) {
  await hideAccount()
  await page.screenshot({ path: path.join(out, name), fullPage: true })
}

await page.goto(`${base}/upload`)
await page.getByRole("heading", { name: "Upload" }).waitFor()
await shot("upload.png")

const doc12 = await upload("DOC_012.xlsx")
const doc3 = await upload("DOC_003.pdf")
await upload("DOC_001.pdf")
await upload("DOC_011.pdf")

await page.goto(`${base}/documents`)
await page.waitForFunction(
  () => {
    const rows = [...document.querySelectorAll("tbody tr")]
    if (rows.length < 4) {
      return false
    }
    return rows.every((row) => /VALIDATED|NEEDS_REVIEW|FAILED/.test(row.innerText ?? ""))
  },
  null,
  { timeout: 180_000 }
)
await shot("documents.png")

await page.goto(`${base}/`)
await page.getByText("DOC_012.xlsx").waitFor()
await shot("dashboard-light.png")
await page.getByRole("button", { name: /switch theme/i }).click()
await page.getByRole("button", { name: /switch theme/i }).click()
await shot("dashboard-dark.png")
await page.getByRole("button", { name: /switch theme/i }).click()

await page.goto(`${base}/documents/${doc12}`)
await page.getByRole("region", { name: "Invoice review" }).getByText("INV-2026-0101").waitFor({
  timeout: 180_000,
})
await page.getByText("Search index ready").waitFor({ timeout: 180_000 })
await shot("document.png")

await page.goto(`${base}/documents/${doc3}`)
await page.getByText(/difference 25\.00/).waitFor({ timeout: 180_000 })
await shot("review-detail.png")
await page.getByRole("combobox").first().selectOption("tax")
await page.getByLabel("Corrected value").first().fill("50.00")
await page.getByRole("button", { name: "Save correction" }).first().click()
await page.getByText(/changed to 50\.00/).waitFor({ timeout: 60_000 })
await shot("correction.png")

await page.goto(`${base}/review`)
await page.getByRole("heading", { name: "Review" }).waitFor()
await shot("review.png")

await page.goto(`${base}/reconciliation`)
await page.getByLabel("Source").selectOption({ label: "DOC_001.pdf" })
await page.getByLabel("Reference").selectOption({ label: "DOC_011.pdf" })
await page.getByRole("button", { name: "Compare" }).click()
await page.getByText("55.00").waitFor({ timeout: 60_000 })
await shot("reconciliation.png")

await page.goto(`${base}/search`)
await page.getByLabel("Query").fill("office supplies invoice")
await page.getByLabel("Mode").selectOption("semantic")
await page.getByRole("button", { name: "Search" }).click()
await page.getByRole("link", { name: "DOC_012.xlsx" }).first().waitFor({ timeout: 60_000 })
await shot("search.png")
await page.getByLabel("Mode").selectOption("hybrid")
await page.getByRole("button", { name: "Search" }).click()
await page.getByRole("link", { name: "DOC_012.xlsx" }).first().waitFor({ timeout: 60_000 })
await shot("search-hybrid.png")

await page.goto(`${base}/analytics`)
await page.getByRole("heading", { name: "Analytics" }).waitFor()
await page.getByText("Uploaded").waitFor()
await page.getByText("Needs review").waitFor()
await shot("analytics.png")

await page.setViewportSize({ width: 390, height: 844 })
await page.goto(`${base}/`)
await shot("mobile-overview.png")

await browser.close()
console.log("screenshots written without the account address")
