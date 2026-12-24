# apppricedb-mcp

**Version 1.1.0** (release tag `v1.1.0`). The running server reports this same version in its `initialize` reply, so a client can tell which build it talks to.

MCP server for [AppPriceDB](https://apppricedb.com/) — a dated price database for Shopify apps. Every figure comes from the vendor's own pricing page, with the date it was checked.

**Report:** [2026 Shopify App Pricing Report](https://apppricedb.com/report/2026-shopify-app-pricing/) — 32 apps, 62 billing rules, 114 answers (108 with checked dates).

**AI search visibility check:** 20 buyer-style questions put to Google Gemini, a one-page report showing what the AI says about your brand and competitors, and 3 fixes. [Order on Fiverr →](https://www.fiverr.com/apppricedb/run-an-ai-search-visibility-geo-and-aeo-audit-for-your-brand)

**Glama:** Listed on Glama: https://glama.ai/mcp/servers/liuq88450-del/apppricedb-mcp

## Tools

- `list_apps` — every app in the dataset, with its billing unit and check date
- `app_price` — published plans and prices for one app, plus the source URL and check date. Pass `conversations` (and optionally `lyro`) to price one monthly conversation volume where the vendor publishes a per-quota table; above the top published tier it returns `quote_required` instead of a figure.
- `billing_rules` — free-tier caps, overage rates, minimum spends, annual terms, seat counts

The server never estimates: if an app is not in the dataset, it says so and points to the vendor's page.

## Data

`https://apppricedb.com/data/*.json` — public JSON, no key, CORS enabled. Licence: CC BY 4.0. Credit "AppPriceDB (apppricedb.com), prices checked <date>".

## What is in 1.1.0

- `app_price` accepts `conversations` and `lyro` and returns the monthly price and the annual total for that volume, using the published per-quota table (Tidio today).
- A volume between published tiers is priced at the tier that covers it, and the reply says so; a volume above the top tier returns `quote_required` with no figure.
- Without `conversations` the reply is the same plan ranges as before.
- An app with no per-quota table refuses a volume lookup instead of estimating.

## Run

```
python3 server.py
```

No dependencies beyond the Python standard library.

## Claude Desktop / Codex / Cursor config

```json
{
  "mcpServers": {
    "apppricedb": {
      "command": "python3",
      "args": ["/path/to/server.py"]
    }
  }
}
```
