# Backtest Breakout-Scanner

Aktien mit Daten: 63 von 64 · Zeitraum ca. 2016 bis heute · Kosten pro Trade angenommen: 0.2 %

**Wichtige Einschränkungen**
- Die Aktienliste wurde heute ausgewählt, also nachdem sich viele davon gut entwickelt haben (Survivorship-Bias). Das macht die Ergebnisse **zu optimistisch**.
- Quartalszahlen sind nicht herausgefiltert. In der Praxis sollst du diese Trades auslassen.
- Tageskerzen: Wenn Stop und Ziel am selben Tag erreicht werden, zählt der Stop (vorsichtig).
- Jeder Trade wird einzeln gezählt, ohne Kapitalgrenze (mehrere Positionen gleichzeitig möglich).
- Index-Daten: S&P 500, NASDAQ 100, DAX, STOXX 600 wie in der App.
### Regeln wie in der App
- Trades: **274**  (Ø 27.4 pro Jahr)
- Trefferquote: **42.7 %**  (95-%-Bereich 37.0 % bis 48.6 %)
- Ø Gewinn 4.5 % · Ø Verlust -2.6 % · Ø pro Trade nach Kosten **0.4 %** (0.07 R)
- Profit-Faktor 1.26 · Ø Haltedauer 5.3 Tage · schlechtester Trade -19.1 % · längste Verlustserie 11

| Ausstieg | Anzahl | Ø Ergebnis |
|---|---|---|
| 10 Tage | 63 | 2.3 % |
| Index unter SMA50 | 19 | -0.2 % |
| Schluss unter Widerstand | 42 | -2.0 % |
| Stop | 85 | -3.0 % |
| Stop (Lücke) | 10 | -5.6 % |
| Ziel | 45 | 6.0 % |
| Ziel (Lücke) | 10 | 9.0 % |

| Jahr | Trades | Trefferquote | Ø pro Trade |
|---|---|---|---|
| 2017 | 9 | 11.1 % | -2.3 % |
| 2018 | 30 | 33.3 % | -0.8 % |
| 2019 | 27 | 48.1 % | 1.0 % |
| 2020 | 34 | 26.5 % | -0.7 % |
| 2021 | 35 | 62.9 % | 2.6 % |
| 2022 | 5 | 40.0 % | 1.4 % |
| 2023 | 37 | 35.1 % | -0.6 % |
| 2024 | 53 | 56.6 % | 1.3 % |
| 2025 | 26 | 46.2 % | 0.5 % |
| 2026 | 18 | 27.8 % | -0.3 % |

USA: 197 Trades, Trefferquote 42.1 %, Ø 0.4 %

Europa: 77 Trades, Trefferquote 44.2 %, Ø 0.3 %

### Zum Vergleich: ohne Index-Filter
- Trades: **329**  (Ø 32.9 pro Jahr)
- Trefferquote: **41.0 %**  (95-%-Bereich 35.9 % bis 46.4 %)
- Ø Gewinn 4.7 % · Ø Verlust -2.7 % · Ø pro Trade nach Kosten **0.3 %** (0.04 R)
- Profit-Faktor 1.20 · Ø Haltedauer 5.4 Tage · schlechtester Trade -19.1 % · längste Verlustserie 15

| Ausstieg | Anzahl | Ø Ergebnis |
|---|---|---|
| 10 Tage | 84 | 2.1 % |
| Schluss unter Widerstand | 52 | -2.1 % |
| Stop | 114 | -3.0 % |
| Stop (Lücke) | 12 | -5.4 % |
| Ziel | 55 | 6.1 % |
| Ziel (Lücke) | 12 | 8.6 % |

| Jahr | Trades | Trefferquote | Ø pro Trade |
|---|---|---|---|
| 2017 | 9 | 11.1 % | -2.3 % |
| 2018 | 39 | 33.3 % | -0.6 % |
| 2019 | 29 | 44.8 % | 0.8 % |
| 2020 | 40 | 25.0 % | -0.8 % |
| 2021 | 43 | 55.8 % | 1.9 % |
| 2022 | 6 | 50.0 % | 1.8 % |
| 2023 | 48 | 37.5 % | -0.4 % |
| 2024 | 59 | 50.8 % | 1.2 % |
| 2025 | 36 | 47.2 % | 0.6 % |
| 2026 | 20 | 30.0 % | -0.2 % |

USA: 227 Trades, Trefferquote 39.6 %, Ø 0.3 %

Europa: 102 Trades, Trefferquote 44.1 %, Ø 0.4 %
