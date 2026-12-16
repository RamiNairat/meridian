# Public demo runbook

[Open Meridian](https://meridian-rami.vercel.app/) or [run the private workstation version](DEPLOYMENT.md).

## What runs where

- The Vite hosted build opens the purchase review. The worked order in `src/opening.json` comes from `meridian.review_web.run("example", {})`. A release test compares the entire result, including the CSV and run identity, except for solve time. After intentional engine changes regenerate that file from the reviewed engine and rerun the checks. A cold visit needs no function to display the opening basket.
- All new calculations use same-origin requests. Vercel rewrites `/api/*` and `/health` to [the Python entry point](../api/index.py). Explicit routes reuse the FastAPI handlers. Vercel builds the client with Node 22. The Python 3.12 runtime uses a subset of the workstation lock pinned in [pyproject.toml](../pyproject.toml).
- A disposable per-process directory holds only regenerated synthetic warehouse and forecast caches. No database service, API keys or persistent volume are required. The first retail request can take several seconds. Warm instances reuse synthetic results. Restarts discard those caches. Do not use this deployment for business records.
- The CAD review, order plan, replay, segmentation, promotions and experiments remain distinct. The UK forecasts use published sales aggregates under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with [source and processing details](DATA.md). The example cannot establish commercial savings. On 78 eligible simulated histories, mean contribution was CAD 0.85 below greedy. See [evaluation and uncertainty](VALIDATION-V22.md).
- Review edits live in the current tab. The optional **Save plan** action persists simulated plans in this browser's local storage. Other people sharing a browser profile can see saved plans. Exported files remain on the device. Provider access logs may include ordinary connection metadata. No application analytics or external fonts are required.
- Sales ingestion, private review files, local history, pilot follow-up, database publishing and BI exports remain workstation features. Only synthetic review requests are accepted. The server rejects cross-site JSON posts, bodies over 1 KiB and private operations. It limits each instance to three ordinary calculations and one replay or frontier calculation concurrently. Up to eight additional requests can wait about ten seconds. Saturation returns 429. These controls do not provide a global per-user quota.
- The function timeout is 60 seconds. The optimization deadline remains three seconds per solve. A fallback is not certified optimal. The [Hobby plan](https://vercel.com/docs/plans/hobby) is for personal, noncommercial use. Quotas include other projects on the same team. If limits are exhausted the demo may be unavailable until reset. Review [function limits](https://vercel.com/docs/functions/limitations) before changing dependencies.

## Test and publish

1. Work on a branch. Follow [the workstation checks](DEPLOYMENT.md). Run `npm ci`, `npm run lint`, `npm run build`, and `python -m pytest -q` in the locked environment. Test both private and read-only modes. Build the hosted variant separately with `npm run build -- --mode hosted`. Restore the workstation build with `npm run build` before using it locally.
2. Verify the linked Vercel project is **meridian** under the personal Hobby team. Use a clean checkout and inspect `.vercelignore` and the upload list. Keep the project root at the repository root. Do not include local caches or private files. Use a branch preview or `vercel deploy --environment preview`.
3. Set `MERIDIAN_URL` to the HTTPS preview origin without a trailing slash and optionally set `SHOTS` to an empty output directory. Install the locked Playwright engines with `npx playwright install chromium firefox webkit`. From the repository root run the following checks in the Python and Node environments above.

```sh
python -m tests.hosted_api
node tests/hosted.mjs
```

The Python check compares complete baskets, CSVs, forecasts, warehouse measures, replay and the service frontier to a fresh local engine. Timing fields vary. The browser check uses new contexts, captures screenshots and tests a one-page Chromium printout. Automatic axe checks cover selected WCAG 2.0 and 2.1 A and AA rules. They cannot establish full conformance.

The **Hosted demo** Actions workflow runs the three browser checks on Linux. Dispatch it manually on main for production. For a preview, use a `deploy/` branch with a final Git trailer of the form `Preview: https://meridian-<id>-raminairats-projects.vercel.app` on the tested commit. The preview checks request that Vercel omit its development toolbar. Production uses ordinary browser requests.

4. Merge a validated branch into `main` after CI passes. Check the Vercel deployment and confirm the production alias. For a manual release, use `vercel promote <tested-preview-url> --yes` and wait for the new production build. Repeat both checks against the live origin and confirm `/health` reports read-only mode and 65,880 rows. Use Vercel's deployment history to restore the last verified version if necessary.
