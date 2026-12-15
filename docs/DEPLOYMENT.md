# Run, reproduce and deploy

## Local workstation

Use Python 3.12 and Node.js 22 with npm. Clone the repository to a writable folder. From a shell outside a virtual environment, run `py -3.12 launch.py` on Windows or `python3.12 launch.py` on macOS or Linux. The launcher builds a missing client and installs Python packages into .venv. Run `npm ci` and `npm run build` after changing frontend source or dependencies. An active Python environment must already contain the locked packages.

Open [Review an order](http://127.0.0.1:8742/#review) or [health](http://127.0.0.1:8742/health). Set MERIDIAN_PORT to override the launcher's default port. Use Ctrl+C to stop it.

The private application is single-user. Keep MERIDIAN_HOME on trusted local storage. Never point it at an uploaded cache. Model bundles use joblib. Set environment variables before process start. The Python launcher does not parse .env. Example in PowerShell for a clean read-only run from the repository root follows.

```powershell
$env:PYTHONUTF8="1"
$env:MERIDIAN_READ_ONLY="1"
$env:MERIDIAN_HOME="$PWD/.local/public"
$env:LOKY_MAX_CPU_COUNT="4"
py -3.12 launch.py
```

Use MERIDIAN_READ_ONLY=0 only on a private workstation. Read-only mode hides local histories and refuses imports. It still computes scenarios and writes disposable local caches. Saved scenarios use the visitor's own browser. Private order reviews do not use these demo caches or saved scenarios. In read-only mode only the synthetic review is enabled. Application events include route template, method, status and milliseconds. Request bodies and filenames are omitted. Uvicorn adds its own prefix. Pipeline events are JSON lines. Health reports data hash, version, mode and row count. Health includes the active interactive deadline. It does not validate every research artifact.

MERIDIAN_INTERACTIVE_SECONDS accepts finite values from 0 to 10 and defaults to 3. MERIDIAN_RESEARCH_SECONDS accepts a finite nonnegative limit and defaults to 30. Restart after changes to clear the scenario cache. Zero forces a verified fallback when the answer requires search. A trivial plan can still be proved directly. The policy frontier runs multiple solves. A limit applies to each solve. Legacy demo optimization events include method, active objective, termination, certificate, fallback, candidate values, spend, utilization, timing and available gaps.

## Reproduce the checks

From a new PowerShell in the repository root, with Node 22 and Chrome installed, run the following. The isolated interpreter below is also used for the research commands.

```powershell
$env:PYTHONUTF8="1"
$env:LOKY_MAX_CPU_COUNT="4"
py -3.12 -m venv .venv
$py=".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.lock
& $py -m pip check
npm ci
npm run lint
npm run build
& $py -m ruff check meridian tests launch.py
& $py -m coverage run --branch --source=meridian -m pytest -q
& $py -m coverage report -m --fail-under=75
& $py -m meridian.pipeline
& $py -m meridian star
& $py tests/accept.py
& $py tests/accept.py --public
& $py tests/accept.py --fallback
& $py tests/accept.py --review
& $py tests/accept.py --review --public
& $py tests/accept.py --review --fallback
```

If the shared Windows pytest temporary directory is inaccessible, pass `--basetemp=.local/test-NEWID` with an unused short directory and an existing .local parent. Pytest clears its base directory. For bundled Chromium use `npx playwright install chromium` and set `$env:CHROME_CHANNEL="bundled"`. Acceptance launches isolated servers on ephemeral ports. SHOTS selects the screenshot folder. Tests use disposable data for file mutations.

## V2.2 order review

See the [review dictionary](ORDER_REVIEW.md) and [validation commands](VALIDATION-V22.md). All V2.2 experimental results use their own directory.

## Repeat archived V2.1 research

Use a working copy because these commands regenerate evidence. The UI uses bundled reports until you restart. Research needs the original UCI input on the first reproduction only. For offline use provide the matching Online Retail.xlsx via `& $py -m meridian uci --file "../Online Retail.xlsx"` in a scratch project. That legacy command rewrites results/uci.json. The expected workbook SHA-256 is in the archived results/uci.json. Keep this baseline and the original SKU list for comparison.

```powershell
& $py -m meridian.verify_forecasts
& $py -m meridian.checks
$prior = @(Get-ChildItem results/v21/runs/*.json | ForEach-Object FullName)
& $py -m meridian.experiment --mode all
if ($LASTEXITCODE) { throw "Inspect the run files before continuing." }
$new = @(Get-ChildItem results/v21/runs/*.json | Where-Object { $_.FullName -notin $prior })
$operational = @($new | Where-Object Name -Like 'interactive-*')
$stress = @($new | Where-Object Name -Like 'stress-*')
if ($operational.Count -ne 1 -or $stress.Count -ne 1) { throw "Check run IDs." }
& $py -m meridian.reliability --interactive $operational[0].FullName --stress $stress[0].FullName
if ($LASTEXITCODE) { throw "The three runs did not reconcile." }
& $py -m meridian.bench
& $py -m meridian.evidence
& $py -m meridian.pipeline
```

The verifier refits all candidates using the archived cleaned workbook input. To regenerate the underlying V2 forecast archives themselves, use a separate copy and run `python -m meridian.research`. It writes the three panels and compressed paths under results/v2. Compare them with the preserved releases before using any new data.

The benchmark command measures the current implementation. The optional `--v2` argument takes a trusted earlier source tree and executes its benchmark in a child process. The archived two-version timing comparison requires that separate source tree. The [paired data](../results/v21) use integer cents for cash, fractions for rates and seconds for computation. The ledger’s experiment column identifies the scenario schedule. Its mode column records the limits passed to the solver. Stress uses interactive limits with zero search time in weeks one and two.

Each attempt writes results/v21/runs/MODE-ID.json. The strict reference changes only on a complete certified standard design. The comparison command checks matching input hashes, held stock, demand conservation, contributions, all weekly budgets, certification and candidate objective values. It writes operational and stress results, the ledger and the [reliability report](../RELIABILITY.md). It also references the independent [single-date regression fixtures](../results/v21/forced-dates.json). Recreate their conditions with `python -m pytest tests/test_reliability.py -k audited_dates`. For any attempt including a failed research run, `python -m meridian.evidence --run results/v21/runs/MODE-ID.json` renders a standalone interpretation to stdout. Replace MODE-ID with the printed filename stem.

For exploratory runs use `python -m meridian.experiment --mode research --seconds 30 --config experiment.json --out .local/study`. Budget is in cents, delay in days, volatility is lognormal σ, holding in cents per unit-night, service is a quantile and stock_ratio scales opening on-hand. Each Cartesian cell and repetition gets a new seed. The supplied comparison uses the shipped configuration. Schedule other heavy work separately when measuring latency.

## Recovery and dbt

Inspect MERIDIAN_HOME/runs/ID/run.json to see the last started stage. A failed run retains the previous published.json. A killed process can leave a running status and an unreferenced building directory. Resolve the underlying file, schema or dependency issue. For suspected cache corruption use a fresh MERIDIAN_HOME, then rerun the pipeline. Successfully versioned inputs are reused when healthy. Preserve the original directory for diagnosis. A source-version mismatch requires regenerating the corresponding research results in a working copy and restarting the server. Never hand-edit a hash to force a match. For CSV errors correct the source and retry. A rejected import does not replace the active dataset.

The optional dbt profile uses a separate DuckDB database beside the star folder. Set MERIDIAN_STAR to the absolute directory containing the eight Parquet files. The following assumes default MERIDIAN_HOME and a preceding star export.

```powershell
py -3.12 -m venv .local/dbt-env
& ./.local/dbt-env/Scripts/python.exe -m pip install -r dbt/requirements.lock
$env:MERIDIAN_STAR=(Resolve-Path .local/star).Path.Replace("\","/")
$env:DBT_SEND_ANONYMOUS_USAGE_STATS="false"
& ./.local/dbt-env/Scripts/dbt.exe build --project-dir dbt --profiles-dir dbt
```

## Read-only container

The supplied Dockerfile compiles the frontend in a Node stage, copies only runtime files and reports, and runs Uvicorn as UID 10001. Compose limits the local binding to loopback, keeps the root filesystem read-only and allocates temporary space for the cache. No credentials or private volumes are required. Run these commands on a Docker host.

```powershell
$env:MERIDIAN_PORT="8742"
docker compose config --quiet
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://127.0.0.1:8742/health
docker compose logs --tail 20
docker compose down
```

Expect a ready response, read_only true and 65,880 rows. Verify /api/import returns HTTP 403 for a valid JSON upload. The [CI workflow](../.github/workflows/check.yml) runs lint, build, coverage, warehouse publication, export, six browser journeys, Compose validation and a Docker image build. It does not deploy a service.
