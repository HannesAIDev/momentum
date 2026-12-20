#!/usr/bin/env python3
"""Holt Tageskurse (1 Jahr) für alle Aktien und die vier Leitindizes von Yahoo Finance
und schreibt sie nach data.json. Läuft jeden Abend per GitHub Actions.
Die Aktienliste der App ergibt sich aus dieser Datei: hier ändern = App ändern."""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request

TICKERS = [
    "NVDA", "AMD", "AVGO", "TSLA", "META", "NFLX", "AMZN", "GOOGL", "ORCL", "CRM",
    "NOW", "PANW", "ANET", "CRWD", "LRCX", "AMAT", "KLAC", "SNPS", "CDNS", "MU",
    "UBER", "ISRG", "LLY", "GS", "MS", "ETN", "GE", "QCOM", "DECK", "WSM",
    "EME", "FIX", "TOL", "BLD", "ONTO", "MEDP", "NVT", "EXP", "LII", "FND",
    "OC", "ASML.AS", "ADYEN.AS", "PRX.AS", "RAND.AS", "IFX.DE", "RHM.DE", "ENR.DE", "DBK.DE", "CBK.DE",
    "ADS.DE", "SIE.DE", "SAP.DE", "AIR.PA", "SAF.PA", "DSY.PA", "MC.PA", "KER.PA", "NOVO-B.CO", "ERIC-B.ST",
    "ATCO-A.ST", "RR.L", "BA.L", "UCG.MI",
]
INDICES = ["^GSPC", "^NDX", "^GDAXI", "^STOXX"]
OUT = "data.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

def r4(x):
    return round(float(x), 4)

def parse(j):
    res = j["chart"]["result"][0]
    q, ts, meta = res["indicators"]["quote"][0], res["timestamp"], res["meta"]
    end = len(ts)
    reg = (meta.get("currentTradingPeriod") or {}).get("regular")
    if reg and time.time() < reg["end"] and ts[end - 1] >= reg["start"]:
        end -= 1                                   # laufenden Handelstag nicht verwenden
    c, h, l, v, d = [], [], [], [], []
    for i in range(end):
        if q["close"][i] is not None and q["high"][i] is not None and q["low"][i] is not None:
            c.append(r4(q["close"][i])); h.append(r4(q["high"][i])); l.append(r4(q["low"][i]))
            v.append(int(q["volume"][i] or 0)); d.append(ts[i])
    if len(c) < 60:
        return None
    return {"c": c[-260:], "h": h[-260:], "l": l[-260:], "v": v[-260:], "date": d[-1],
            "cur": meta.get("currency", ""), "exch": meta.get("exchangeName", ""),
            "name": meta.get("shortName", "")}

def get(sym):
    q = urllib.parse.quote(sym)
    for attempt in range(4):
        host = "query1" if attempt % 2 == 0 else "query2"
        url = "https://%s.finance.yahoo.com/v8/finance/chart/%s?range=1y&interval=1d" % (host, q)
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return parse(json.load(r))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(3 * (attempt + 1))          # z. B. 429: länger warten
        except Exception:
            time.sleep(3)
    return None

def main(fetch=get, pause=0.4):
    try:
        old = json.load(open(OUT, encoding="utf-8"))["symbols"]
    except Exception:
        old = {}
    symbols, failed = {}, []
    for sym in TICKERS + INDICES:
        d = fetch(sym)
        if d is None and sym in old:
            d = old[sym]                             # alten Stand behalten, wenn heute nichts kam
        if d is None:
            failed.append(sym)
        else:
            symbols[sym] = d
        time.sleep(pause)
    ok = len(symbols)
    total = len(TICKERS) + len(INDICES)
    print("geladen: %d / %d" % (ok, total))
    if failed:
        print("ohne Daten:", ", ".join(failed))
    missing_idx = [i for i in INDICES if i not in symbols]
    if ok < total * 0.5 or missing_idx:
        print("FEHLER: zu wenig Daten (Indizes fehlen: %s). data.json bleibt unverändert." % missing_idx)
        sys.exit(1)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"generated": int(time.time()), "symbols": symbols}, f, separators=(",", ":"))

if __name__ == "__main__":
    main()
