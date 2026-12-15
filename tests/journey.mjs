import AxeBuilder from "@axe-core/playwright";
import { chromium } from "playwright";
import { readFile, mkdir } from "node:fs/promises";
import assert from "node:assert/strict";
const browser = await chromium.launch(
  process.env.CHROME_CHANNEL === "bundled"
    ? {}
    : { channel: process.env.CHROME_CHANNEL || "chrome" },
);
const baseURL = process.env.MERIDIAN_URL || "http://127.0.0.1:8741";
const shots = process.env.SHOTS || ".local/screenshots";
await mkdir(shots, { recursive: true });
const errors = [];
const cad = (v) =>
  (v / 100).toLocaleString("en-CA", { currency: "CAD", style: "currency" });
try {
  const context = await browser.newContext({
    baseURL,
    viewport: { width: 1440, height: 900 },
  });
  const page = await context.newPage();
  page.setDefaultTimeout(20000);
  page.on("console", (m) => {
    if (["warning", "error"].includes(m.type())) errors.push(m.text());
  });
  page.on("pageerror", (e) => errors.push(e.message));
  const click = (name) =>
    page.getByRole("button", { name, exact: typeof name === "string" }).click();
  const shot = async (name) => {
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(240);
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      true,
      "horizontal overflow " + name,
    );
    await page.screenshot({ path: shots + "/" + name + ".png" });
    if (
      [
        "order",
        "forecast",
        "replay",
        "models",
        "sales",
        "phone-detail",
        "overview",
        "labs",
        "policy",
        "stress",
        "tablet",
        "mobile-overview",
      ].includes(name)
    ) {
      const scan = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      for (const v of scan.violations) {
        console.log(
          name,
          v.id,
          v.nodes.length,
          v.nodes[0].target,
          v.nodes[0].failureSummary,
        );
        errors.push(name + " " + v.id);
      }
    }
  };
  async function plan(data) {
    return (await page.request.post("/api/plan", { data })).json();
  }
  async function match(p) {
    await page
      .getByTestId("spend")
      .getByText(cad(p.summary.spend), { exact: true })
      .or(page.getByText(cad(p.summary.spend), { exact: true }).first())
      .first()
      .waitFor();
    assert.equal(
      await page.getByTestId("spend").textContent(),
      cad(p.summary.spend),
    );
  }
  async function save(name) {
    await click("Save plan");
    await page.getByLabel("Scenario name").fill(name);
    await click("Save snapshot");
  }
  async function saved(name, action) {
    await click(/^Saved/);
    await page
      .locator(".saved")
      .filter({ hasText: name })
      .getByText(action, { exact: true })
      .click();
  }
  const start = Date.now();
  await page.goto("/");
  await page.waitForSelector(".detail .plot", { timeout: 90000 });
  console.log("first interactive ms", Date.now() - start);
  const a = await plan({});
  await match(a);
  await shot("order");
  await click("Policy settings");
  await page.getByRole("slider", { name: /Daily holding cost/ }).fill("4");
  await click("Recalculate");
  const higher = await plan({ holding: 4 });
  await match(higher);
  await page
    .locator(".notice")
    .getByText(/change in expected contribution/)
    .waitFor();
  assert.ok(
    (await page.locator(".notice").innerText()).includes(
      cad(higher.summary.contribution - a.summary.contribution),
    ),
  );
  assert.equal(
    cad(higher.summary.contribution - a.summary.contribution),
    "-$566.98",
  );
  await click("Reset plan");
  await match(a);
  assert.equal(await page.locator(".lines tbody tr").count(), 120);
  const top = a.rows.slice().sort((a, b) => b.gain - a.gain)[0];
  assert.ok((await page.locator(".detail").innerText()).includes(top.name));
  assert.ok(
    (await page.locator(".orderbox").innerText()).includes(
      top.packs + " × " + top.pack,
    ),
  );
  await click("Forecast detail");
  await page.getByText("Daily figures", { exact: false }).click();
  assert.equal(await page.locator("dialog details tbody tr").count(), 56);
  await page.locator("dialog").evaluate((el) => (el.scrollTop = 0));
  await shot("forecast");
  await page.getByLabel("Markdown").selectOption("15");
  await page
    .locator('table[aria-label="Promotion sensitivity"] tbody tr')
    .first()
    .waitFor();
  assert.equal(
    await page
      .locator('table[aria-label="Promotion sensitivity"] tbody tr')
      .count(),
    4,
  );
  await page
    .locator("dialog")
    .evaluate((el) => (el.scrollTop = el.scrollHeight));
  await shot("promotion");
  await page.keyboard.press("Escape");
  await click("Northline +4 days");
  const d = await plan({ delay: 4 });
  await match(d);
  assert.match(
    await page.locator(".notice").innerText(),
    /different protection dates/,
  );
  await page.getByLabel("Search products").fill("Northline");
  assert.equal(await page.locator(".lines tbody tr").count(), 30);
  assert.ok(
    (await page.locator(".lines tbody").innerText()).includes("5 → 9 days"),
  );
  await page.getByLabel("Search products").fill("");
  await save("Delay");
  await click("2,000");
  const b = await plan({ delay: 4, budget: 1700000 });
  await match(b);
  assert.ok(b.summary.objective > d.summary.objective);
  await click("View changes");
  const changes = b.rows.filter((r, i) => r.packs !== d.rows[i].packs);
  assert.equal(await page.locator(".lines tbody tr").count(), changes.length);
  await save("Revised");
  await page.reload();
  await match(a);
  await saved("Revised", "Load");
  await match(b);
  await saved("Delay", "Compare");
  await click("View changes");
  await page.waitForSelector(".detail .plot");
  await shot("compare");
  const download = page.waitForEvent("download");
  await click("Export CSV");
  const csv = await readFile(await (await download).path(), "utf8");
  const lines = csv.trim().split(/\r?\n/).slice(1);
  assert.equal(lines.length, b.summary.lines);
  assert.equal(
    lines.reduce((total, l) => total + Number(l.split(",").at(-2)), 0),
    b.summary.spend,
  );
  for (const line of lines) {
    const cells = line.split(",");
    const r = b.rows[+cells[1]];
    assert.equal(+cells.at(-3), r.cost);
    assert.equal(+cells.at(-4), r.units);
  }
  console.log(
    "reconciled",
    lines.length,
    b.summary.spend,
    changes.length,
    "changed",
  );
  await click("Reset plan");
  await match(a);
  await page.getByLabel("Budget · CAD").fill("-10");
  await page.getByRole("alert").waitFor();
  await click("Reset plan");
  await page.route("**/api/plan", async (route) => {
    if (route.request().postDataJSON().budget === 1600000)
      await new Promise((r) => setTimeout(r, 600));
    await route.continue().catch(() => {});
  });
  await page.locator("#cash").fill("16000");
  await click("Apply");
  await page.locator("#cash").fill("17000");
  await click("Apply");
  const larger = await plan({ budget: 1700000 });
  await match(larger);
  await page.waitForTimeout(700);
  await match(larger);
  await page.unroute("**/api/plan");
  await click("Reset plan");
  await match(a);
  await click("Replay");
  assert.equal(await page.locator("tbody:visible").count(), 0);
  await page.getByLabel("Order date").selectOption("42");
  await click("Reveal outcomes");
  await page.getByText("Lost units", { exact: true }).waitFor();
  await shot("replay");
  await click("Models");
  await click("UCI Online Retail · GBP");
  await page.getByText(/Daqing Chen/).waitFor();
  assert.ok((await page.locator("main").innerText()).includes("541,909"));
  await shot("models");
  await click("Sales & data");
  for (const [i, file] of ["sales", "sales", "invalid"].entries()) {
    await click("Import CSV");
    await page
      .getByLabel("Sales CSV")
      .setInputFiles("samples/" + file + ".csv");
    await page.getByText(/source rows/).waitFor();
    await click("Import sales");
    if (i === 2) {
      await page.getByText(/Rejected\. 4 issues/).waitFor();
      assert.ok((await page.locator("dialog").innerText()).includes("Row 2"));
      await shot("errors");
      await click("Close");
    } else {
      await page.getByText("70 lines", { exact: true }).waitFor();
      if (i === 1)
        await page
          .getByText(/Reused · 70 rows/)
          .first()
          .waitFor();
    }
  }
  await page.getByText("70 lines", { exact: true }).waitFor();
  await click("Import CSV");
  await page.getByLabel("Import mode").selectOption("append");
  await page.getByLabel("Sales CSV").setInputFiles({
    name: "later.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "date,store,sku,units,price\n2025-12-01,Annex,T-1,1,9.50",
    ),
  });
  await page.getByText(/source rows/).waitFor();
  await click("Import sales");
  await page.getByText("71 lines", { exact: true }).waitFor();
  await page.getByText(/2 batches/).waitFor();
  await click("Restore GTA demo");
  await page.getByText("65,880 daily records").waitFor();
  await shot("sales");
  await click("Overview");
  const net = page.locator(".kpis strong").first();
  await page.getByText("$287,562.09", { exact: true }).first().waitFor();
  assert.equal(await net.innerText(), "$287,562.09");
  await shot("overview");
  await page.getByRole("slider").press("Home");
  assert.match(await page.locator(".readout").innerText(), /Aug 4/);
  await page.getByRole("button", { name: "Queen West", exact: true }).click();
  await page.getByText("Queen West ×").waitFor();
  assert.notEqual(await net.innerText(), "$287,562.09");
  await page.locator(".matrix button:enabled").first().click();
  await page.locator(".ranked button").first().click();
  await page.locator(".analysis h2").filter({ hasText: "(1)" }).waitFor();
  await click("Reset filters");
  await page.locator(".matrix button:enabled").first().waitFor();
  await page.setViewportSize({ width: 1920, height: 1080 });
  await shot("wide");
  await page.locator(".matrix").scrollIntoViewIfNeeded();
  await shot("segments");
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.setViewportSize({ width: 768, height: 1024 });
  await shot("tablet");
  await page.setViewportSize({ width: 390, height: 844 });
  await shot("mobile-overview");
  await page.setViewportSize({ width: 1366, height: 768 });
  await click("Forecast lab");
  await page.getByLabel("Study").selectOption("uci");
  await page.getByText(/Exploratory only/).waitFor();
  await page
    .getByRole("button", { name: "Weekday median", exact: true })
    .click();
  await page.getByLabel("Scored product").selectOption({ index: 2 });
  await page.getByText(/78.1% WAPE/).waitFor();
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot("labs");
  await page.getByLabel("Study").selectOption("fresh");
  await page.getByText(/latent units lost/).waitFor();
  await page.getByLabel("Final demand segment").selectOption("Intermittent");
  await page.getByText(/observations inside/).waitFor();
  await click("Policy lab");
  await page.getByRole("slider", { name: /Fill threshold/ }).fill("100");
  await page.getByText("Infeasible", { exact: true }).waitFor();
  await page.getByLabel("Trial", { exact: true }).selectOption("3");
  await page.getByLabel("Service weight").selectOption("5");
  await shot("policy");
  await page
    .getByRole("combobox", { name: "Experiment", exact: true })
    .selectOption("stress");
  await page.getByText(/This experiment includes unproven/).waitFor();
  await page.getByLabel("Trial", { exact: true }).selectOption("2");
  const weeks = page.getByRole("table", { name: "Weekly solver diagnostics" });
  await weeks
    .getByText(/Feasible fallback/)
    .first()
    .waitFor();
  const frameTrial = () =>
    weeks.evaluate((el) =>
      el.closest("section").scrollIntoView({ block: "start" }),
    );
  await frameTrial();
  await shot("stress");
  await page
    .getByRole("combobox", { name: "Experiment", exact: true })
    .selectOption("interactive");
  const operational = await (
    await page.request.get("/api/research/experiment?mode=interactive")
  ).json();
  await page.getByText(operational.narrative, { exact: true }).waitFor();
  const example = operational.trials.findIndex((t) =>
    t.optimized.weeks.some((w) => w.diagnostics.gap > 0),
  );
  if (example !== -1) {
    await page
      .getByLabel("Trial", { exact: true })
      .selectOption(String(example));
    await weeks.waitFor();
    for (const [i, w] of operational.trials[
      example
    ].optimized.weeks.entries()) {
      const gap = w.diagnostics.gap;
      const rendered = await weeks
        .locator("tbody tr")
        .nth(i)
        .locator("td")
        .nth(4)
        .innerText();
      if (gap > 0)
        assert.ok(rendered.startsWith("<") || parseFloat(rendered) > 0);
      if (gap === 0) assert.equal(rendered, "0%");
    }
    await frameTrial();
    await shot("operational");
  }
  await click("Use in order plan");
  await page.getByText(/Service weight · /).waitFor();
  await match(await plan({ premium: 800 }));
  await click("Reset plan");
  await match(a);
  await page.setViewportSize({ width: 1440, height: 900 });
  await click("Order plan");
  await match(a);
  await page.setViewportSize({ width: 390, height: 844 });
  await shot("phone");
  await page.locator(".rowlink").first().click();
  await page.waitForSelector("dialog .plot");
  await shot("phone-detail");
  await page.locator("dialog").getByText("Forecast detail").click();
  await shot("phone-forecast");
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 320, height: 740 });
  await shot("narrow");
  assert.deepEqual(errors, []);
  console.log(
    "PASS · orders, holding comparison, export, replay, UCI, imports, overview, ABC-XYZ, forecast & policy labs, responsiveness, axe and console",
  );
} finally {
  await browser.close();
}
