import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch(
  process.env.CHROME_CHANNEL === "bundled"
    ? {}
    : { channel: process.env.CHROME_CHANNEL || "chrome" },
);
try {
  const page = await browser.newPage({ baseURL: process.env.MERIDIAN_URL });
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto("/");
  await page.getByTestId("spend").waitFor({ timeout: 90000 });
  assert.equal(
    (await (await page.request.get("/health")).json()).read_only,
    true,
  );
  await page.getByRole("button", { name: "Sales & data" }).click();
  await page.getByText(/Local imports disabled/).waitFor();
  assert.equal(
    await page.getByRole("button", { name: "Import CSV" }).count(),
    0,
  );
  const response = await page.request.post("/api/import", {
    data: {
      commit: true,
      text: "date,store,sku,units,price\n2025-01-01,A,A,2,1.00",
    },
  });
  assert.equal(response.status(), 403);
  const quality = await (await page.request.get("/api/data")).json();
  assert.equal(quality.uploads, null);
  assert.deepEqual(quality.pipeline, []);
  await page.getByRole("button", { name: "Overview" }).click();
  await page.locator(".kpis").waitFor();
  assert.deepEqual(errors, []);
  console.log(
    "PASS · read-only UI, import refused, no private history, planning and overview",
  );
} finally {
  await browser.close();
}
