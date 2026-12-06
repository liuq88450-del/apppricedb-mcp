#!/usr/bin/env python3
"""AppPriceDB MCP server (stdio, no dependencies).

Tools:
  list_apps            -> every app we price, with billing unit and check date
  app_price            -> plans, prices, source and check date for one app
  billing_rules        -> billing rules (free tier, overage, minimums) for one app or all

Data: https://apppricedb.com/data/*.json (CC BY 4.0). Every figure carries the
vendor source URL and the date it was checked.
"""
import json, sys, time, urllib.request

VERSION = "1.1.0"   # keep in step with the README and the release tag
BASE = "https://apppricedb.com/data/"
CACHE_TTL = 600  # seconds; prices change rarely, but a long session should not hold a stale figure
_cache = {}

def log(msg):
    sys.stderr.write("[apppricedb-mcp] " + msg + "\n"); sys.stderr.flush()

def fetch(name):
    now = time.time()
    hit = _cache.get(name)
    if hit and now - hit[0] < CACHE_TTL:
        return hit[1]
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(BASE + name, timeout=15) as r:
                data = json.load(r)
            _cache[name] = (now, data)
            return data
        except Exception as e:
            last = e
            log(f"fetch {name} attempt {attempt+1} failed: {e}")
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"could not fetch {name}: {last}")

def apps():
    d = fetch("apps.json")
    if not isinstance(d, dict) or not isinstance(d.get("apps"), dict):
        raise RuntimeError("upstream apps.json has an unexpected shape")
    return d["apps"]

# --- volume lookup for apps whose prices live in a per-quota tier table ---
_TIERED = {"tidio": "tidio-tiers.json"}

def _tiers(slug):
    name = _TIERED.get(slug)
    if not name:
        return None
    d = fetch(name)
    if not isinstance(d, dict):
        return None
    return d

def _pick_line(t, line):
    key = "aiConversations" if line == "lyro" else "humanConversations"
    rows = t.get(key)
    return rows if isinstance(rows, list) else None

def _tier_for(rows, volume):
    """The published tier that covers this volume (Tidio sells a quota band, not a per-conversation rate)."""
    best = None
    for r in rows:
        q = r.get("quota")
        if isinstance(q, int) and q >= volume:
            if best is None or q < best["quota"]:
                best = r
    return best

def tool_list_apps(args):
    out = []
    for slug, a in sorted(apps().items()):
        out.append({"app": a.get("name", slug), "slug": slug,
                    "billing_unit": a.get("billing_unit"),
                    "checked": a.get("checked")})
    return out

def tool_app_price(args):
    q = (args.get("app") or "").strip().lower()
    if not q:
        raise ToolError("the 'app' argument is required")
    data = apps()
    exact = [(k, a) for k, a in data.items() if q in (k.lower(), str(a.get("name", "")).lower())]
    matches = exact or [(k, a) for k, a in data.items() if q in str(a.get("name", "")).lower()]
    if not matches:
        raise ToolError(f"app '{args.get('app')}' is not in the dataset. "
                        "Use list_apps to see covered apps; do not guess a price.")
    if len(matches) > 1:
        names = ", ".join(sorted(str(a.get("name", k)) for k, a in matches))
        raise ToolError(f"'{args.get('app')}' matches more than one app: {names}. Ask which one.")
    k, a = matches[0]
    plans = [p for p in a.get("plans", []) if isinstance(p, dict)]
    notes = [n for n in a.get("notes", []) if isinstance(n, str)]
    out = {"app": a.get("name", k), "slug": k, "billing_unit": a.get("billing_unit"),
           "plans": plans[:50], "plans_total": len(plans),
           "plans_truncated": len(plans) > 50, "notes": notes[:20],
           "source": a.get("source"), "checked": a.get("checked"),
           "license": "CC BY 4.0 - credit AppPriceDB with the check date"}
    if not out["source"] or not out["checked"]:
        out["data_incomplete"] = "this record is missing its source URL or check date; treat the figures as unverified"

    # optional: price one volume instead of returning the plan ranges
    raw_volume = args.get("conversations")
    if raw_volume is not None:
        if isinstance(raw_volume, str):
            try:
                raw_volume = int(raw_volume.strip())
            except ValueError:
                raise ToolError("'conversations' must be a whole number, e.g. 500")
        if not isinstance(raw_volume, int) or raw_volume <= 0:
            raise ToolError("'conversations' must be a positive whole number, e.g. 500")
        t = _tiers(k)
        if t is None:
            raise ToolError(f"no per-volume price table is published for '{out['app']}'. "
                            "Read the plan ranges above; do not estimate a single volume.")
        want = args.get("lyro")
        if want is not None and not isinstance(want, bool):
            raise ToolError("'lyro' must be true or false")
        lines = ["human", "lyro"] if want is None else (["lyro"] if want else ["human"])
        quotes = []
        for line in lines:
            rows = _pick_line(t, line)
            if not rows:
                raise ToolError(f"the '{line}' tier table is missing from published data")
            tier = _tier_for(rows, raw_volume)
            if tier is None:
                quotes.append({"line": "with Lyro AI" if line == "lyro" else "human only",
                               "conversations_requested": raw_volume,
                               "quote_required": True,
                               "note": "above the highest published tier of %d conversations; the vendor prices this by quote" % max(r["quota"] for r in rows)})
                continue
            monthly = tier["cents"] / 100
            quotes.append({"line": "with Lyro AI" if line == "lyro" else "human only",
                           "conversations_requested": raw_volume,
                           "published_tier": tier["quota"],
                           "monthly": monthly,
                           "annual_total": monthly * 10,
                           "annual_note": "annual billing is ten months for twelve" if monthly else "free tier, nothing to bill",
                           "monthly_formatted": "$%s" % format(int(monthly) if monthly == int(monthly) else monthly, ",")})
        out["volume_price"] = quotes
        out["volume_price_basis"] = "the published tier that covers the requested volume, not a per-conversation rate"
        out["volume_price_checked"] = t.get("extracted")
    return out

def tool_billing_rules(args):
    d = fetch("rules.json")
    rules = d.get("rules") if isinstance(d, dict) else None
    if not isinstance(rules, list):
        raise RuntimeError("upstream rules.json has an unexpected shape")
    rules = [r for r in rules if isinstance(r, dict)]
    app = (args.get("app") or "").strip().lower()
    if app:
        wanted = app
        rules = [r for r in rules if wanted in str(r.get("app", "")).lower()]
        names = sorted({str(r.get("app")) for r in rules})
        if len(names) > 1:
            raise ToolError(f"'{args.get('app')}' matches more than one app in the rules: {', '.join(names)}. Ask which one.")
    if not rules:
        raise ToolError(f"no billing rules recorded for '{args.get('app')}'; the dataset may not cover this app")
    total = len(rules)
    return {"rules": rules[:50], "total": total, "truncated": total > 50}

class ToolError(Exception):
    pass

TOOLS = [
    {"name": "list_apps", "description": "List every Shopify app in the AppPriceDB dataset with its billing unit and check date.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "app_price", "description": "Published plans and prices for one Shopify app, with the vendor source URL and check date. Never estimate: if the app is not in the dataset, say so.",
     "inputSchema": {"type": "object", "properties": {"app": {"type": "string", "description": "App name or slug, e.g. 'Recharge' or 'recharge'"}, "conversations": {"type": "integer", "description": "Optional: price one monthly conversation volume instead of the plan ranges, for apps with a published per-quota table (currently Tidio)"}, "lyro": {"type": "boolean", "description": "Optional with conversations: true for the With Lyro AI line, false for human only; omit to get both"}}, "required": ["app"]}},
    {"name": "billing_rules", "description": "Billing rules for Shopify apps: free-tier caps, overage rates, minimum spends, annual terms, seat counts.",
     "inputSchema": {"type": "object", "properties": {"app": {"type": "string", "description": "Optional app name filter"}}}},
]
HANDLERS = {"list_apps": tool_list_apps, "app_price": tool_app_price, "billing_rules": tool_billing_rules}

def reply(rid, result=None, error=None, code=-32603):
    msg = {"jsonrpc": "2.0", "id": rid}
    if error is not None: msg["error"] = {"code": code, "message": str(error)}
    else: msg["result"] = result
    sys.stdout.write(json.dumps(msg) + "\n"); sys.stdout.flush()

for line in sys.stdin:
    line = line.strip()
    if not line: continue
    try: req = json.loads(line)
    except Exception:
        reply(None, error="parse error", code=-32700); continue
    if not isinstance(req, dict) or "method" not in req:
        reply(req.get("id") if isinstance(req, dict) else None, error="invalid request", code=-32600); continue
    method, rid = req.get("method"), req.get("id")
    # JSON-RPC: a message without an id is a notification and must never get a response.
    if rid is None and method not in ("initialize",):
        if method != "notifications/initialized":
            log(f"ignoring notification {method}")
        continue
    # A notification sent with an id is malformed, but JSON-RPC still requires a response.
    if method == "notifications/initialized" and rid is not None:
        reply(rid, {})
        continue
    try:
        if method == "initialize":
            params = req.get("params") if isinstance(req.get("params"), dict) else {}
            asked = params.get("protocolVersion")
            # Only advertise a version we actually implement; never echo an unknown one back,
            # or both sides believe the handshake succeeded when the framing may differ.
            SUPPORTED = ("2024-11-05",)
            version = asked if asked in SUPPORTED else SUPPORTED[0]
            reply(rid, {"protocolVersion": version, "capabilities": {"tools": {}},
                        "serverInfo": {"name": "apppricedb", "version": VERSION}})
        elif method == "ping":
            reply(rid, {})
        elif method == "tools/list":
            reply(rid, {"tools": TOOLS})
        elif method == "tools/call":
            params = req.get("params") if isinstance(req.get("params"), dict) else {}
            name = params.get("name")
            args = params.get("arguments")
            if args is None: args = {}
            if not isinstance(args, dict): raise ToolError("tool arguments must be an object")
            if name not in HANDLERS:
                reply(rid, error=f"unknown tool {name}", code=-32601)
            else:
                try:
                    payload = {"content": [{"type": "text", "text": json.dumps(HANDLERS[name](args), ensure_ascii=False)}]}
                except ToolError as e:
                    payload = {"content": [{"type": "text", "text": str(e)}], "isError": True}
                reply(rid, payload)
        elif method == "notifications/initialized":
            continue
        elif rid is not None:
            reply(rid, error=f"unknown method {method}", code=-32601)
    except Exception as e:
        log(f"internal error on {method}: {e}")
        reply(rid, error="internal error; see server stderr", code=-32603)
