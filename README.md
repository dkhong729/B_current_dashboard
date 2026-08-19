# B Current Portfolio Intelligence

Internal Streamlit prototype for B Current portfolio financial intelligence.

## Architecture

```text
Standardized CSV -> Validation -> Normalization -> SQLite -> Portfolio Dashboard
```

This application starts with an empty database. It creates the SQLite schema on first run, but it does not create portfolio companies, financial records, uploads, alerts, or sample data.

The current ingestion flow expects an upstream process to produce a fixed-schema standardized CSV. This app does not parse PDFs, does not perform OCR, and does not require any AI API key.

## Run Locally

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open:

```text
http://localhost:8501
```

Entrypoint:

```text
app.py
```

Any non-empty username and password signs in for the local prototype.

## Current MVP

- Create portfolio companies.
- Upload a standardized financial CSV.
- Validate the schema, recognized quarter headers, and supported metrics.
- Preview quarterly and cumulative values before import.
- Import normalized financial metrics into SQLite.
- Review Portfolio Overview, Portfolio Directory, and Company Financial Dashboard.
- Switch between quarterly and cumulative history.
- Use Traditional Chinese or English UI.

## Database

SQLite is embedded and requires no Docker, PostgreSQL, MySQL, or external database server.

Runtime database:

```text
data/bcurrent.db
```

Runtime SQLite files and uploaded CSV files are ignored by git. A fresh clone will show zero companies, zero uploads, and zero financial metrics until the user creates a company and imports a CSV.

For production persistence, migrate the storage layer from SQLite to PostgreSQL while preserving the `db.py` data-access boundary.

## CSV Workflow

1. Open Upload Financial Data.
2. Choose an existing company or create a new company.
3. Upload a standardized `.csv`.
4. Validate the CSV schema and recognized quarters.
5. Preview quarterly and cumulative data.
6. Import into SQLite with UPSERT by `company_id`, `period`, `scope`, and `metric_code`.
7. Portfolio Overview and Company Dashboard refresh from SQLite immediately.

The importer stores both scopes:

- `quarterly`
- `cumulative`

Dashboard growth calculations use quarterly values by default.

## Streamlit Cloud Readiness

The app is ready to run on Streamlit Community Cloud as a source deployment:

1. Push this project repository to GitHub.
2. Open Streamlit Community Cloud.
3. Select repository `dkhong729/B_current_dashboard`.
4. Branch: `main`.
5. Entrypoint: `app.py`.
6. Deploy.

Streamlit Community Cloud local disk may reset across redeployments. Use PostgreSQL or another managed database before relying on production persistence.

## Git Hygiene

Do not commit:

- `.env`
- API keys
- OAuth credentials
- Streamlit secrets
- runtime SQLite databases
- uploaded or test financial CSV files
- temporary files
- real company financial data
