"""
Scrape remote job listings from DailyRemote.com.

Uses crawl4ai with JsonCssExtractionStrategy for structured CSS-based extraction.
Exports results to Excel via pandas + openpyxl.

Usage:
    python tools/scrape_dailyremote.py --search "data" --country "Canada" --pages 12
    python tools/scrape_dailyremote.py --search "data" --country "Canada" --pages 1 --output .tmp/test.xlsx
"""

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

import pandas as pd
from crawl4ai import (
    AsyncWebCrawler,
    BrowserConfig,
    CacheMode,
    CrawlerRunConfig,
    JsonCssExtractionStrategy,
)

BASE_URL = "https://dailyremote.com"

EXTRACTION_SCHEMA = {
    "baseSelector": "article.card.js-card",
    "baseFields": [
        {"name": "job_id", "type": "attribute", "attribute": "data-id"},
    ],
    "fields": [
        {"name": "title", "selector": "h2.job-position a", "type": "text"},
        {"name": "url", "selector": "h2.job-position a", "type": "attribute", "attribute": "href"},
        {"name": "company_and_meta", "selector": "div.company-name.display-flex", "type": "text"},
        {"name": "location", "selector": "div.job-meta span.card-tag span", "type": "text"},
        {"name": "salary_raw", "selector": "div.job-meta", "type": "text"},
        {"name": "category", "selector": "span.job-category a", "type": "text"},
        {"name": "description", "selector": "div.ai-responsibilities", "type": "text"},
        {"name": "tags", "selector": "a.tags", "type": "list", "fields": [
            {"name": "tag", "type": "text"},
        ]},
    ],
}


def build_urls(search: str, country: str, pages: int) -> list[str]:
    """Build paginated search URLs."""
    urls = []
    for page in range(1, pages + 1):
        url = (
            f"{BASE_URL}/"
            f"?location_country={country}"
            f"&search={search}"
            f"&page={page}"
        )
        urls.append(url)
    return urls


def parse_company_and_meta(raw: str | None) -> dict:
    """Split 'Company · Full-Time · 2 days ago' into components."""
    result = {"company": None, "employment_type": None, "date_posted": None}
    if not raw:
        return result

    parts = [p.strip() for p in raw.split("·")]
    parts = [p for p in parts if p]  # drop empty

    employment_types = {
        "full-time", "full time", "part-time", "part time",
        "contract", "freelance", "internship", "temporary",
    }

    for part in parts:
        lower = part.lower().strip()
        if lower in employment_types:
            result["employment_type"] = part
        elif re.search(r"\d+\s*(day|hour|week|month|year|min)s?\s*ago|just\s*now|yesterday|today", lower):
            result["date_posted"] = part
        elif result["company"] is None:
            result["company"] = part

    return result


def parse_salary(raw: str | None) -> str | None:
    """Extract salary pattern like '$128K - $192K per year' from raw text."""
    if not raw:
        return None
    match = re.search(r"\$[\d,.]+[KkMm]?\s*[-–]\s*\$[\d,.]+[KkMm]?\s*(?:per\s+\w+)?", raw)
    if match:
        return match.group(0).strip()
    # Try single salary
    match = re.search(r"\$[\d,.]+[KkMm]?\s*(?:per\s+\w+)?", raw)
    if match:
        return match.group(0).strip()
    return None


def clean_emoji_field(text: str | None) -> str | None:
    """Strip common emoji prefixes from location/experience fields."""
    if not text:
        return None
    # Remove common emoji prefixes
    cleaned = re.sub(r"^[🌎🌍🌏⭐💵💼🏠📍\s]+", "", text).strip()
    return cleaned if cleaned else None


def clean_tags(tags_data) -> str | None:
    """Convert tags list-of-dicts to comma-separated string."""
    if not tags_data:
        return None
    if isinstance(tags_data, list):
        tag_names = [t.get("tag", "").strip() for t in tags_data if isinstance(t, dict)]
        tag_names = [t for t in tag_names if t]
        return ", ".join(tag_names) if tag_names else None
    # Fallback for plain text
    cleaned = re.sub(r"\s+", " ", str(tags_data)).strip()
    return cleaned if cleaned else None


def process_listings(raw_listings: list[dict]) -> list[dict]:
    """Post-process raw extracted listings into clean records."""
    processed = []
    seen_ids = set()

    for item in raw_listings:
        job_id = item.get("job_id")
        if job_id and job_id in seen_ids:
            continue
        if job_id:
            seen_ids.add(job_id)

        meta = parse_company_and_meta(item.get("company_and_meta"))

        url = item.get("url", "")
        if url and not url.startswith("http"):
            url = BASE_URL + url

        record = {
            "job_id": job_id,
            "title": item.get("title"),
            "company": meta["company"],
            "employment_type": meta["employment_type"],
            "date_posted": meta["date_posted"],
            "location": clean_emoji_field(item.get("location")),
            "salary": parse_salary(item.get("salary_raw")),
            "category": clean_emoji_field(item.get("category")),
            "description": (item.get("description") or "").strip() or None,
            "tags": clean_tags(item.get("tags")),
            "url": url,
        }
        processed.append(record)

    return processed


async def scrape(search: str, country: str, pages: int, output: str) -> None:
    """Run the scraper."""
    urls = build_urls(search, country, pages)
    print(f"Scraping {len(urls)} page(s) from DailyRemote.com...")
    print(f"  Search: {search} | Country: {country}")

    extraction_strategy = JsonCssExtractionStrategy(EXTRACTION_SCHEMA)

    config = CrawlerRunConfig(
        extraction_strategy=extraction_strategy,
        cache_mode=CacheMode.BYPASS,
        mean_delay=1.5,
        max_range=0.5,
    )

    browser_config = BrowserConfig(headless=True)

    all_listings = []
    async with AsyncWebCrawler(config=browser_config) as crawler:
        results = await crawler.arun_many(urls=urls, config=config)

        for i, result in enumerate(results):
            if result.success:
                extracted = json.loads(result.extracted_content) if result.extracted_content else []
                print(f"  Page {i + 1}: {len(extracted)} listings")
                all_listings.extend(extracted)
            else:
                print(f"  Page {i + 1}: FAILED - {result.error_message}")

    print(f"\nTotal raw listings: {len(all_listings)}")

    processed = process_listings(all_listings)
    print(f"Total unique listings: {len(processed)}")

    if not processed:
        print("No listings found. Exiting without creating output file.")
        sys.exit(1)

    df = pd.DataFrame(processed)
    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(output_path, index=False, engine="openpyxl")
    print(f"\nExported to: {output_path}")
    print(f"Columns: {list(df.columns)}")


def main():
    parser = argparse.ArgumentParser(description="Scrape DailyRemote.com job listings")
    parser.add_argument("--search", required=True, help="Search keyword (e.g., 'data')")
    parser.add_argument("--country", required=True, help="Country filter (e.g., 'Canada')")
    parser.add_argument("--pages", type=int, default=1, help="Number of pages to scrape (default: 1)")
    parser.add_argument("--output", default=".tmp/dailyremote_jobs.xlsx", help="Output Excel file path")
    args = parser.parse_args()

    asyncio.run(scrape(args.search, args.country, args.pages, args.output))


if __name__ == "__main__":
    main()
