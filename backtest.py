#!/usr/bin/env python3
"""Backtest der Breakout-Regeln auf ~10 Jahren Tageskursen der 64 Aktien.
Gleiche Regeln wie die App. Ergebnis: backtest.md (lesbar) und backtest.json.
Start: GitHub -> Actions -> "Backtest" -> Run workflow."""
import json, math, sys, time
from bisect import bisect_right
import fetch_data as fd

KOSTEN = 0.002          # 0,2 % Roundtrip für Gebühren und Spread (Annahme)
MAX_TAGE = 10
BASIS = dict(vol=1.5, hold=10, tgt=2.0, exitR=True)

def load(sym):
    import urllib.request, urllib.parse
    q = urllib.parse.quote(sym)
    for attempt in range(4):
        host = "query1" if attempt % 2 == 0 else "query2"
        url = "https://%s.finance.yahoo.com/v8/finance/chart/%s?range=10y&interval=1d" % (host, q)
        req = urllib.request.Request(url, headers={"User-Agent": fd.UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                j = json.load(r)
            res = j["chart"]["result"][0]; qq = res["indicators"]["quote"][0]; ts = res["timestamp"]
            o, h, l, c, v, d = [], [], [], [], [], []
            for i in range(len(ts)):
                if None in (qq["open"][i], qq["high"][i], qq["low"][i], qq["close"][i]):
                    continue
                o.append(qq["open"][i]); h.append(qq["high"][i]); l.append(qq["low"][i])
                c.append(qq["close"][i]); v.append(qq["volume"][i] or 0); d.append(ts[i])
            m = res["meta"]
            if len(c) < 300:
                return None
            return dict(o=o, h=h, l=l, c=c, v=v, d=d, cur=m.get("currency", ""), exch=m.get("exchangeName", ""), name=m.get("shortName", ""))
        except Exception:
            time.sleep(3 * (attempt + 1))
    return None

def prefix(a):
    s = [0.0]
    for x in a: s.append(s[-1] + x)
    return s

def idx_of(t, exch):
    if t.endswith(".DE"): return "^GDAXI"
    if "." in t: return "^STOXX"
    return "^NDX" if exch in ("NMS", "NGM", "NCM") else "^GSPC"

def index_ok(d):
    """Index-Filter pro Handelstag: Schluss > SMA50 und SMA20 >= SMA20 vor 5 Tagen."""
    c = d["c"]; P = prefix(c); ok = {}
    for i in range(55, len(c)):
        s50 = (P[i+1]-P[i-49])/50; s20 = (P[i+1]-P[i-19])/20; s20b = (P[i-4]-P[i-24])/20
        ok[d["d"][i]] = c[i] > s50 and s20 >= s20b
    return sorted(ok), ok

def trades_for(t, d, iok, use_index=True, P=BASIS):
    o, h, l, c, v, ds = d["o"], d["h"], d["l"], d["c"], d["v"], d["d"]
    n = len(c); Pc = prefix(c); Pv = prefix(v)
    tr = [0.0] + [max(h[i]-l[i], abs(h[i]-c[i-1]), abs(l[i]-c[i-1])) for i in range(1, n)]
    Pt = prefix(tr)
    fx = 0.01 if d["cur"] == "GBp" else 1
    keys, okd = iok[idx_of(t, d["exch"])]
    def idx_good(ts):
        j = bisect_right(keys, ts) - 1
        return j >= 0 and okd[keys[j]]
    out = []; i = 220
    while i < n - 22:
        p = c[i]
        s50 = (Pc[i+1]-Pc[i-49])/50; s50b = (Pc[i-9]-Pc[i-59])/50
        s200 = (Pc[i+1]-Pc[i-199])/200; s200b = (Pc[i-19]-Pc[i-219])/200
        avgV = (Pv[i]-Pv[i-20])/20
        if avgV * p * fx < 20e6 or not (p > s50 and p > s200 and s50 > s50b and s200 >= s200b and p <= 1.2*s50):
            i += 1; continue
        R = max(c[i-40:i])
        if not (R*1.005 <= p <= R*1.03) or c[i-1] > R or v[i] < P['vol']*avgV:
            i += 1; continue
        if use_index and not idx_good(ds[i]):
            i += 1; continue
        atr = (Pt[i+1]-Pt[i-13])/14
        stop = R - 0.5*atr; risk = (p-stop)/p
        if not (0.025 <= risk <= 0.04):
            i += 1; continue
        target = p + P['tgt']*(p-stop); maxbuy = (target + 1.5*stop)/2.5
        e = i + 1
        op = o[e]
        if op > p*1.01: i += 1; continue
        if op <= maxbuy: fill = op
        elif l[e] <= maxbuy: fill = maxbuy
        else: i += 1; continue
        if fill <= stop: i += 1; continue
        # Haltephase
        exit_p = None; why = ""
        for k in range(P['hold']):
            j = e + k
            if j >= n: break
            if k > 0:
                if o[j] <= stop: exit_p, why = o[j], "Stop (Lücke)"; break
                if o[j] >= target: exit_p, why = o[j], "Ziel (Lücke)"; break
            if l[j] <= stop: exit_p, why = stop, "Stop"; break
            if h[j] >= target: exit_p, why = target, "Ziel"; break
            if P['exitR'] and c[j] < R: exit_p, why = c[j], "Schluss unter Widerstand"; break
            if not idx_good(ds[j]) and use_index: exit_p, why = c[j], "Index unter SMA50"; break
            if k == P['hold'] - 1: exit_p, why = c[j], "%d Tage" % P['hold']; break
        if exit_p is None:
            break
        ret = exit_p/fill - 1 - KOSTEN
        rr = ret / ((fill-stop)/fill)
        out.append(dict(t=t, date=ds[i], year=time.gmtime(ds[i]).tm_year, ret=ret, r=rr, days=k+1, why=why,
                        eu="." in t))
        i = j + 1
    return out

def wilson(w, n, z=1.96):
    if n == 0: return (0, 0)
    p = w/n; den = 1 + z*z/n
    cen = (p + z*z/(2*n))/den; hw = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/den
    return (cen-hw, cen+hw)

def stats(tr):
    n = len(tr)
    if n == 0: return None
    wins = [x for x in tr if x["ret"] > 0]; loss = [x for x in tr if x["ret"] <= 0]
    gw = sum(x["ret"] for x in wins); gl = -sum(x["ret"] for x in loss)
    streak = cur = 0
    for x in sorted(tr, key=lambda z: z["date"]):
        cur = cur+1 if x["ret"] <= 0 else 0; streak = max(streak, cur)
    lo, hi = wilson(len(wins), n)
    return dict(n=n, win=len(wins)/n, win_lo=lo, win_hi=hi,
                avg_win=gw/len(wins) if wins else 0, avg_loss=-gl/len(loss) if loss else 0,
                exp=sum(x["ret"] for x in tr)/n, exp_r=sum(x["r"] for x in tr)/n,
                pf=(gw/gl if gl else float("inf")), days=sum(x["days"] for x in tr)/n,
                worst=min(x["ret"] for x in tr), streak=streak)

def pct(x): return "%.1f %%" % (x*100)

def report(name, tr):
    s = stats(tr)
    if not s: return "### %s\nKeine Trades.\n" % name
    L = ["### %s" % name,
         "- Trades: **%d**  (Ø %.1f pro Jahr)" % (s["n"], s["n"]/max(1, len({x['year'] for x in tr}))),
         "- Trefferquote: **%s**  (95-%%-Bereich %s bis %s)" % (pct(s["win"]), pct(s["win_lo"]), pct(s["win_hi"])),
         "- Ø Gewinn %s · Ø Verlust %s · Ø pro Trade nach Kosten **%s** (%.2f R)" % (pct(s["avg_win"]), pct(s["avg_loss"]), pct(s["exp"]), s["exp_r"]),
         "- Profit-Faktor %.2f · Ø Haltedauer %.1f Tage · schlechtester Trade %s · längste Verlustserie %d" % (s["pf"], s["days"], pct(s["worst"]), s["streak"]),
         "", "| Ausstieg | Anzahl | Ø Ergebnis |", "|---|---|---|"]
    for w in sorted({x["why"] for x in tr}):
        g = [x for x in tr if x["why"] == w]
        L.append("| %s | %d | %s |" % (w, len(g), pct(sum(x["ret"] for x in g)/len(g))))
    L += ["", "| Jahr | Trades | Trefferquote | Ø pro Trade |", "|---|---|---|---|"]
    for y in sorted({x["year"] for x in tr}):
        g = [x for x in tr if x["year"] == y]
        L.append("| %d | %d | %s | %s |" % (y, len(g), pct(sum(1 for x in g if x["ret"] > 0)/len(g)), pct(sum(x["ret"] for x in g)/len(g))))
    for lab, flt in (("USA", lambda x: not x["eu"]), ("Europa", lambda x: x["eu"])):
        g = [x for x in tr if flt(x)]
        if g:
            L.append("")
            L.append("%s: %d Trades, Trefferquote %s, Ø %s" % (lab, len(g), pct(sum(1 for x in g if x["ret"] > 0)/len(g)), pct(sum(x["ret"] for x in g)/len(g))))
    return "\n".join(L) + "\n"

VARIANTEN = [
    ("Basis (Regeln wie in der App)", {}),
    ("Haltedauer 15 statt 10 Tage", dict(hold=15)),
    ("Volumen mind. 2,0x statt 1,5x", dict(vol=2.0)),
    ("Ziel 3x Risiko statt 2x", dict(tgt=3.0)),
    ("Ohne Ausstieg bei Schluss unter Widerstand", dict(exitR=False)),
]

def kurz(tr):
    s = stats(tr)
    if not s: return "| 0 | - | - | - |"
    return "| %d | %s | %s | %.2f |" % (s["n"], pct(s["win"]), pct(s["exp"]), s["pf"])

def varianten(data, iok, TICK):
    L = ["## Varianten im Vergleich", "",
         "Jede Variante wird in zwei Zeitraeumen gezeigt. Eine Aenderung ist nur glaubwuerdig, wenn sie in **beiden** Haelften besser ist als die Basis.", "",
         "| Variante | Zeitraum | Trades | Trefferquote | Ø pro Trade | Profit-Faktor |", "|---|---|---|---|---|---|"]
    for name, ch in VARIANTEN:
        P = dict(BASIS); P.update(ch); tr = []
        for t in TICK:
            if t in data: tr += trades_for(t, data[t], iok, True, P)
        for lab, f in (("gesamt", lambda x: True), ("bis 2021", lambda x: x["year"] <= 2021), ("ab 2022", lambda x: x["year"] >= 2022)):
            L.append("| %s | %s %s" % (name, lab, kurz([x for x in tr if f(x)])))
    return "\n".join(L) + "\n"

def main(fetch=load, pause=0.3, tickers=None):
    TICK = tickers if tickers is not None else fd.universe()
    data = {}
    for s in TICK + fd.INDICES:
        d = fetch(s)
        if d: data[s] = d
        else: print("ohne Daten:", s)
        time.sleep(pause)
    if any(i not in data for i in fd.INDICES) or len(data) < 30:
        print("FEHLER: zu wenig Daten"); sys.exit(1)
    iok = {i: index_ok(data[i]) for i in fd.INDICES}
    base, noidx = [], []
    for t in TICK:
        if t in data:
            base += trades_for(t, data[t], iok, True)
            noidx += trades_for(t, data[t], iok, False)
    years = sorted({time.gmtime(data[i]["d"][0]).tm_year for i in fd.INDICES})
    head = ["# Backtest Breakout-Scanner", "",
            "Aktien mit Daten: %d von %d · Zeitraum ca. %s bis heute · Kosten pro Trade angenommen: %.1f %%" % (
                len([t for t in TICK if t in data]), len(TICK), years[0], KOSTEN*100), "",
            "**Wichtige Einschränkungen**",
            "- Die Aktienliste wurde heute ausgewählt, also nachdem sich viele davon gut entwickelt haben (Survivorship-Bias). Das macht die Ergebnisse **zu optimistisch**.",
            "- Quartalszahlen sind nicht herausgefiltert. In der Praxis sollst du diese Trades auslassen.",
            "- Tageskerzen: Wenn Stop und Ziel am selben Tag erreicht werden, zählt der Stop (vorsichtig).",
            "- Jeder Trade wird einzeln gezählt, ohne Kapitalgrenze (mehrere Positionen gleichzeitig möglich).",
            "- Aktienuniversum: heutige Mitglieder von S&P 500, NASDAQ 100, DAX 40 und Euro Stoxx 50 wie in der App. Index-Filter wie in der App.", ""]
    md = "\n".join(head) + report("Regeln wie in der App", base) + "\n" + report("Zum Vergleich: ohne Index-Filter", noidx) + "\n" + varianten(data, iok, TICK)
    open("backtest.md", "w", encoding="utf-8").write(md)
    json.dump({"base": stats(base), "ohne_index": stats(noidx), "trades": base}, open("backtest.json", "w"), separators=(",", ":"))
    print(md)

if __name__ == "__main__":
    main()
