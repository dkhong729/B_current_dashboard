# B Current Portfolio Intelligence

Internal Streamlit prototype for B Current portfolio financial intelligence.

## Architecture

```text
PRIVATE PORTFOLIO MODULE
Standardized CSV -> Validation -> Normalization -> SQLite -> Portfolio Dashboard

PUBLIC MARKET MODULE
TWSE / TPEx / MOPS -> Official Fetchers -> Normalize -> SQLite -> Change Detection -> Capital Market Radar
```

This application starts with an empty database. It creates the SQLite schema on first run, but it does not create portfolio companies, financial records, uploads, alerts, or sample data.

The portfolio ingestion flow expects an upstream process to produce a fixed-schema standardized CSV. This app does not parse PDFs, does not perform OCR, and does not require any AI API key.

The Capital Market Radar uses public official Taiwan capital-market sources only. It does not send private portfolio data to external endpoints and does not use AI scoring or summaries.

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
- Open Capital Market Radar for public Taiwan private-to-public market tracking.
- Refresh official TWSE / TPEx / MOPS data into SQLite.
- Review new public companies, listing applications, emerging-company registrations, and competitive auction events.
- Persist a local watchlist star and note by public company code.

## Database

SQLite is embedded and requires no Docker, PostgreSQL, MySQL, or external database server.

Runtime database:

```text
data/bcurrent.db
```

Runtime SQLite files and uploaded CSV files are ignored by git. A fresh clone will show zero companies, zero uploads, and zero financial metrics until the user creates a company and imports a CSV.

For production persistence, migrate the storage layer from SQLite to PostgreSQL while preserving the `db.py` data-access boundary.

Capital Market Radar adds these SQLite tables:

- `market_source_runs`
- `public_companies`
- `public_company_revenue`
- `ipo_applications`
- `emerging_registrations`
- `auction_events`
- `market_changes`
- `market_watchlist`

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

## Capital Market Radar

Open the `資本市場雷達` page from the `市場情報` section in the sidebar.

The page checks the latest successful public-market refresh. If the data is older than about 6 hours, it attempts a foreground refresh. Users can also click `立即更新`. Each source is refreshed independently; if one source fails, the app records the failure in `market_source_runs` and keeps the last successful data already stored in SQLite.

No fake capital-market companies are seeded. If a source is unavailable and no prior data exists, the relevant table shows an empty state.

### Official Source Inventory

| Feature | Official Institution | Official Dataset/Page | Retrieval Method | Refresh Logic |
| --- | --- | --- | --- | --- |
| IPO listing application | TWSE | 申請上市之本國公司 | Official OpenAPI JSON: `https://openapi.twse.com.tw/v1/company/applylistingLocal` | 6h foreground cache, manual refresh |
| Competitive auction | TWSE | 競價拍賣公告-投標日程表 | Official TWSE JSON page: `https://www.twse.com.tw/rwd/zh/announcement/auction?response=json` | 6h foreground cache, manual refresh |
| Public company basic data | MOPS / TWSE OpenAPI | 公開發行公司基本資料 | Official OpenAPI JSON: `https://openapi.twse.com.tw/v1/opendata/t187ap03_P` | 6h foreground cache, manual refresh |
| Public company monthly revenue | MOPS / TWSE OpenAPI | 公開發行公司每月營業收入彙總表 | Official OpenAPI JSON: `https://openapi.twse.com.tw/v1/opendata/t187ap05_P` | 6h foreground cache, manual refresh |
| TPEx listing application | TPEx | 申請上櫃公司 | Official OpenAPI JSON: `https://www.tpex.org.tw/openapi/v1/tpex_esb_applicant_companies` | 6h foreground cache, manual refresh |
| Emerging recommended dealers | TPEx | 興櫃推薦證券商與推薦之股票 | Official OpenAPI JSON: `https://www.tpex.org.tw/openapi/v1/tpex_esb_recommended_dealer` | 6h foreground cache, manual refresh |
| IPO information hub | TWSE / MOPS | IPO資訊揭露專區 | Official verification page: `https://mops.twse.com.tw/IPO/imformationhub.html` | Linked from Radar header |

### Change Detection

The refresh process uses stable keys and upserts records instead of creating duplicates:

- Public company: `company_code`
- IPO application: `market + company_code + application_date`
- Emerging registration: `company_code + registration_date`
- Auction: `security_code + auction_start_date`

The app records deterministic events in `market_changes`, including new public companies, new IPO applications, IPO stage changes, new emerging registrations, new auctions, auction status/result changes, listing-date updates, and revenue updates.

### Source Provenance

Every Radar table includes an official source link. The source status panel shows institution, dataset, last sync time, source date, record count, status, and error message when a source fails.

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
