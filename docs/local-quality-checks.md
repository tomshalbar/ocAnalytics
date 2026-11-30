# Local quality checks

## Data flow

The RecSports GitHub Actions workflow runs `modeling.src.scrape_pipeline`.
The scraper selects upstream fields and attaches a collection timestamp, then
the backend data service inserts snapshots into Supabase PostgreSQL
(`raw_recsports_data`). FastAPI reads those snapshots for latest readings,
history, statistics, trends, and collection health.

The Expo app uses the API on Home, Area Details, Trends, and Plan. Its request
and adapter layers validate responses and translate source location IDs into
display data. Preferences still uses demo fixtures.

Forecasting can run inference locally or serve previously published database
snapshots. Render is configured with forecasting disabled by default and uses
database mode when enabled. For operational details, see
[backend deployment](backend-deployment.md) and
[local forecast publishing](local-forecast-publishing.md).

## Offline Python checks

Run from the repository root in an existing Python environment with the
dependencies from `backend/requirements-test.txt`. The scraper tests also use
`requests`, which is already listed in `environment.yml`. Use a
`python-dotenv` version supporting `PYTHON_DOTENV_DISABLED` (verified with 1.2.3).

```sh
env PYTHON_DOTENV_DISABLED=1 DATABASE_URL= FORECAST_ENABLED=false \
  python -m unittest discover -s backend/tests -v
env PYTHON_DOTENV_DISABLED=1 DATABASE_URL= FORECAST_ENABLED=false \
  python -m unittest discover -s modeling/tests -v
```

Backend tests mock database access. Scraper tests mock HTTP requests and retry
delays. Forecast preprocessing tests use synthetic hourly readings and arrays.
Keep discovery scoped to the two test directories. The root `test_db.py`
opens a configured database connection at import time. The production scraper
writes occupancy readings. Forecast publishing normally writes snapshots, and
even its dry-run mode reads history and runs inference.

## Offline mobile checks

Use Node 24. The mobile tests import TypeScript directly. Node's type
transformation handles that syntax, and a temporary resolver maps Expo's
`@/` alias for the standalone test runner. Run this from the repository root.

```sh
qa_dir=$(mktemp -d)
cat > "$qa_dir/mobile-alias.mjs" <<'JS'
import { registerHooks } from 'node:module';
import { pathToFileURL } from 'node:url';

const sourceRoot = pathToFileURL(process.cwd() + '/mobile/src/');
registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier.startsWith('@/')) {
      return nextResolve(new URL(specifier.slice(2) + '.ts', sourceRoot).href, context);
    }
    return nextResolve(specifier, context);
  },
});
JS
node --experimental-transform-types --import "$qa_dir/mobile-alias.mjs" \
  --test mobile/tests/*.test.mjs
```

An `ERR_UNKNOWN_FILE_EXTENSION` for `.ts` usually means the current Node
runtime lacks TypeScript support. An `ERR_MODULE_NOT_FOUND` mentioning
`@/domain` means the runner has no resolver for the app alias.

## Known gaps and follow-up

- A successful upstream response containing `[]` raises `KeyError` during
  scraper column selection. Missing required columns can fail at the same
  step. Validate the decoded shape before selecting fields and define graceful
  handling for empty or incomplete batches.
- A future collection timestamp counts as stale in `/health/data`, while
  the occupancy API's age comparison treats it as fresh. Define a clock-skew
  policy and apply it consistently to both views.
- Mobile onboarding still describes Home and Area Details as demo previews.
  Update that guide to reflect their API-backed paths and the Node alias
  requirement.
- The offline suites cover client contracts and simulated failures. Native
  device rendering, live SQL semantics, and model inference need separate
  verification in suitable environments.
