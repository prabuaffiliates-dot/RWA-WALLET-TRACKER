#!/usr/bin/env python3
"""RWA Whale Tracker: who holds tokenized real-world assets on Ethereum, and what moved.

Standard library only. Needs a free Blockscout API key in BLOCKSCOUT_API_KEY.
"""
import html, json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://api.blockscout.com/1/api/v2"      # 1 = Ethereum mainnet
ZERO = "0x0000000000000000000000000000000000000000"
WHALE_USD = 1_000_000      # a transfer this big is a "whale move"
WHALE_SHARE = 0.01         # used instead when a token has no price
LOOKBACK_DAYS = 7
TOP_N = 50                 # one page of holders
MAX_TRANSFER_PAGES = 10
ROOT = Path(__file__).parent

# symbol: (contract, category, fallback price in USD or None)
TOKENS = {
    "BUIDL": ("0x7712c34205737192402172409a8F7ccef8aA2AEc", "Treasuries", 1.0),
    "USYC":  ("0x136471a34f6ef19fE571EFFC1CA711fdb8E49f2b", "Treasuries", None),
    "USDY":  ("0x96F6eF951840721AdBF46Ac996b59E0235CB985C", "Treasuries", None),
    "OUSG":  ("0x1B19C19393e2d034D8Ff31ff34c81252FcBbee92", "Treasuries", None),
    "USTB":  ("0x43415eB6ff9DB7E26A15b704e7A3eDCe97d31C4e", "Treasuries", None),
    "PAXG":  ("0x45804880De22913dAFE09f4980848ECE6EcbAf78", "Gold", None),
    "XAUT":  ("0x68749665FF8D2d112Fa859AA293F07A622782F38", "Gold", None),
}

def get(path, params=None):
    params = dict(params or {}, apikey=os.environ.get("BLOCKSCOUT_API_KEY", ""))
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "rwa-whale-tracker"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                time.sleep(0.25)          # stay under 5 requests/second
                return json.load(r)
        except Exception as e:
            if attempt == 3:
                raise RuntimeError(f"{path} failed: {e}") from None
            time.sleep(2 ** attempt)

def who(a):
    a = a or {}
    return {"address": a.get("hash", ""), "name": a.get("name") or "",
            "contract": bool(a.get("is_contract"))}

def fetch_token(symbol, address, category, fallback, now):
    info = get(f"/tokens/{address}")
    # Guard against a wrong contract address (scam tokens copy names).
    if (info.get("symbol") or "").upper().replace("\u20ae", "T") != symbol:
        raise RuntimeError(f"expected {symbol}, contract reports {info.get('symbol')!r}")
    dec = int(info["decimals"])
    supply = int(info["total_supply"]) / 10**dec
    price = float(info["exchange_rate"]) if info.get("exchange_rate") else fallback

    holders = []
    for h in get(f"/tokens/{address}/holders").get("items", [])[:TOP_N]:
        bal = int(h["value"]) / 10**dec
        holders.append(dict(who(h["address"]), balance=bal,
                            share=bal / supply if supply else 0))

    cutoff = now - timedelta(days=LOOKBACK_DAYS)
    moves, params, complete = [], {}, False
    for _ in range(MAX_TRANSFER_PAGES):
        page = get(f"/tokens/{address}/transfers", params)
        for t in page.get("items", []):
            ts = datetime.fromisoformat(t["timestamp"].replace("Z", "+00:00"))
            if ts < cutoff:
                complete = True
                break
            amount = int(t["total"]["value"]) / 10**dec
            big = (amount * price >= WHALE_USD) if price else (supply and amount / supply >= WHALE_SHARE)
            if not big:
                continue
            src, dst = who(t["from"]), who(t["to"])
            kind = "Mint" if src["address"] == ZERO else "Redeem/burn" if dst["address"] == ZERO else "Transfer"
            moves.append({"time": ts.isoformat(), "kind": kind, "amount": amount,
                          "from": src, "to": dst,
                          "tx": t.get("transaction_hash") or t.get("tx_hash", "")})
        if complete or not page.get("next_page_params"):
            complete = True
            break
        params = page["next_page_params"]

    return {"symbol": symbol, "address": address, "category": category, "supply": supply,
            "price": price, "holders": holders, "moves": moves, "complete": complete}

def add_changes(tokens, previous):
    """Balance change for each top holder since the last snapshot."""
    old = {t["symbol"]: {h["address"]: h["balance"] for h in t["holders"]}
           for t in (previous or {}).get("tokens", [])}
    for t in tokens:
        before = old.get(t["symbol"])
        for h in t["holders"]:
            if before is None:
                h["change"] = None
            elif h["address"] in before:
                h["change"] = h["balance"] - before[h["address"]]
            else:
                h["change"] = "new"

def num(x):
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(x) >= div:
            return f"{x/div:,.2f}{suf}"
    return f"{x:,.2f}"

def usd(amount, price):
    return "$" + num(amount * price) if price else "n/a"

def link(a):
    if a["address"] == ZERO:
        return "Zero address"
    label = a["name"] or f"{a['address'][:6]}...{a['address'][-4:]}"
    tag = " <small>contract</small>" if a["contract"] else ""
    return f'<a href="https://etherscan.io/address/{html.escape(a["address"])}">{html.escape(label)}</a>{tag}'

def table(head, rows):
    if not rows:
        return "<p>Nothing in this window.</p>"
    th = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table><tr>{th}</tr>{body}</table></div>'

def render(snap, prev_time, errors):
    summary, sections = [], []
    for t in snap["tokens"]:
        p = t["price"]
        top10 = sum(h["share"] for h in t["holders"][:10])
        mints = sum(m["amount"] for m in t["moves"] if m["kind"] == "Mint")
        burns = sum(m["amount"] for m in t["moves"] if m["kind"] == "Redeem/burn")
        flag = "" if t["complete"] else " *"
        summary.append([f'<a href="#{t["symbol"]}">{t["symbol"]}</a>', t["category"],
                        usd(t["supply"], p), f"{top10:.1%}", f'{len(t["moves"])}{flag}',
                        usd(mints - burns, p) + flag])
        holders = []
        for i, h in enumerate(t["holders"][:20], 1):
            c = h["change"]
            change = "-" if c is None else "NEW" if c == "new" else ("+" if c > 0 else "") + num(c)
            holders.append([i, link(h), num(h["balance"]), usd(h["balance"], p), f'{h["share"]:.2%}', change])
        moves = [[m["time"][:16].replace("T", " "), m["kind"], usd(m["amount"], p), num(m["amount"]),
                  link(m["from"]), link(m["to"]),
                  f'<a href="https://etherscan.io/tx/{html.escape(m["tx"])}">view</a>']
                 for m in sorted(t["moves"], key=lambda m: -m["amount"])[:25]]
        sections.append(f'<h2 id="{t["symbol"]}">{t["symbol"]}</h2><h3>Top holders</h3>'
                        + table(["#", "Wallet", "Balance", "USD", "Share", "Change"], holders)
                        + "<h3>Largest moves</h3>"
                        + table(["Time (UTC)", "Type", "USD", "Tokens", "From", "To", "Tx"], moves))
    warn = "".join(f"<p><b>Skipped:</b> {html.escape(e)}</p>" for e in errors)
    since = f"Change column compares with {prev_time[:10]}." if prev_time else "Change column fills in from the second day."
    return f"""<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>RWA Whale Tracker</title>
<style>body{{font:15px system-ui,sans-serif;max-width:1000px;margin:auto;padding:16px;background:#0e1116;color:#e6e6e6}}
a{{color:#6cb6ff}}table{{border-collapse:collapse;width:100%}}td,th{{padding:6px 10px;border-bottom:1px solid #2b313b;text-align:left;white-space:nowrap}}
.scroll{{overflow-x:auto}}small{{color:#999}}</style>
<h1>RWA Whale Tracker</h1>
<p>Tokenized treasuries and gold on Ethereum. Updated {snap["time"][:16].replace("T", " ")} UTC.
Last {LOOKBACK_DAYS} days; whale move = ${WHALE_USD:,}+ (or {WHALE_SHARE:.0%} of supply if unpriced).</p>{warn}
{table(["Token", "Type", "Ethereum value", "Top 10 share", "Whale moves", "Net mint"], summary)}
<p><small>* partial: transfer history hit the page limit. Net mint counts only whale-sized mints and burns. {since}
A large wallet may be a custodian, exchange or contract holding funds for many people.</small></p>
{"".join(sections)}"""

def main():
    if not os.environ.get("BLOCKSCOUT_API_KEY"):
        sys.exit("Set BLOCKSCOUT_API_KEY (free key: https://dev.blockscout.com)")
    now = datetime.now(timezone.utc)
    tokens, errors = [], []
    for symbol, cfg in TOKENS.items():
        try:
            tokens.append(fetch_token(symbol, *cfg, now))
            print("ok  ", symbol)
        except Exception as e:
            errors.append(f"{symbol}: {e}")
            print("FAIL", errors[-1])
    if not tokens:
        sys.exit("No token loaded; keeping the old dashboard.")
    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    today = f"{now:%Y-%m-%d}"
    older = sorted(f for f in data.glob("*.json") if f.stem < today)
    previous = json.loads(older[-1].read_text()) if older else None
    add_changes(tokens, previous)
    snap = {"time": now.isoformat(), "tokens": tokens}
    (data / f"{today}.json").write_text(json.dumps(snap))
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "index.html").write_text(render(snap, previous and previous["time"], errors), encoding="utf-8")
    print("Wrote docs/index.html")

if __name__ == "__main__":
    main()
