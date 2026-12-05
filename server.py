#!/usr/bin/env python3
"""AppPriceDB MCP server (stdio, no dependencies).

Tools:
  list_apps            -> every app we price, with billing unit and check date
  app_price            -> plans, prices, source and check date for one app
  billing_rules        -> billing rules (free tier, overage, minimums) for one app or all

Data: https://apppricedb.com/data/*.json (CC BY 4.0). Every figure carries the
vendor source URL and the date it was checked.
"""
import json, sys, urllib.request

BASE = "https://apppricedb.com/data/"
_cache = {}

def fetch(name):
    if name not in _cache:
        with urllib.request.urlopen(BASE + name, timeout=20) as r:
            _cache[name] = json.load(r)
    return _cache[name]

def apps():
    d = fetch("apps.json")
    return d.get("apps", d)

def tool_list_apps(args):
    out = []
    for slug, a in sorted(apps().items()):
        out.append({"app": a.get("name", slug), "slug": slug,
                    "billing_unit": a.get("billing_unit"),
                    "checked": a.get("checked")})
    return out

def tool_app_price(args):
    slug = (args.get("app") or "").strip().lower()
    data = apps()
    hit = None
    for k, a in data.items():
        if slug in (k.lower(), str(a.get("name", "")).lower()):
            hit = (k, a); break
    if not hit:
        # try partial match on name
        for k, a in data.items():
            if slug and slug in str(a.get("name", "")).lower():
                hit = (k, a); break
    if not hit:
        return {"error": f"app '{args.get('app')}' is not in the dataset",
                "hint": "Use list_apps to see covered apps. Do not guess a price."}
    k, a = hit
    return {"app": a.get("name", k), "slug": k, "billing_unit": a.get("billing_unit"),
            "plans": a.get("plans", []), "notes": a.get("notes", []),
            "source": a.get("source"), "checked": a.get("checked"),
            "license": "CC BY 4.0 - credit AppPriceDB with the check date"}

def tool_billing_rules(args):
    rules = fetch("rules.json").get("rules", [])
    app = (args.get("app") or "").strip().lower()
    if app:
        rules = [r for r in rules if app in str(r.get("app", "")).lower()]
    return rules[:50]

TOOLS = [
    {"name": "list_apps", "description": "List every Shopify app in the AppPriceDB dataset with its billing unit and check date.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "app_price", "description": "Published plans and prices for one Shopify app, with the vendor source URL and check date. Never estimate: if the app is not in the dataset, say so.",
     "inputSchema": {"type": "object", "properties": {"app": {"type": "string", "description": "App name or slug, e.g. 'Recharge' or 'recharge'"}}, "required": ["app"]}},
    {"name": "billing_rules", "description": "Billing rules for Shopify apps: free-tier caps, overage rates, minimum spends, annual terms, seat counts.",
     "inputSchema": {"type": "object", "properties": {"app": {"type": "string", "description": "Optional app name filter"}}}},
]
HANDLERS = {"list_apps": tool_list_apps, "app_price": tool_app_price, "billing_rules": tool_billing_rules}

def reply(rid, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": rid}
    if error is not None: msg["error"] = {"code": -32603, "message": str(error)}
    else: msg["result"] = result
    sys.stdout.write(json.dumps(msg) + "\n"); sys.stdout.flush()

for line in sys.stdin:
    line = line.strip()
    if not line: continue
    try: req = json.loads(line)
    except Exception: continue
    method, rid = req.get("method"), req.get("id")
    try:
        if method == "initialize":
            reply(rid, {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                        "serverInfo": {"name": "apppricedb", "version": "0.1.0"}})
        elif method == "tools/list":
            reply(rid, {"tools": TOOLS})
        elif method == "tools/call":
            name = req.get("params", {}).get("name")
            args = req.get("params", {}).get("arguments") or {}
            if name not in HANDLERS: reply(rid, error=f"unknown tool {name}")
            else: reply(rid, {"content": [{"type": "text", "text": json.dumps(HANDLERS[name](args), ensure_ascii=False)}]})
        elif method == "notifications/initialized":
            continue
        elif rid is not None:
            reply(rid, error=f"unknown method {method}")
    except Exception as e:
        reply(rid, error=str(e))
