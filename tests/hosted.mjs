import { chromium, firefox, webkit } from "playwright";
import AxeBuilder from "@axe-core/playwright";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import assert from "node:assert/strict";
const baseURL = process.env.MERIDIAN_URL;
assert(baseURL?.startsWith("https://"));
const out = process.env.SHOTS || ".local/hosted";
await mkdir(out, { recursive: true });
// Avoid the Vercel feedback toolbar on preview URLs only.
const extraHTTPHeaders = baseURL.endsWith("-raminairats-projects.vercel.app")
  ? { "x-vercel-skip-toolbar": "1" }
  : {};
const summary = [];
for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch();
  try {
    const context = await browser.newContext({
      baseURL, extraHTTPHeaders,
      viewport: { width: 1440, height: 980 },
    });
    const p = await context.newPage();
    p.setDefaultTimeout(35000);
    const errors = [];
    p.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.status() + " " + r.url());
    });
    p.on("requestfailed", (r) => {
      if (!/ABORT|cancel|abort|interrupt/i.test(r.failure()?.errorText || ""))
        errors.push([r.url(), r.failure()]);
    });
    p.on("request", (r) => {
      if (!r.url().startsWith(baseURL + "/") && !/^(blob:|data:)/.test(r.url()))
        errors.push(r.url());
    });
    const click = (name) =>
      p.getByRole("button", { name, exact: true }).click();
    const text = (s) =>
      p
        .getByText(s, { exact: typeof s === "string" })
        .filter({ visible: true })
        .first()
        .waitFor();
    const summaryBox = p.locator(".rvSummary");
    const ready = async (re) => {
      await summaryBox.waitFor();
      assert.match(await summaryBox.innerText(), re);
    };
    async function scenario(s, re) {
      const [response] = await Promise.all([
        p.waitForResponse((r) => r.url().endsWith("/api/review/example")),
        p
          .getByRole("combobox", { name: "Scenario", exact: true })
          .selectOption(s),
      ]);
      assert(response.ok());
      await ready(re);
    }
    const audit = async (name) => {
      await p.evaluate(() => document.fonts.ready);
      const width = await p.evaluate(
        () => document.documentElement.scrollWidth - innerWidth,
      );
      assert(width <= 0, name + " overflow " + width);
      if (engine === chromium) {
        await p.screenshot({ path: out + "/" + name + ".png", fullPage: true });
        const { violations } = await new AxeBuilder({ page: p })
          .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
          .analyze();
        for (const v of violations)
          console.log(name, v.id, v.nodes[0].target, v.nodes[0].failureSummary);
        assert.equal(violations.length, 0, name);
      }
    };
    try {
      const root = await p.goto("/");
      assert.equal(root.status(), 200);
      await ready(/73\.08/);
      assert.equal(await p.getByText("Load private files").count(), 0);
      await audit("desktop");
      const launch = await p.evaluate(
        () => performance.getEntriesByType("navigation")[0].loadEventEnd,
      );
      console.log(engine.name(), "root load ms", launch);
      if (engine === chromium) {
        for (const [name, width, height] of [
          ["tablet", 768, 1024],
          ["mobile", 390, 844],
          ["narrow", 320, 740],
        ]) {
          await p.setViewportSize({ width, height });
          await audit(name);
        }
        await p.setViewportSize({ width: 1440, height: 980 });
        const pdf = await p.pdf({
          path: out + "/summary.pdf",
          preferCSSPageSize: true,
          printBackground: true,
        });
        assert.equal(
          (pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) || []).length,
          1,
        );
      }
      await click("Got it");
      await click("Inspect B");
      await text(/Requested 0 packs/);
      await scenario("240.00", /442\.88/);
      await text(/Draft needs correction/);
      const other = await browser.newPage({ baseURL, extraHTTPHeaders });
      await other.goto("/review");
      await other.locator(".rvSummary").waitFor();
      assert.match(await other.locator(".rvSummary").innerText(), /73\.08/);
      await scenario("none", /444\.20/);
      await p.getByLabel("Budget (CAD)").fill("199.99");
      await click("Apply");
      await summaryBox.waitFor();
      assert.match(await p.locator(".rvContext").innerText(), /199\.99/);
      assert.equal(
        await other.getByLabel("Budget (CAD)").inputValue(),
        "360.00",
      );
      await other.close();
      await click("Reset example");
      await ready(/73\.08/);
      await click("Edit quantities");
      await p.getByLabel("Units for A").fill("7");
      await click("Recalculate edit");
      await text(/Edited basket is infeasible/);
      await click("Edit quantities");
      await p.getByLabel("Units for A").fill("6");
      await click("Recalculate edit");
      await text("Feasible · uncertified");
      const dl = p.waitForEvent("download");
      await click("Detailed CSV");
      const detail = await readFile(await (await dl).path(), "utf8");
      assert.match(detail, /Buyer edit/);
      assert.match(detail, /Synthetic worked example/);
      await click("Clear session");
      await text(/Session cleared/);
      await click("Worked example");
      await ready(/73\.08/);
      console.log(engine.name(), "review, edit, isolation, CSV, reset passed");
      await click("Overview");
      await text("$287,562.09");
      await p.reload();
      await text("$287,562.09");
      if (engine === chromium) {
        await audit("overview");
        await click("Queen West");
        await text("Queen West ×");
        await click("Order plan");
        await p.getByTestId("spend").waitFor();
        await click("Northline +4 days");
        await p.getByRole("button", { name: "View changes" }).first().waitFor();
        const plan = p.waitForEvent("download");
        await click("Export CSV");
        assert.match(
          await readFile(await (await plan).path(), "utf8"),
          /spend_cents/,
        );
        await click("Reset plan");
        await p
          .getByRole("button", { name: "Export CSV" })
          .and(p.locator(":enabled"))
          .waitFor();
        await click("Replay");
        await click("Reveal outcomes");
        await text("Lost units");
        await click("Models");
        await click("UCI Online Retail · GBP");
        await text(/Daqing Chen/);
        await click("Sales & data");
        await text(/Local imports disabled/);
        assert.equal(await p.getByText("Import CSV").count(), 0);
        await click("Forecast lab");
        await p.getByLabel("Study").selectOption("fresh");
        await text(/latent units lost/);
        await click("Policy lab");
        await p.getByLabel("Trial", { exact: true }).selectOption("3");
        await p.getByLabel("Service weight").selectOption("5");
        await click("Review an order");
        await ready(/73\.08/);
      }
      assert.deepEqual(errors, []);
      summary.push({
        browser: engine.name(),
        version: browser.version(),
        loadMs: launch,
        errors,
      });
      console.log("PASS", summary.at(-1));
      await writeFile(out + "/browsers.json", JSON.stringify(summary, null, 2));
    } catch (e) {
      console.log(errors, (await p.locator("main").innerText()).slice(0, 680));
      await p.screenshot({ path: out + "/failed.png" });
      throw e;
    }
  } finally {
    await browser.close();
  }
}
