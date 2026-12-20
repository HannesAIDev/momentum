#!/usr/bin/env python3
"""Holt Tageskurse (2 Jahre) für alle Aktien aus S&P 500, NASDAQ 100, DAX 40, Euro Stoxx 50
sowie STOXX Europe 600 und die vier Leitindizes von Yahoo Finance und schreibt sie nach data.json.
Läuft jeden Abend per GitHub Actions.
data.json enthält nur Aktien, die Umsatz und Trend erfüllen (sonst wäre die Datei zu groß);
"checked" ist die Zahl aller geprüften Aktien."""
import html.parser, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

# Europa: DAX 40 + Euro Stoxx 50 (Yahoo-Kürzel). Nicht mehr erreichbare Kürzel werden übersprungen.
EUROPE = """
ADS.DE AIR.DE ALV.DE BAS.DE BAYN.DE BEI.DE BMW.DE BNR.DE CBK.DE CON.DE DTG.DE DBK.DE DB1.DE DHL.DE
DTE.DE EOAN.DE ENR.DE FRE.DE FME.DE HNR1.DE HEI.DE HEN3.DE IFX.DE MBG.DE MRK.DE MTX.DE MUV2.DE
P911.DE PAH3.DE QIA.DE RHM.DE RWE.DE SAP.DE SRT3.DE SIE.DE SHL.DE SY1.DE VOW3.DE VNA.DE ZAL.DE
ASML.AS ADYEN.AS INGA.AS PRX.AS AD.AS HEIA.AS UNA.AS
AI.PA BNP.PA CS.PA DG.PA EL.PA ENGI.PA KER.PA OR.PA MC.PA RMS.PA SAF.PA SAN.PA SU.PA TTE.PA DSY.PA SGO.PA BN.PA RI.PA
BBVA.MC SAN.MC IBE.MC ITX.MC AMS.MC
ENEL.MI ENI.MI ISP.MI UCG.MI RACE.MI
NDA-FI.HE KNEBV.HE ABI.BR
""".split()
INDICES = ["^GSPC"]
OUT, UNI, EMAP, MOM = "data.json", "universe.json", "europe_map.json", "momentum.json"
NMOM = 20                                         # Zahl der Momentum-Aktien
STOXX_PDF = "https://www.stoxx.com/document/Bookmarks/CurrentComponents/SXXP.pdf"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
WIKI = {"S&P 500": ("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", 450),
        "NASDAQ 100": ("https://en.wikipedia.org/wiki/Nasdaq-100", 80)}

class Constituents(html.parser.HTMLParser):
    """Liest von jeder Tabelle der Seite die erste Spalte (egal wie die Tabelle heißt)."""
    def __init__(self):
        super().__init__(); self.tables = []; self.cur = None; self.col = -1; self.cell = None
    def handle_starttag(self, tag, attrs):
        if tag == "table": self.cur = []
        elif self.cur is None: return
        elif tag == "tr": self.col = -1
        elif tag in ("td", "th"):
            self.col += 1; self.cell = [] if self.col == 0 else None
    def handle_endtag(self, tag):
        if self.cur is None: return
        if tag == "table":
            self.tables.append(self.cur); self.cur = None
        elif tag in ("td", "th") and self.cell is not None:
            self.cur.append("".join(self.cell).strip()); self.cell = None
    def handle_data(self, data):
        if self.cur is not None and self.cell is not None: self.cell.append(data)

WIKI_UA = "breakout-scanner/1.0 (https://github.com/HannesAIDev/breakout; private use)"

def wiki_html(page):
    """Seite als HTML holen, drei Wege nacheinander. Gibt (html, fehlerliste) zurück."""
    urls = ["https://en.wikipedia.org/wiki/" + page,
            "https://en.wikipedia.org/api/rest_v1/page/html/" + page,
            "https://en.wikipedia.org/w/api.php?action=parse&format=json&formatversion=2&prop=text&page=" + page]
    errs = []
    for k, u in enumerate(urls):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": WIKI_UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode("utf-8", "replace")
            if k == 2: body = json.loads(body)["parse"]["text"]
            return body, errs
        except Exception as e:
            errs.append("%s: %s" % (u.split("/")[2] + u[u.index("/", 8):][:30], e))
    return None, errs

def wiki_list(url, minimum):
    page = url.rsplit("/", 1)[1]
    body, errs = wiki_html(page)
    if body is None:
        raise ValueError("Seite nicht ladbar (%s)" % " | ".join(errs))
    p = Constituents(); p.feed(body)
    best = []
    for t in p.tables:
        if t and t[0].strip().lower() in ("symbol", "ticker", "ticker symbol"):
            if len(t) > len(best): best = t
    out = []
    for x in best[1:]:
        x = x.split()[0].replace(".", "-") if x.split() else ""
        if x and x.replace("-", "").isalnum():
            out.append(x)
    if len(out) < minimum:
        raise ValueError("Tabelle nicht gefunden oder zu klein (%d Einträge, %d Tabellen)" % (len(out), len(p.tables)))
    return out

US_FALLBACK = ['AAPL', 'MSFT', 'NVDA', 'AVGO', 'ORCL', 'CRM', 'ADBE', 'AMD', 'CSCO', 'ACN', 'IBM', 'INTU', 'NOW', 'QCOM', 'TXN', 'AMAT', 'MU', 'LRCX', 'KLAC', 'ADI', 'PANW', 'SNPS', 'CDNS', 'CRWD', 'ANET', 'INTC', 'APH', 'MSI', 'ROP', 'FTNT', 'ADSK', 'PLTR', 'DELL', 'HPQ', 'HPE', 'NTAP', 'STX', 'WDC', 'KEYS', 'TEL', 'GLW', 'FFIV', 'TYL', 'TDY', 'CDW', 'GDDY', 'FICO', 'SMCI', 'MPWR', 'ON', 'NXPI', 'MCHP', 'TER', 'ZBRA', 'TRMB', 'JBL', 'EPAM', 'GEN', 'AKAM', 'VRSN', 'IT', 'GRMN', 'ENPH', 'FSLR', 'APP', 'DDOG', 'ZS', 'WDAY', 'TEAM', 'MRVL', 'ARM', 'MSTR', 'SHOP', 'TTD', 'PAYX', 'CTSH', 'CPRT', 'GOOGL', 'GOOG', 'META', 'NFLX', 'DIS', 'CMCSA', 'T', 'VZ', 'TMUS', 'CHTR', 'EA', 'TTWO', 'WBD', 'PSKY', 'FOXA', 'FOX', 'NWSA', 'OMC', 'LYV', 'MTCH', 'AMZN', 'TSLA', 'HD', 'MCD', 'NKE', 'LOW', 'SBUX', 'BKNG', 'TJX', 'ORLY', 'AZO', 'ROST', 'MAR', 'HLT', 'CMG', 'YUM', 'DHI', 'LEN', 'NVR', 'PHM', 'GM', 'F', 'ABNB', 'EBAY', 'EXPE', 'LVS', 'WYNN', 'MGM', 'CZR', 'RCL', 'CCL', 'NCLH', 'ULTA', 'BBY', 'TSCO', 'POOL', 'DPZ', 'DRI', 'LKQ', 'GPC', 'KMX', 'APTV', 'BWA', 'HAS', 'TPR', 'RL', 'DECK', 'LULU', 'WSM', 'TOL', 'BLDR', 'UBER', 'DASH', 'MELI', 'PDD', 'WMT', 'PG', 'KO', 'PEP', 'COST', 'PM', 'MO', 'MDLZ', 'CL', 'KMB', 'GIS', 'SYY', 'KR', 'STZ', 'KDP', 'HSY', 'MKC', 'CAG', 'CPB', 'HRL', 'SJM', 'TSN', 'KHC', 'CHD', 'CLX', 'EL', 'TAP', 'BF-B', 'ADM', 'BG', 'TGT', 'DG', 'DLTR', 'KVUE', 'LW', 'MNST', 'CCEP', 'LLY', 'UNH', 'JNJ', 'ABBV', 'MRK', 'TMO', 'ABT', 'DHR', 'AMGN', 'PFE', 'ISRG', 'ELV', 'SYK', 'BSX', 'VRTX', 'REGN', 'MDT', 'CI', 'GILD', 'CVS', 'BMY', 'ZTS', 'HCA', 'MCK', 'COR', 'CAH', 'IDXX', 'EW', 'A', 'RMD', 'IQV', 'DXCM', 'GEHC', 'BIIB', 'MTD', 'WAT', 'STE', 'LH', 'DGX', 'ZBH', 'BAX', 'BDX', 'HOLX', 'PODD', 'ALGN', 'COO', 'WST', 'MOH', 'CNC', 'HUM', 'VTRS', 'INCY', 'TECH', 'CRL', 'RVTY', 'MRNA', 'HSIC', 'DVA', 'UHS', 'SOLV', 'MEDP', 'AZN', 'BRK-B', 'JPM', 'V', 'MA', 'BAC', 'WFC', 'GS', 'MS', 'AXP', 'C', 'SCHW', 'BLK', 'SPGI', 'MCO', 'CME', 'ICE', 'PGR', 'CB', 'MMC', 'AON', 'TRV', 'AIG', 'MET', 'PRU', 'ALL', 'AFL', 'HIG', 'USB', 'PNC', 'TFC', 'COF', 'BK', 'STT', 'NTRS', 'FITB', 'HBAN', 'RF', 'KEY', 'CFG', 'MTB', 'SYF', 'PYPL', 'FI', 'FISV', 'FIS', 'GPN', 'CPAY', 'NDAQ', 'CBOE', 'MSCI', 'TROW', 'BEN', 'IVZ', 'AMP', 'RJF', 'L', 'CINF', 'WRB', 'ACGL', 'AJG', 'BRO', 'WTW', 'EG', 'ERIE', 'GL', 'AIZ', 'PFG', 'FDS', 'COIN', 'HOOD', 'IBKR', 'APO', 'KKR', 'BX', 'XYZ', 'GE', 'CAT', 'RTX', 'HON', 'UNP', 'BA', 'DE', 'LMT', 'UPS', 'ETN', 'ADP', 'GD', 'NOC', 'ITW', 'EMR', 'MMM', 'PH', 'CTAS', 'TT', 'WM', 'RSG', 'CSX', 'NSC', 'FDX', 'JCI', 'CARR', 'OTIS', 'PCAR', 'CMI', 'PWR', 'URI', 'VRSK', 'FAST', 'ODFL', 'DAL', 'UAL', 'LUV', 'GWW', 'AME', 'ROK', 'XYL', 'DOV', 'FTV', 'IR', 'WAB', 'HWM', 'TDG', 'AXON', 'LHX', 'TXT', 'HII', 'LDOS', 'J', 'PNR', 'SWK', 'SNA', 'CHRW', 'EXPD', 'JBHT', 'NDSN', 'IEX', 'MAS', 'ALLE', 'AOS', 'LII', 'GEV', 'VLTO', 'EME', 'FIX', 'ONTO', 'NVT', 'EXP', 'FND', 'OC', 'BLD', 'XOM', 'CVX', 'COP', 'EOG', 'SLB', 'OXY', 'PSX', 'MPC', 'VLO', 'WMB', 'KMI', 'OKE', 'HAL', 'BKR', 'FANG', 'DVN', 'CTRA', 'EQT', 'APA', 'TRGP', 'EXE', 'TPL', 'LIN', 'SHW', 'ECL', 'APD', 'FCX', 'NEM', 'DD', 'DOW', 'CTVA', 'NUE', 'VMC', 'MLM', 'PPG', 'IFF', 'LYB', 'ALB', 'MOS', 'CF', 'STLD', 'PKG', 'IP', 'AMCR', 'BALL', 'AVY', 'SW', 'NEE', 'SO', 'DUK', 'CEG', 'SRE', 'AEP', 'D', 'EXC', 'XEL', 'ED', 'PEG', 'WEC', 'EIX', 'ETR', 'DTE', 'PPL', 'AEE', 'CMS', 'CNP', 'FE', 'ATO', 'NI', 'LNT', 'EVRG', 'PNW', 'NRG', 'VST', 'AWK', 'PLD', 'AMT', 'EQIX', 'WELL', 'SPG', 'PSA', 'O', 'DLR', 'CCI', 'VICI', 'CBRE', 'CSGP', 'AVB', 'EQR', 'EXR', 'IRM', 'SBAC', 'INVH', 'MAA', 'ESS', 'UDR', 'KIM', 'REG', 'HST', 'CPT', 'FRT', 'BXP', 'ARE', 'VTR', 'DOC', 'WY']

ALT_CSV = {"S&P 500": "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"}

def csv_list(url, minimum):
    import csv, io
    req = urllib.request.Request(url, headers={"User-Agent": WIKI_UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = list(csv.DictReader(io.StringIO(r.read().decode("utf-8", "replace"))))
    out = [x["Symbol"].strip().replace(".", "-") for x in rows if x.get("Symbol", "").strip()]
    if len(out) < minimum:
        raise ValueError("CSV zu klein (%d)" % len(out))
    return out

def universe():
    """US-Listen von Wikipedia (aktuell), bei Fehler letzter Stand aus universe.json."""
    us, notes = [], []
    for name, (url, mn) in WIKI.items():
        try:
            l = wiki_list(url, mn); us += l; notes.append("%s: %d" % (name, len(l)))
        except Exception as e:
            err = str(e)
            if name in ALT_CSV:
                try:
                    l = csv_list(ALT_CSV[name], mn); us += l
                    notes.append("%s: %d (Ersatzquelle, Wikipedia: %s)" % (name, len(l), err[:150])); continue
                except Exception as e2:
                    err += " | Ersatzquelle: %s" % e2
            notes.append("%s: FEHLER %s" % (name, err))
    ok = all("FEHLER" not in n for n in notes)
    if ok:
        us = list(dict.fromkeys(us))
        json.dump(us, open(UNI, "w"))
    else:
        try:
            cached = json.load(open(UNI)); notes.append("gespeicherte Liste (%d)" % len(cached))
        except Exception:
            cached = []
        if len(us) < 400:                          # Quellen unvollständig: Zwischenspeicher + feste Liste ergänzen
            us = us + cached + (list(US_FALLBACK) if len(set(us + cached)) < 400 else [])
            if len(set(us)) >= 400 and not cached:
                notes.append("feste US-Liste im Programm (%d)" % len(US_FALLBACK))
        us = list(dict.fromkeys(us))
    print("Listen:", "; ".join(notes))
    return list(dict.fromkeys(us))

# ---- STOXX Europe 600: offizielle Bestandsliste (PDF, nur Firmennamen) -> Yahoo-Kürzel ----
COUNTRY = {"Switzerland": ".SW", "Netherlands": ".AS", "Denmark": ".CO", "Spain": ".MC", "France": ".PA",
           "Germany": ".DE", "Great Britain": ".L", "Italy": ".MI", "Sweden": ".ST", "Norway": ".OL",
           "Belgium": ".BR", "Finland": ".HE", "Ireland": ".IR", "Austria": ".VI", "Portugal": ".LS",
           "Luxembourg": ".PA", "Poland": ".WA", "Greece": ".AT"}
SECTOR = ["Food, Beverage & Tobacco", "Technology", "Health Care", "Financial Services", "Banks",
          "Industrial Goods & Services", "Insurance", "Utilities", "Consumer Products & Services", "Energy",
          "Chemicals", "Basic Resources", "Construction & Materials", "Telecommunications",
          "Personal Care, Drug & Grocery Stores", "Retail", "Travel & Leisure", "Media", "Real Estate",
          "Automobiles & Parts"]

def parse_components(text):
    """Zeilen wie 'ATLAS COPCO A Industrial Goods & Services Sweden 0.35' -> (Name, Land)."""
    import re
    out = []
    for line in text.splitlines():
        m = re.match(r"^(.*\S)\s+(\d+\.\d+)\s*$", line.strip())
        if not m: continue
        rest = m.group(1)
        land = next((c for c in sorted(COUNTRY, key=len, reverse=True) if rest.endswith(" " + c)), None)
        if not land: continue
        rest = rest[: -len(land)].rstrip()
        sec = next((x for x in sorted(SECTOR, key=len, reverse=True) if rest.endswith(" " + x)), None)
        if not sec: continue
        name = rest[: -len(sec)].strip()
        if name: out.append((name, land))
    return out

def stoxx_components():
    import io
    from pypdf import PdfReader
    req = urllib.request.Request(STOXX_PDF, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
    return list(dict.fromkeys(parse_components(text)))

def yahoo_resolve(name, land, search=None):
    """Sucht das Yahoo-Kürzel zum Firmennamen. Nur Treffer im richtigen Land und mit passendem Namen."""
    suf = COUNTRY[land]
    q = urllib.parse.quote(name)
    url = "https://query2.finance.yahoo.com/v1/finance/search?q=%s&quotesCount=8&newsCount=0" % q
    try:
        if search: res = search(name)
        else:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                res = json.load(r).get("quotes", [])
    except Exception:
        return None
    word = "".join(ch for ch in name.lower().split()[0] if ch.isalnum())
    for x in res:
        sym = x.get("symbol", "")
        nm = ((x.get("longname") or "") + " " + (x.get("shortname") or "")).lower()
        nm = "".join(ch if ch.isalnum() or ch == " " else "" for ch in nm)
        if x.get("quoteType") == "EQUITY" and sym.endswith(suf) and (len(word) < 3 or word[:5] in nm.replace(" ", "")):
            return sym
    return None

def europe_universe(components=None, search=None, pause=0.25):
    """DAX/Euro Stoxx 50 (feste Liste) + STOXX Europe 600 (aus offizieller Liste, mit Zwischenspeicher)."""
    try: emap = json.load(open(EMAP))
    except Exception: emap = {}
    try:
        comps = components if components is not None else stoxx_components()
        note = "STOXX-Liste: %d Namen" % len(comps)
    except Exception as e:
        comps = []; note = "STOXX-Liste FEHLER %s (nur Zwischenspeicher)" % e
    neu = 0
    for name, land in comps:
        key = name + "|" + land
        if emap.get(key) is None:                  # neu oder bisher nicht gefunden
            emap[key] = yahoo_resolve(name, land, search)
            neu += 1
            time.sleep(pause)
    if comps:
        json.dump(emap, open(EMAP, "w"), ensure_ascii=False, indent=0, sort_keys=True)
    found = [v for v in emap.values() if v]
    print("%s; Kürzel gefunden: %d, nicht gefunden: %d (neu gesucht: %d)" % (note, len(found), len(emap) - len(found), neu))
    return list(dict.fromkeys(EUROPE + found))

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
    return {"c": c[-300:], "h": h[-300:], "l": l[-300:], "v": v[-300:], "date": d[-1],
            "cur": meta.get("currency", ""), "exch": meta.get("exchangeName", ""),
            "name": meta.get("shortName", "")}

def get(sym):
    q = urllib.parse.quote(sym)
    for attempt in range(4):
        host = "query1" if attempt % 2 == 0 else "query2"
        url = "https://%s.finance.yahoo.com/v8/finance/chart/%s?range=2y&interval=1d" % (host, q)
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

def sma(a, n):
    return sum(a[-n:]) / n

def vorfilter(d):
    """Gleiche Regeln wie in der App: Umsatz und Trend. Gibt (liq, trend) zurück."""
    c, v = d["c"], d["v"]; n = len(c); p = c[-1]
    if n < 225: return False, False
    s50, s200 = sma(c, 50), sma(c, 200)
    s50b, s200b = sma(c[:n-10], 50), sma(c[:n-20], 200)
    avgV = sma(v[:n-1], 20)
    liq = avgV * p * (0.01 if d["cur"] == "GBp" else 1) >= 20e6
    trend = p > s50 and p > s200 and s50 > s50b and s200 >= s200b and p <= 1.2 * s50
    return liq, trend


def momentum_score(c):
    """12-1-Monats-Momentum: Rendite von vor 252 bis vor 21 Handelstagen (wie im Backtest)."""
    n = len(c)
    if n < 253: return None
    return c[n - 22] / c[n - 253] - 1

def month_end(ts):
    """True, wenn der Handelstag der letzte Werktag seines Monats ist."""
    t = time.gmtime(ts)
    nxt = time.gmtime(ts + 86400 * (3 if t.tm_wday == 4 else 1))
    return nxt.tm_mon != t.tm_mon

def momentum_update(symbols, tickers, path=MOM, n=NMOM):
    """Rangliste der US-Aktien nach Momentum + Protokoll. Das Protokoll wächst nur und wird nie umgeschrieben."""
    sp = symbols.get("^GSPC")
    if not sp: return
    asof = sp["date"]
    rows = []
    for t in tickers:
        d = symbols.get(t)
        if not d or "." in t or d["date"] != asof: continue      # nur US-Aktien mit Kurs vom selben Tag
        s = momentum_score(d["c"])
        if s is not None: rows.append((s, t, d))
    if len(rows) < 100:
        print("Momentum: zu wenige US-Aktien (%d), übersprungen" % len(rows)); return
    rows.sort(key=lambda x: -x[0])
    rank = [{"t": t, "n": d.get("name", ""), "s": round(s, 4), "p": d["c"][-1]} for s, t, d in rows[:n + 5]]
    picks = rank[:n]
    try:
        mom = json.load(open(path, encoding="utf-8"))
    except Exception:
        mom = {"log": []}
    log = mom.get("log", [])
    last = log[-1] if log else None
    neu = last is None or (asof != last["date"] and (month_end(asof) or asof - last["date"] > 35 * 86400))
    allp = {t: d["c"][-1] for t, d in ((t, symbols.get(t)) for t in tickers) if d and d["date"] == asof}
    if neu:
        if last is not None:                                      # alten Eintrag abschließen
            last["exit"] = {"date": asof, "sp": sp["c"][-1],
                            "p": {x["t"]: allp.get(x["t"]) for x in last["picks"]}}
        log.append({"date": asof, "sp": sp["c"][-1], "n": len(rows),
                    "picks": [{"t": x["t"], "n": x["n"], "s": x["s"], "p": x["p"]} for x in picks], "exit": None})
        print("Momentum: neuer Eintrag zum %s" % time.strftime("%d.%m.%Y", time.gmtime(asof)))
    cur = log[-1]
    now = {"date": asof, "sp": sp["c"][-1], "p": {x["t"]: allp.get(x["t"]) for x in cur["picks"]}}
    json.dump({"generated": int(time.time()), "asof": asof, "universe": len(rows), "rank": rank, "now": now, "log": log},
              open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("Momentum: %d US-Aktien gerankt, %d Einträge im Protokoll" % (len(rows), len(log)))

def main(fetch=get, pause=0.05, tickers=None, workers=4):
    tickers = tickers if tickers is not None else universe()
    try:
        old = json.load(open(OUT, encoding="utf-8"))["symbols"]
    except Exception:
        old = {}
    names = list(tickers) + INDICES
    def one(sym):
        time.sleep(pause)
        return sym, fetch(sym)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        got = list(ex.map(one, names))
    symbols, failed = {}, []
    for sym, d in got:
        if d is None and sym in old and sym.startswith("^"):
            d = old[sym]                             # nur Indizes: alten Stand behalten
        if d is None:
            failed.append(sym)
        else:
            symbols[sym] = d
    stocks = [s for s in tickers if s in symbols]
    print("geladen: %d von %d Aktien" % (len(stocks), len(tickers)))
    if failed:
        print("ohne Daten (%d): %s" % (len(failed), ", ".join(failed)))
    missing_idx = [i for i in INDICES if i not in symbols]
    if len(stocks) < len(tickers) * 0.5 or len(stocks) < 30 or missing_idx:
        print("FEHLER: zu wenig Daten (Indizes fehlen: %s). Momentum-Liste bleibt unverändert." % missing_idx)
        sys.exit(1)
    full = symbols
    momentum_update(full, stocks)

if __name__ == "__main__":
    main()
