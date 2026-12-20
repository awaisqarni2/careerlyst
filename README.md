# careerlyst 2.3 | AI Career Platform

Version 2.2: mobile outside-tap dismissal, automatic refresh after profile changes, broader live feed coverage, improved role matching and clearly labelled related matches. No fabricated vacancies. The free Render demo uses temporary SQLite; PostgreSQL is recommended for permanent accounts.
A profile-first AI career platform. React + Tailwind CSS, Django with session authentication, PostgreSQL for production (SQLite for local development). This React/Django codebase is independent of the earlier Sites preview. It includes improved job metadata, readable job details and original application links.

**Live demo:** https://carrerlyst.onrender.com/ (free Render SQLite, temporary data). For permanent free PostgreSQL, connect a Neon database via `DATABASE_URL` (see [docs/Deployment_Guide.pdf](docs/Deployment_Guide.pdf)); a Render-managed free PostgreSQL Blueprint is also included in `render.postgres.free.yaml`.

## Documentation

All project documentation is located in the `docs/` directory:

- **Product Requirements Document (PRD):** [docs/PRD.md](docs/PRD.md)
- **Render + Neon PostgreSQL Deployment Guide:** [docs/Deployment_Guide.pdf](docs/Deployment_Guide.pdf)
- **Hackathon / Project Presentation:** [docs/Presentation.pptx](docs/Presentation.pptx)

## Version 2.3 — job lifecycle and CV import

- Browse current listings as a guest, or toggle All active jobs without profile filtering. No match score is fabricated when no profile exists.
- Job cards open dedicated shareable detail routes with match score, source links, Apply Now and Tailor my resume. Guests must sign in before saving or tailoring.
- Import PDF/DOCX/TXT locally into editable profile fields. Scan/image extraction is optional, with explicit consent and an API-configured vision model. Review all imported fields. The document is not persisted.
- Active jobs have an indexed expiry and active flag. Records with a published deadline are retained and visible until that deadline unless marked closed. With no deadline, listings are visible only if last confirmed within 72 hours and not posted more than 30 days ago (when a posting date is supplied). Expired records remain stored for past resume history but are not offered in searches or detail routes.
- JSearch (OpenWeb Ninja, Google for Jobs) supports publisher-targeted queries for LinkedIn and Indeed. It does not use the official LinkedIn or Indeed APIs; publisher badges require a matching original listing URL. Direct employer links are preferred where provided. Coverage, quotas, freshness and redistribution rights depend on provider and publisher terms.

### Configure LinkedIn / Indeed coverage

1. Obtain a JSearch key at https://www.openwebninja.com/api/jsearch (confirm your plan permits storage and republication before enabling).
2. Django Admin → Integrations → Jsearch → enable and enter the private API key.
3. Options: `{"country":"pk","pages":2,"publisher_search":true,"default_location":"Pakistan"}`. Each search page consumes a credit, and each refresh can issue up to three queries. Pages are capped at five per query; adjust for budget.
4. Save, open the dashboard and refresh after completing the profile; then use the LinkedIn/Indeed source filter. Results are only shown if returned by the provider. Guest refresh only checks free shared feeds.
5. Optional recurring production task: `python manage.py recheck_jobs --limit 20` (each rechecked ID can consume a credit). A successful details response that omits an ID can indicate closure; failures do not mark jobs closed. Unknown closing dates remain uncertain. The paid Render cron example runs it daily.

Documentation: https://www.openwebninja.com/api/jsearch/docs and https://www.openwebninja.com/help/api/jsearch.

## Product flow

1. Sign up or log in. New accounts go to **Complete your profile**. Full name, target role and skills are required; users can enter employment preferences, education, experience, projects, languages, certifications and optional photo.
2. Save profile. The server searches configured live APIs, deduplicates and records source freshness. The dashboard shows relevant matches ranked by title, explicit skill mentions, experience and education evidence, and location/work-mode preferences.
3. Use the original job listing to apply. Save or open a vacancy, then click **Tailor CV**. Users can also build a general resume.
4. Choose Executive Teal, Editorial Rose or Classic ATS. Optionally enable model-assisted drafting. Directly edit the sections, name, accent color and portrait.
5. Prompt the assistant to revise the draft, or attach an image/PDF reference. AI interprets design and writing style, then generates a new version using the candidate's approved data; it does not copy third-party candidate details. Selectable A4 PDF is the complete export; the PNG preview contains page 1.
6. Approve factual claims before export. AI-generated wording is not guaranteed accurate; review it.

## Source structure

```
Carrerlyst_v2/
  frontend/
    src/
      App.jsx                 app shell and onboarding
      api.js                  same-origin session/CSRF API
      components/ui.jsx       shared UI and design system
      pages/
        Auth.jsx              registration and login
        Profile.jsx           onboarding and profile editor
        Jobs.jsx              ranked dashboard, filters and saved jobs
        Studio.jsx            resume canvas, AI prompts, reference upload
        Sources.jsx           integration and source status
      styles.css              Tailwind + responsive premium design
    package.json
    vite.config.js
  backend/
    manage.py
    requirements.txt
    config/                   Django configuration, URL routing, WSGI
    careers/
      models.py               profiles, jobs, resumes, caches, integrations
      migrations/
      admin.py                encrypted API keys, model registry
      views.py                authenticated JSON endpoints, exports
      services/
        providers.py           live API adapters
        aggregation.py         parallel bounded refresh, cache, persistence
        matching.py            explainable relevance scoring
        integrations.py        encrypted secrets and provider resolution
        resumes.py             AI prompt/reference processing, PDF generation
      management/commands/
        seed_integrations.py
        refresh_jobs.py
        bootstrap_admin.py
      tests.py                Django integration tests
  docs/
    PRD.md                     product requirements document
    Deployment_Guide.pdf       Render + Neon PostgreSQL deployment guide
    Presentation.pptx          project presentation deck
  tests/test_core.py           pure Python service tests
  render.yaml                  free Render web service blueprint
  render.postgres.free.yaml    free Render web + 30-day PostgreSQL blueprint
  render.production.yaml       paid Render web, PostgreSQL and daily cron
  neon.ts                      Neon project configuration
  build.sh
  .env.example
```

## Run locally

Prerequisites: Python 3.12, Node.js 22+, and npm. SQLite is used by default, so PostgreSQL is optional for local development. From the repository root, create and activate a virtual environment, install the backend packages, and create your local environment file:

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
Copy-Item .env.example .env
```

**macOS / Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cp .env.example .env
```

Initialize the database and create a local Django admin account:

```bash
cd backend
python manage.py migrate
python manage.py seed_integrations
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

In a second terminal, from the repository root, start the frontend:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL (usually http://localhost:5173/) and use http://127.0.0.1:8000/admin/ for Django Admin. Keep the hostname consistent in the browser because Django sessions and CSRF protection are hostname-sensitive. To use PostgreSQL locally, set `DATABASE_URL` in the untracked `.env` file; do not commit database credentials.

To serve a production-like local build:

```bash
cd frontend && npm install && npm run build
cd ../backend && python manage.py collectstatic --noinput
python manage.py runserver
```
## Admin panel: API keys and models

Sign in to **/admin/** with the superuser you created. The Integrations list includes seeded entries; click an entry or Add integration.

| Provider | Key setup | Purpose |
| --- | --- | --- |
| OpenAI | https://platform.openai.com/api-keys | Resume drafting and image/PDF reference interpretation; choose a vision-capable model |
| Groq | https://console.groq.com/keys | Fast text drafting and edit fallback |
| Gemini | https://aistudio.google.com/apikey | Multimodal resume editing; use an available OpenAI-compatible Gemini model |
| Tavily | https://app.tavily.com/ | Discover current job-page links on recognized recruiting domains |
| Jobicy | No key for its public API | Remote roles; query by role and skill terms |
| Arbeitnow | No key for the public API | Multi-company job feed, largely Europe |
| Jooble | https://jooble.org/api/about | Keyword and location search; obtain access in intended market |
| Adzuna | https://developer.adzuna.com/ | Job keyword/location search; requires app ID + app key |
| Greenhouse | Configure authorized employer board slugs | Employer job board feeds |
| Lever | Configure authorized employer site slugs | Employer job postings feeds |

- Set the **Provider**, **Label**, **Model name** (for AI), **Enabled**, **Vision** (only if the model supports image input), and **Priority** (lower runs first).
- Paste the key into **API key**, which is masked and write-only. It is encrypted at rest using Fernet. Keep SECRET_KEY (or optional INTEGRATION_ENCRYPTION_SECRET) stable across web and cron, and back it up securely. Never put credentials in Options or commit them to Git.
- Add more than one model for each AI provider. The assistant tries configured models in priority order; image/PDF references require at least one model marked vision-capable. Models need Chat Completions compatibility and JSON output support. An unavailable model can be replaced without code changes.
- Adzuna: paste app key in API key; enter Options as {"app_id":"YOUR_APP_ID","market":"gb"}. Select a market supported by your account. Not every country is supported.
- Greenhouse and Lever: set Options as {"boards":"company-one,company-two"}. Use employer board/site identifiers for boards you are authorized to aggregate. Up to eight boards per integration; provider API limits apply.
- Enable Jobicy/Arbeitnow by default. For third-party API integrations, check terms, attribution, access and quota before enabling in a commercial app.
- Tavily is **web discovery**, not a structured job board or proof a job is active. Those results only appear with the Web discoveries filter, are clearly marked, and link to the source. No LinkedIn/Indeed scraping.
- Admin setting changes affect next requests. API keys are not exposed by the React API. Environment variable defaults are supported, but seeded disabled records must be enabled explicitly to use env keys.
- Daily AI requests per account default to 10; adjust AI_DAILY_LIMIT. Use provider-side spend limits in production; review signup abuse prevention and terms before a public launch.

References: https://jobicy.com/jobs-rss-feed ; https://www.arbeitnow.com/blog/job-board-api ; https://help.jooble.org/en/support/solutions/articles/60001448238-rest-api-documentation ; https://developer.adzuna.com/overview ; https://developer.adzuna.com/docs/terms_of_service ; https://developers.greenhouse.io/job-board.html ; https://github.com/lever/postings-api ; https://docs.tavily.com/documentation/api-reference/endpoint/search ; https://console.groq.com/docs/quickstart ; https://ai.google.dev/gemini-api/docs/openai .

## Deploy on Render

This repository includes three Render configurations:

- `render.yaml`: free web service with temporary SQLite storage.
- `render.postgres.free.yaml`: free web service connected to a Render-managed free PostgreSQL database (the database is time-limited to 30 days).
- `render.production.yaml`: paid production example with PostgreSQL and a daily cron job.

For persistent data during a hackathon, use `render.postgres.free.yaml`. Create the database shortly before the event so its 30-day lifetime covers judging. Both resources use Render's default region in this Blueprint. Render connects the database to the web service using the internal `DATABASE_URL`; there is no need to paste a database URL manually.

### First deployment

1. Push the project to GitHub, including `render.postgres.free.yaml` and the latest application changes.
2. Sign in to [Render](https://dashboard.render.com/), choose **New + → Blueprint**, and connect the GitHub repository.
3. Select the `main` branch (or the branch you pushed) and set the Blueprint file path to `render.postgres.free.yaml`. Do not use `render.yaml` if you want Render PostgreSQL.
4. Review the planned resources. It should include a free Python web service and a free PostgreSQL database. Apply the Blueprint.
5. Open the web service's **Events** or **Deploys** page and wait for the deployment to finish. `build.sh` installs backend packages, builds the frontend, collects static files, runs migrations, seeds integration records, and attempts admin bootstrap.
6. Open the service URL shown in Render to use the app. Use `<service-url>/admin/` for Django Admin.

### Create the first admin account

There is no default admin username or password. In the web service's Render **Environment** page, add:

- `RENDER_ADMIN_EMAIL`: the email address to use as the Django admin username.
- `RENDER_ADMIN_PASSWORD`: a strong password that meets Django's password validation rules.

Save with **Save, rebuild, and deploy**. The deployment's `bootstrap_admin` command creates the superuser if that email does not already exist. Sign in at `<service-url>/admin/`, then remove `RENDER_ADMIN_PASSWORD` from the Render environment after confirming the account works. The command never replaces an existing account; if the email already exists, changing the variable will not reset its password.

### Database and free-plan notes

- The web service receives `DATABASE_URL` from the Blueprint's PostgreSQL reference, and Django uses it automatically. Migrations run during each build.
- Render's free PostgreSQL database expires after 30 days. Export or migrate important data before expiry. Free web services can spin down while idle and may take time to wake up.
- If you need to connect from a computer outside Render, use the database's **External Database URL** privately. The service-to-database connection should use the **Internal Database URL** provided by `DATABASE_URL`.
- Never commit database URLs, admin passwords, `SECRET_KEY`, or provider API keys. Configure secrets in Render's Environment page.

After deployment, open `/admin/` to enable and configure integrations. Keys from any earlier preview are not migrated. Public no-key feeds can operate when enabled; AI and paid API features require valid provider keys. For daily scheduled refresh and longer-term hosting, review the paid example Blueprint and its costs; use the same stable `SECRET_KEY` and database for the web and cron services.
### Source bundle

The initial GitHub upload contains `carrerlyst-source.zip` with the full editable frontend, backend, migrations and tests. Unzip it to access the source tree locally. The root build script extracts this bundle and runs the normal application build automatically on Render.

## Matching and updates

The matching score is an explainable relevance estimate, not a hiring probability. Role overlap, confirmed skill mentions, education and experience keyword evidence, level and preferences influence ranking. Hard mode/location/type mismatches are excluded by default; broader filters are optional. Remote geographic restrictions can still require manual confirmation. Job results are capped per provider, cached per query for one hour and shown with sources/freshness. Provider rates and availability constrain coverage; a job may close before the next refresh. Cached/unavailable source status is visible, and no fictitious listings substitute for a failed source. New job badges require a recent date supplied by the job source. Profile save and manual refresh are implemented; daily cron is available in the paid production configuration. No promise that every available job is covered.

## API endpoints

| Method | Endpoint |
|---|---|
| GET | /api/session/ |
| POST | /api/register/, /api/login/, /api/logout/ |
| GET/PUT | /api/profile/ |
| GET | /api/sources/, /api/jobs/?q=&mode=&broader=0&discoveries=0&page=1 |
| POST | /api/jobs/refresh/, /api/jobs/{id}/save/ |
| GET/POST | /api/resumes/ |
| GET/PUT/DELETE | /api/resumes/{id}/ |
| POST multipart | /api/resumes/{id}/revise/ (prompt, optional reference and reference_consent) |
| GET | /api/resumes/{id}/pdf/, /api/resumes/{id}/image/ |

## Validation and known limits

```bash
PYTHONPATH=backend python -m unittest discover -s tests -v
cd backend && python manage.py check && python manage.py test careers
cd ../frontend && npm run build
```

In the current workspace: seven service tests passed (matching, deduplication, provider adapter, query privacy, PDF pagination, image/PDF references and mocked AI revision), and Python source compilation passed. Two Django integration tests are provided; they, React compilation, real API calls and a Render deployment must still be validated in an environment with package access and credentials. The workspace could not install Django or npm dependencies due to restricted package registry access. No real provider credentials were embedded. The optional photo and AI prompt/ref features generate original layout variations using three controlled template families; the renderer does not generate arbitrary raster image resumes or pixel-identical copies of reference designs. A PNG export is derived from the designed PDF (first page), maintaining consistent readable text in the PDF. English/Latin text is best supported by the built-in PDF fonts. Use Classic ATS for parsing compatibility. This is a source rebuild, not a migration of existing users' data or API keys from the old site. The old live site remains unchanged. For production, add email verification/password reset, monitoring, backups, anti-abuse controls and load testing as needed.
