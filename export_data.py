#!/usr/bin/env python3
"""Exportiert ~10 Jahre Tageskurse aller Aktien (und der 4 Leitindizes) als Dateien zum Weiterarbeiten.
Erzeugt: kursdaten_usa.csv.gz, kursdaten_europa.csv.gz, symbole.csv
Spalten der Kursdateien: symbol,datum,open,high,low,close,volumen"""
import csv, gzip, time
from concurrent.futures import ThreadPoolExecutor
import fetch_data as fd
import backtest as bt

def fmt(x):
    t = "%.2f" % x if x >= 10 else "%.4f" % x   # Kurse ab 10 mit 2 Nachkommastellen, spart Platz
    return t.rstrip("0").rstrip(".")

def main(fetch=bt.load, tickers=None, pause=0.1, workers=4):
    tick = tickers if tickers is not None else fd.universe()
    names = list(tick) + fd.INDICES
    def one(s):
        time.sleep(pause)
        return s, fetch(s)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        got = [(s, d) for s, d in ex.map(one, names) if d]
    print("geladen: %d von %d (ohne Daten: %d)" % (len(got), len(names), len(names) - len(got)))
    if len(got) < 30:
        raise SystemExit("FEHLER: zu wenig Daten")
    us = gzip.open("kursdaten_usa.csv.gz", "wt", newline="", encoding="utf-8")
    eu = gzip.open("kursdaten_europa.csv.gz", "wt", newline="", encoding="utf-8")
    wu, we = csv.writer(us), csv.writer(eu)
    for w in (wu, we):
        w.writerow(["symbol", "datum", "open", "high", "low", "close", "volumen"])
    with open("symbole.csv", "w", newline="", encoding="utf-8") as f:
        ws = csv.writer(f)
        ws.writerow(["symbol", "name", "waehrung", "boerse", "leitindex", "region", "tage"])
        for s, d in sorted(got):
            eur = "." in s or s in ("^GDAXI", "^STOXX")
            w = we if eur else wu
            idx = "" if s.startswith("^") else fd_idx(s, d["exch"])
            ws.writerow([s, d.get("name", ""), d["cur"], d["exch"], idx, "Europa" if eur else "USA", len(d["c"])])
            for i in range(len(d["c"])):
                w.writerow([s, time.strftime("%Y-%m-%d", time.gmtime(d["d"][i])), fmt(d["o"][i]), fmt(d["h"][i]),
                            fmt(d["l"][i]), fmt(d["c"][i]), d["v"][i]])
    us.close(); eu.close()

def fd_idx(s, exch):
    return bt.idx_of(s, exch)

if __name__ == "__main__":
    main()
