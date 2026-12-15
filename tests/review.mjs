import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";
import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";
const browser = await chromium.launch(
  process.env.CHROME_CHANNEL === "bundled"
    ? {}
    : { channel: process.env.CHROME_CHANNEL || "chrome" },
);
const shots = process.env.SHOTS || ".local/reviews";
await mkdir(shots, { recursive: true });
try {
  const context = await browser.newContext({
    baseURL: process.env.MERIDIAN_URL,
    viewport: { width: 1440, height: 980 },
  });
  const page = await context.newPage();
  page.setDefaultTimeout(30000);
  const errors = [];
  page.on("console", (m) => {
    if (["error", "warning"].includes(m.type())) {
      console.log(m.type());
      errors.push(m.text());
    }
  });
  page.on("pageerror", (e) => errors.push(e.message));
  const button = (name) => page.getByRole("button", { name, exact: true });
  const click = (name) => button(name).click();
  const scenario = page.getByRole("combobox", {
    name: "Scenario",
    exact: true,
  });
  const check = async (name, save = false) => {
    await page.evaluate(() => document.fonts.ready);
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      true,
      "overflow " + name,
    );
    if (save)
      await page.screenshot({
        path: shots + "/" + name + ".png",
        fullPage: true,
      });
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    for (const v of violations)
      console.log(v.id, v.nodes[0].target, v.nodes[0].failureSummary);
    assert.equal(violations.length, 0, name);
  };
  const download = async (name) => {
    const event = page.waitForEvent("download");
    await click(name);
    return readFile(await (await event).path(), "utf8");
  };
  const result = () => page.locator(".rvSummary").waitFor();
  const templates = await (
    await page.request.get("/api/review/templates")
  ).json();
  await page.goto("/#review");
  await result();
  assert.match(await page.locator(".rvMetrics").innerText(), /73\.08/);
  if (templates.readonly) {
    assert.equal(await button("Load private files").count(), 0);
    for (const endpoint of ["preview", "calculate", "export"])
      assert.equal(
        (
          await page.request.post("/api/review/" + endpoint, { data: {} })
        ).status(),
        403,
      );
    await check("public");
    console.log("PASS · read-only example, private routes refused, axe");
  } else if (process.env.MERIDIAN_INTERACTIVE_SECONDS === "0") {
    await scenario.selectOption("240.00");
    await result();
    await page.getByText(/Optimality is unproven/).waitFor();
    assert.match(await page.locator(".rvMeta").innerText(), /Unproven/);
    await check("fallback");
    console.log("PASS · pre-search deadline, fallback visible, axe");
  } else {
    await check("desktop", true);
    const pdf = await page.pdf({
      path: shots + "/example.pdf",
      preferCSSPageSize: true,
      printBackground: true,
    });
    assert.equal(
      (pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) || []).length,
      1,
    );
    const original = await download("Detailed CSV");
    const expected = await (
      await page.request.post("/api/review/example", { data: {} })
    ).json();
    assert.equal(original, expected.csv);
    await click("Inspect B");
    await page.getByText(/Requested 0 packs/).waitFor();
    await click("Inspect B");
    await scenario.selectOption("240.00");
    await result();
    await page.getByText(/Draft needs correction/).waitFor();
    assert.match(await page.locator(".rvMetrics").innerText(), /442\.88/);
    assert.doesNotMatch(
      await page.locator(".rvMetrics").innerText(),
      /vs draft/,
    );
    await scenario.selectOption("none");
    await result();
    assert.match(await page.locator(".rvMetrics").innerText(), /444\.20/);
    await click("Reset example");
    await result();
    await click("Edit quantities");
    await page.getByLabel("Units for A").fill("7");
    await click("Recalculate edit");
    await page.getByText(/Edited basket is infeasible/).waitFor();
    await click("Edit quantities");
    await page.getByLabel("Units for A").fill("6");
    await click("Recalculate edit");
    await page
      .locator(".rvSummary")
      .getByText("Feasible · uncertified", { exact: true })
      .waitFor();
    await click("Discard edit");
    await result();
    await page.setViewportSize({ width: 390, height: 844 });
    await check("phone", true);
    await page.setViewportSize({ width: 320, height: 760 });
    await check("narrow", true);
    let release, arrived;
    const pending = new Promise((res) => {
      release = res;
    });
    const started = new Promise((res) => {
      arrived = res;
    });
    await page.route(
      "**/api/review/example",
      async (route) => {
        const response = await route.fetch();
        arrived();
        await pending;
        await route.fulfill({ response }).catch(() => {});
      },
      { times: 1 },
    );
    await scenario.selectOption("240.00");
    await started;
    await click("Clear session");
    release();
    await page.getByText(/Session cleared/).waitFor();
    await page.waitForTimeout(350);
    assert.equal(await page.locator(".rvSummary").count(), 0);
    await click("Load private files");
    await check("form");
    const form = page.locator(".rvFiles");
    for (const [name, v] of Object.entries({
      store: "Synthetic shop",
      supplier: "Synthetic vendor",
      asof: "2026-11-30",
      budget: "360",
      lead: "3",
      holding: "0.02",
    })) {
      await form.locator('[name="' + name + '"]').fill(v);
    }
    for (const name of [
      "landed",
      "simple",
      "inbound_complete",
      "history_complete",
      "separate",
    ])
      await form.locator('[name="' + name + '"]').check();
    for (const [name, text] of Object.entries(templates.files)) {
      await page.getByLabel(name + ".csv", { exact: true }).setInputFiles({
        name: name + ".csv",
        mimeType: "text/csv",
        buffer: Buffer.from(
          name === "draft" ? text.replace("sku,units", "code,units") : text,
        ),
      });
    }
    await click("Preview files");
    await page.getByText(/Map each required/).waitFor();
    await page.getByLabel("draft sku", { exact: true }).selectOption("code");
    await click("Preview files");
    await button("Review this draft").waitFor();
    assert.equal(await page.locator(".rvSummary").count(), 0);
    await check("preview");
    await click("Review this draft");
    await result();
    assert.match(
      await page.locator(".rvContext").innerText(),
      /Synthetic shop/,
    );
    assert.match(await page.locator(".rvMetrics").innerText(), /466\.44/);
    await check("private");
    await page
      .locator(".rv summary")
      .filter({ hasText: "Pilot record" })
      .click();
    await page
      .getByRole("combobox", { name: "Chosen order" })
      .selectOption("optimizer");
    for (const box of await page.getByLabel(/Decision reason/).all())
      await box.fill(" =2+2");
    const decision = await download("Download pilot record");
    assert.ok(
      decision.includes("actual_receipt_dates_and_units") &&
        decision.includes("' =2+2") &&
        decision.includes("accepted"),
    );
    await click("Clear session");
    assert.equal(await page.locator("input[type=file]").count(), 0);
    assert.doesNotMatch(
      await page.locator("body").innerText(),
      /Synthetic shop/,
    );
    assert.equal(
      await page.evaluate(() => localStorage.length + sessionStorage.length),
      0,
    );
    await click("Order plan");
    await page.getByTestId("spend").waitFor({ timeout: 90000 });
    await click("Review an order");
    await result();
    assert.match(await page.locator(".rvContext").innerText(), /Harbour Shop/);
    console.log(
      "PASS · 3 scenarios, PDF, CSV, edit, mapping, preview, stale result, clear, private pilot record, 1440/390/320 widths, axe",
    );
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
