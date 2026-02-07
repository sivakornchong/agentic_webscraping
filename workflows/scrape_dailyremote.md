# Workflow: Scrape DailyRemote.com Job Listings

## Objective
Scrape remote job listings from DailyRemote.com based on search keyword and country filter, then export structured results to Excel.

## Tool
`tools/scrape_dailyremote.py`

## Required Inputs
| Input | Flag | Example | Required |
|-------|------|---------|----------|
| Search keyword | `--search` | `"data"` | Yes |
| Country | `--country` | `"Canada"` | Yes |
| Number of pages | `--pages` | `12` | No (default: 1) |
| Output file path | `--output` | `.tmp/dailyremote_jobs.xlsx` | No (default: `.tmp/dailyremote_jobs.xlsx`) |

## Usage
```bash
# Single page test
python tools/scrape_dailyremote.py --search "data" --country "Canada" --pages 1

# Full scrape
python tools/scrape_dailyremote.py --search "data" --country "Canada" --pages 12

# Custom output path
python tools/scrape_dailyremote.py --search "data" --country "Canada" --pages 12 --output .tmp/canada_data_jobs.xlsx
```

## Expected Output
Excel file with columns:
- **job_id** — DailyRemote internal ID
- **title** — Job position title
- **company** — Company name (may be blank for anonymous listings)
- **employment_type** — Full-Time, Part-Time, Contract, etc.
- **date_posted** — Relative posting date (e.g., "2 days ago")
- **location** — Location/region info
- **salary** — Salary range if listed (e.g., "$128K - $192K per year")
- **category** — Job category tag
- **description** — AI-generated responsibilities summary (if present)
- **tags** — Skill/technology tags
- **url** — Full URL to the job listing

## How It Works
1. Builds paginated URLs using query string parameters (`?location_country=X&search=Y&page=N`)
2. Uses crawl4ai's `AsyncWebCrawler` with `JsonCssExtractionStrategy` to extract structured data from server-rendered HTML
3. Fetches all pages via `arun_many()` with ~1-2 second delays between requests
4. Post-processes raw fields: splits company/meta, extracts salary via regex, strips emoji prefixes, deduplicates by job_id
5. Exports to Excel via pandas + openpyxl

## Edge Cases & Notes
- **Duplicate listings**: Jobs that appear on multiple pages are deduplicated by `job_id`
- **Missing fields**: Company, salary, description, and tags are all optional — blank cells are expected
- **Company/meta parsing**: The company name, employment type, and date posted are packed into a single `div.company-name` element separated by `·` characters. The parser splits on `·` and classifies each segment
- **Salary extraction**: Salary info is embedded in a larger text block with emoji prefixes. Regex extracts patterns like `$128K - $192K per year`
- **Rate limiting**: Built-in 1-2 second delay between requests. If you get blocked or rate-limited, increase `mean_delay` in the script
- **Page count**: Check the site manually to determine how many pages exist before scraping. Requesting pages beyond the last page returns empty results (no error)

## Dependencies
- Python packages: `crawl4ai` (0.8.0+), `pandas`, `openpyxl`
- crawl4ai requires a Chromium browser (installed via `crawl4ai-setup`)
