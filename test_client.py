#!/usr/bin/env python3
"""End-to-end test: spawn server.py as an MCP stdio server and exercise every tool."""
import json, subprocess, sys

def send(p, msg):
    p.stdin.write(json.dumps(msg) + "\n"); p.stdin.flush()
def read(p):
    line = p.stdout.readline()
    if not line: raise RuntimeError("server closed stdout")
    return json.loads(line)

p = subprocess.Popen([sys.executable, "server.py"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
fails = []
def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name + ("  " + detail if detail else ""))
    if not cond: fails.append(name)

send(p, {"jsonrpc":"2.0","id":1,"method":"initialize"})
r = read(p); check("initialize", r.get("result",{}).get("serverInfo",{}).get("name")=="apppricedb")
check("server reports the README version 1.1.0", r.get("result",{}).get("serverInfo",{}).get("version")=="1.1.0", str(r.get("result",{}).get("serverInfo",{}).get("version")))

send(p, {"jsonrpc":"2.0","method":"notifications/initialized"})
send(p, {"jsonrpc":"2.0","id":2,"method":"tools/list"})
r = read(p); tools = {t["name"] for t in r["result"]["tools"]}
check("tools/list has 3 tools", tools == {"list_apps","app_price","billing_rules"}, str(sorted(tools)))
ti = next(t for t in r["result"]["tools"] if t["name"] == "app_price")
props = ti.get("inputSchema", {}).get("properties", {})
check("tools/list exposes conversations as integer", props.get("conversations", {}).get("type") == "integer", str(props.get("conversations")))
check("tools/list exposes lyro as boolean", props.get("lyro", {}).get("type") == "boolean", str(props.get("lyro")))

send(p, {"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"list_apps","arguments":{}}})
r = read(p); apps = json.loads(r["result"]["content"][0]["text"])
check("list_apps returns apps", isinstance(apps,list) and len(apps) >= 30, f"{len(apps)} apps")
check("list_apps rows carry check date", all(a.get("checked") for a in apps))

send(p, {"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"app_price","arguments":{"app":"Recharge"}}})
r = read(p); d = json.loads(r["result"]["content"][0]["text"])
check("app_price Recharge has plans", len(d.get("plans",[]))>=2, str([x["name"] for x in d.get("plans",[])]))
check("every plan has a price string", all(x.get("price") for x in d.get("plans",[])))
check("app_price carries source URL", str(d.get("source","")).startswith("https://"), d.get("source",""))
check("app_price carries check date", bool(d.get("checked")), d.get("checked",""))
send(p, {"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"app_price","arguments":{"app":"NotARealShopifyApp"}}})
r = read(p); res = r["result"]
check("unknown app is an error result, not a price", res.get("isError") is True and "not in the dataset" in res["content"][0]["text"], res["content"][0]["text"][:60])

send(p, {"jsonrpc":"2.0","id":8,"method":"tools/call","params":{"name":"app_price","arguments":{"app":"s"}}})
r = read(p); res = r["result"]
check("ambiguous name asks instead of guessing", res.get("isError") is True and "matches more than one app" in res["content"][0]["text"])

send(p, {"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"billing_rules","arguments":{"app":"Recharge"}}})
r = read(p); rules = json.loads(r["result"]["content"][0]["text"])
check("billing_rules returns rules", isinstance(rules,dict) and len(rules.get("rules",[]))>0, str(rules.get("total"))+" rules")
check("billing_rules reports truncation flag", "truncated" in rules)

send(p, {"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"nope","arguments":{}}})
r = read(p); check("unknown tool returns JSON-RPC error -32601", r.get("error",{}).get("code")==-32601)

p.stdin.write("this is not json\n"); p.stdin.flush()
r = read(p); check("parse error returns -32700", r.get("error",{}).get("code")==-32700)

send(p, {"jsonrpc":"2.0","method":"tools/call","params":{"name":"app_price","arguments":{"app":"Recharge"}}})
send(p, {"jsonrpc":"2.0","id":11,"method":"ping"})
r = read(p)
check("notification gets no response (next reply is the ping)", r.get("id")==11, str(r.get("id")))

send(p, {"jsonrpc":"2.0","id":12,"method":"notifications/initialized"})
r = read(p); check("initialized with an id still gets a response", r.get("id")==12 and r.get("result")=={}, str(r.get("id")))

send(p, {"jsonrpc":"2.0","id":10,"method":"initialize","params":{"protocolVersion":"1999-01-01"}})
r = read(p); check("unknown protocol version is not echoed back", r["result"]["protocolVersion"]=="2024-11-05", r["result"]["protocolVersion"])

send(p, {"jsonrpc":"2.0","id":9,"method":"ping"})
r = read(p); check("ping answers with empty result", r.get("id")==9 and r.get("result")=={})


# --- per-volume pricing (Tidio publishes a per-quota table) ---
def app_price(args):
    send(p, {"jsonrpc":"2.0","id":90,"method":"tools/call","params":{"name":"app_price","arguments":args}})
    return read(p)

r = app_price({"app":"tidio","conversations":500,"lyro":False})
d = json.loads(r["result"]["content"][0]["text"])
q = (d.get("volume_price") or [{}])[0]
check("500 conversations, human only is $109/mo", q.get("monthly") == 109.0, str(q.get("monthly")))
check("500 human annual total is $1,090", q.get("annual_total") == 1090.0, str(q.get("annual_total")))
check("500 human cites the published tier", q.get("published_tier") == 500, str(q.get("published_tier")))

r = app_price({"app":"tidio","conversations":500,"lyro":True})
d = json.loads(r["result"]["content"][0]["text"])
q = (d.get("volume_price") or [{}])[0]
check("500 conversations with Lyro AI is $350/mo", q.get("monthly") == 350.0, str(q.get("monthly")))
check("500 Lyro annual total is $3,500", q.get("annual_total") == 3500.0, str(q.get("annual_total")))

r = app_price({"app":"tidio","conversations":1500})
d = json.loads(r["result"]["content"][0]["text"])
qs = d.get("volume_price") or []
check("above the top tier asks for a quote", len(qs) == 2 and all(x.get("quote_required") for x in qs), str([x.get("quote_required") for x in qs]))
check("above the top tier returns no monthly figure", all(x.get("monthly") is None for x in qs))

r = app_price({"app":"tidio","conversations":120,"lyro":False})
d = json.loads(r["result"]["content"][0]["text"])
q = (d.get("volume_price") or [{}])[0]
check("a volume between tiers uses the covering tier", q.get("published_tier") == 200 and q.get("monthly") == 49.0, f"{q.get('published_tier')} / {q.get('monthly')}")

r = app_price({"app":"recharge","conversations":500})
check("an app without a tier table refuses to price a volume", r["result"].get("isError") is True and "no per-volume price table" in r["result"]["content"][0]["text"], r["result"]["content"][0]["text"][:60])

r = app_price({"app":"tidio"})
d = json.loads(r["result"]["content"][0]["text"])
check("without a volume the plan ranges are unchanged", d.get("plans_total") == 7 and "volume_price" not in d, str(d.get("plans_total")))

p.stdin.close(); p.wait(timeout=10)
print("\nRESULT:", "ALL PASS" if not fails else "FAILED: "+", ".join(fails))
sys.exit(1 if fails else 0)
