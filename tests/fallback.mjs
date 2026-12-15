import { chromium } from "playwright";
import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import AxeBuilder from "@axe-core/playwright";
const browser = await chromium.launch(
  process.env.CHROME_CHANNEL === "bundled"
    ? {}
    : { channel: process.env.CHROME_CHANNEL || "chrome" },
);
try {
  const context = await browser.newContext({
    baseURL: process.env.MERIDIAN_URL,
    viewport: { width: 1366, height: 768 },
  });
  const page = await context.newPage();
  page.setDefaultTimeout(90000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const shots = process.env.SHOTS || ".local/screenshots";
  await mkdir(shots, { recursive: true });
  await page.goto("/");
  const plan = await (
    await page.request.post("/api/plan", { data: {}, timeout: 90000 })
  ).json();
  assert.equal(plan.diagnostics.limit_seconds, 0);
  assert.equal(plan.diagnostics.optimal, false);
  assert.ok(
    plan.diagnostics.objective_value >=
      plan.diagnostics.candidate_values.greedy,
  );
  const alert = page
    .getByRole("alert")
    .filter({ hasText: "Optimality has not been established" });
  await alert.waitFor();
  assert.ok(
    (await alert.innerText()).includes(plan.diagnostics.fallback_method),
  );
  await page.screenshot({ path: shots + "/fallback.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  await alert.waitFor();
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await page.screenshot({ path: shots + "/fallback-phone.png" });
  const scan = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  assert.deepEqual(
    scan.violations.map((x) => x.id),
    [],
  );
  await page.getByRole("button", { name: "Policy lab", exact: true }).click();
  await page.getByRole("slider", { name: /Fill threshold/ }).fill("100");
  await page.getByText("Unproven", { exact: true }).waitFor();
  await page.getByText(/Some candidates used a feasible fallback/).waitFor();
  await page.getByRole("button", { name: "Replay", exact: true }).click();
  await page.getByRole("button", { name: "Reveal outcomes" }).click();
  await page.getByText(/Replay includes feasible fallback orders/).waitFor();
  assert.deepEqual(errors, []);
  console.log(
    "PASS · zero deadline, unproven order, frontier and replay, mobile axe",
  );
} finally {
  await browser.close();
}
