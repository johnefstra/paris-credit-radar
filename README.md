# Paris Credit Desk — Internship Radar

A small, self-contained dashboard for a Paris buy-side credit / high-yield / convertible internship search.

It collects public job postings, classifies each one against the search thesis, assigns a transparent tier, and writes a single `data.json` that the static dashboard reads. A GitHub Action refreshes the data every morning.

## What it does

- Pulls public postings from Fyntraq company pages, Eiffel's WordPress jobs API, the Kepler/Teamtailor RSS feed, OFI's careers page, and DNCA's careers page.
- Keeps a manual-check list for BpCE/Ostrum, CM-AM, Carmignac, LBP AM, Amundi and Muzinich, which are not reliably scrapable.
- Tests every offer against the investment-seat filter: contract, seat, lane, start date, language and conversion signal.
- Assigns a tier:
  - **Tier 1 — apply now:** investor seat, credit/HY/convertibles, April–September 2027, eligible stage.
  - **Tier 2 — strong fit:** investor seat in credit, but timing is January–March 2027 or not stated.
  - **Tier 3 — adjacent:** research pool, ESG/credit assistant, or credit-adjacent product role.
  - **Fallback:** operations, product, or non-credit.
  - **Not eligible:** CDI / full-time.
  - **Excluded:** sell-side research, private credit, CLO, real estate, infrastructure, private equity, special situations.
- Shows posting history (open and closed roles) so the next window can be predicted.
- Shows a source-health panel so a failed scrape is visible instead of silently dropping roles.
- Keeps a per-offer status (`to apply`, `applied`, `replied`, `interview`, `rejected`) in the browser's local storage. No account, no server, no tracking.

## Local use

```bat
cd C:\Users\sebas.LAPTOP\Paris_Finance_System\watch
python watch.py
start_server.bat
```

Then open `http://localhost:8000`.

`run_watch.bat` runs the collector without starting a server. `data.json` is rewritten each time.

## Online use

The repository is designed for GitHub Pages:

1. Push the folder to a GitHub repository.
2. In **Settings → Pages**, set **Source** to `Deploy from a branch`, branch `main`, folder `/ (root)`.
3. The `Update offers` Action runs daily at 05:17 UTC and commits `data.json` / `seen.json`.
4. Open `https://<owner>.github.io/<repo>/`.

The repository contains only public job-posting data. Do not commit a CV, cover letter, personal notes or contact list.

## Adding a source

Edit `sources.json`:

```json
{
  "slug": "firm-slug",
  "name": "Firm Name",
  "short": "Firm",
  "fyntraq": "https://fyntraq.io/companies/...",
  "route": "How to apply",
  "language": "English-working",
  "conversion": "B+",
  "notes": "Why this firm matters.",
  "windows": [
    { "label": "April 2027 start", "from": "2027-02-01", "to": "2027-04-30" }
  ]
}
```

Supported keys: `fyntraq`, `wp` (WordPress REST endpoint), `rss` (Teamtailor), `html` (OFI/DNCA parser), `manual` (link only).

## Notes and limits

- The score is a sorting device, not a prediction. The reasons attached to each row matter more than the number.
- LinkedIn, Welcome to the Jungle and JobTeaser block automated collection. The site links out and flags manual checks rather than scraping them.
- A source failure preserves the last known open offers and marks them `CACHED`; the health panel shows the error.
- The dashboard has no external dependencies. It works from GitHub Pages, a local Python server, or any static host.
