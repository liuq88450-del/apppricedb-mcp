# apppricedb-mcp

MCP server for [AppPriceDB](https://apppricedb.com/) — a dated price database for Shopify apps. Every figure comes from the vendor's own pricing page, with the date it was checked.

## Tools

- `list_apps` — every app in the dataset, with its billing unit and check date
- `app_price` — published plans and prices for one app, plus the source URL and check date
- `billing_rules` — free-tier caps, overage rates, minimum spends, annual terms, seat counts

The server never estimates: if an app is not in the dataset, it says so and points to the vendor's page.

## Data

`https://apppricedb.com/data/*.json` — public JSON, no key, CORS enabled. Licence: CC BY 4.0. Credit "AppPriceDB (apppricedb.com), prices checked <date>".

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
