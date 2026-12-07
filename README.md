# Coal to Israel, 2019-2026: what customs records show

A small data analysis by Osama Tbaileh, December 2026. The result is a
[two-page report](report/Coal-to-Israel_Osama-Tbaileh.pdf).

**Questions**

1. Where has Israel's coal come from since 2019, according to official trade data, and how does that compare with the
   shipping data in PICS's report *Black Gold, Red Hands* (April 2026)?
2. How much of Colombia's and South Africa's coal exports go to Israel?

**Main dataset:** every coal export of Colombia and South Africa, to every destination, month by month since January
2019. 4,944 rows from UN Comtrade.

| | |
|---|---|
| ![Coal to Israel by exporter and year](charts/chart1_by_year.png) | ![Coal to Israel by month](charts/chart2_by_month.png) |
| ![Shipping data and customs data](charts/chart3_two_sources.png) | ![Israel's share of each country's coal exports](charts/chart4_israel_share.png) |

## Sources

| Source | Used for | Terms |
|---|---|---|
| [UN Comtrade](https://comtradeplus.un.org/), free public API, downloaded 6 December 2026 | All the trade data | © United Nations. Re-use of under 100,000 records is free and needs no permission ([policy](https://uncomtrade.org/docs/re-dissemination-of-data/), read 6 December 2026). This folder holds 6,697 |
| PICS and Disrupt Power, [*Black Gold, Red Hands*](https://palclimateinitiative.org/publications/black-gold-red-hands-coal-rerouting-and-the-embargo-front), 27 April 2026 | The shipping figures (from LSEG) and dates it published, typed into `data/published/` with page numbers | Cited, not copied |
| DANE, Colombia's statistics office, [export bulletin for August 2025](https://www.dane.gov.co/files/operaciones/EXPORTACIONES/bol-EXPORTACIONES-ago2025.pdf), pp. 2 and 14 | How Colombia dates its coal exports | Cited, not copied |
| Colombia, [Decree 1514 of 9 October 2026](https://normograma.dian.gov.co/dian/compilacion/docs/decreto_1514_2026.htm) | The dates of the three decrees, and a check of Colombia's figures | Cited, not copied |
| Kpler, [article of 27 February 2025](https://www.kpler.com/blog/eus-new-russia-sanctions-could-disrupt-kazakh-coal-exports) | Kazakh coal is shipped by sea from Russian ports | Cited, not copied |

## Steps

1. `src/01_fetch.py` saves every answer from the API unchanged and lists it in `data/raw/MANIFEST.csv` with its address,
   time, size and sha256 hash.
2. `src/02_clean.py` turns the answers into tables and runs the checks.
3. `src/03_analysis.py` does the calculations. The numbers in the report are in the `summary_*.csv` files; the few quoted
   from other sources are in `data/published/`.
4. `src/04_charts.py` draws the charts.

## Cleaning log

| Step | Rows | Million tonnes |
|---|---:|---:|
| Downloaded (main dataset) | 5,120 | |
| Left out: "World" rows, which are totals | 176 | |
| **Kept: one row per exporter, month and destination** | **4,944** | **958.5** |
| Flagged, kept: no weight, only a value | 35 | |
| Flagged, kept: weight estimated by UN Comtrade | 14 | 5.7 |
| Flagged, kept: price per tonne under a quarter or over four times the exporter's median for that year | 660 | 0.8 |
| Flagged, kept: destination is not a country ("Free Zones", "Special Categories") | 49 | 1.9 |

Nothing was deleted or guessed. 649 of the 660 price flags are shipments under 1,000 tonnes.

**Checks** (full list in `data/clean/checks.csv`)

| Check | Result |
|---|---|
| No duplicate rows, weights in kilograms, every code has a name, no answer cut at the API's 500-row limit | ok |
| The destinations add up to Comtrade's own World total, within 0.5% | ok. World has no weight in 27 months and 4 years, all South African; those were checked by value |
| Each year equals the sum of its months, within 2% | ok for Colombia. South Africa's months are lower in 2019 (-6.2%), 2020 (-8.7%) and 2022 (-2.7%), because of the gaps below |
| No missing months | South Africa's December 2020 is missing |
| Coal to Israel, downloaded in two different ways, is the same | ok |
| Colombia's drop in coal to Israel from 2024 to 2025 agrees with Decree 1514 | 1.364 million tonnes and US$140.3 million here. The decree gives US$140.7 million and "1363 toneladas", which fits as thousand tonnes |

## What the data can't show

- **Israel's own reports do not show where its coal comes from.** Each year over 99% of it (by value) is under "Areas,
  nes" (code 899) or "Bunkers" (code 837), which are not countries, and the weights are UN estimates. So this analysis
  uses the exporters' reports, known as mirror data.
- **Russia:** Comtrade has no reports from Russia after 2021. No estimate is made.
- **South Africa's weights have gaps.** 2020 uses the yearly figure, because December is missing from the months. Where a
  yearly weight is missing, the months are added up: China 2021 (6.5 million tonnes), Viet Nam 2023 (2.0) and 2024 (4.5,
  without June), Spain 2021 (0.03). Without this step Israel's share would be 1.4% instead of 1.3% in 2021, and 1.1%
  instead of 1.0% in 2024. None of the gaps is in coal to Israel, apart from December 2020.
- **Kazakhstan:** March to December 2024 are missing from the monthly data, so full years use the yearly figure.
- **The destination is the one in the customs record.** Some may be the buyer's country: South Africa recorded 2.2 million
  tonnes to Switzerland in 2025. PICS's report also cites at least eight shipments of South African coal (about 751,000
  tonnes) that used "false destinations". Whether customs records were affected is not known.
- **Dates:** customs data uses the month the exporting country records, not the arrival. The comparison with the shipping
  data is therefore also done with the window moved one month each way.
- **"Free Zones"** (code 838) took 1.4 million tonnes of Colombia's coal in 2025. DANE counts goods sent to a free zone
  inside Colombia as exports. Where that coal went next is not in the data.
- **"Other Asia, nes"** (code 490) is counted as a country in the rankings, because
  [Comtrade records Taiwan's trade there](https://uncomtrade.org/docs/taiwan-province-of-china-trade-data/).
- **Coal** is HS 2701, the international customs code for all coal. Practically all of what both countries sent to Israel
  in 2019-2025 is bituminous coal (HS 270112).
- **Values** are in US dollars. Exporters report them FOB, which means without sea freight and insurance.

## Run it again

Python 3.12 or newer is needed. In PowerShell, from this folder:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -I -X utf8 src\01_fetch.py data\raw
.venv\Scripts\python -I -X utf8 src\02_clean.py data\raw data\clean
.venv\Scripts\python -I -X utf8 src\03_analysis.py data\clean data\published
.venv\Scripts\python -I -X utf8 src\04_charts.py data\clean charts
```

Step 1 skips files that are already saved. To pull fresh data, delete `data\raw` first; it takes about 25 minutes, because
the free API needs a pause between calls. The PDF is `report\coal-to-israel.html` printed from a browser.

## Folder

```
src/             the four scripts
data/raw/        the API's answers, unchanged, with MANIFEST.csv
data/published/  figures and dates typed in from the other sources, with page numbers
data/clean/      tables, checks and summaries made by the scripts
charts/          the four charts (SVG and PNG)
report/          the report (HTML and PDF)
```
