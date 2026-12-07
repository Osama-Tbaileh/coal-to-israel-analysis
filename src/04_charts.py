"""Step 4: the four charts, saved as SVG (for the report) and PNG.

Each country keeps the same colour in every chart.

Run:  python -I -X utf8 src/04_charts.py data/clean charts
"""
import calendar
import sys
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Patch

COLOURS = {"Colombia": "#257de0", "South Africa": "#f47230", "Russian Federation": "#00b894",
           "Kazakhstan": "#6a4ce2", "Australia": "#ee7fac"}
SHORT = {"Russian Federation": "Russia"}
GREY = "#a3a3a3"
INK, MUTED, GRID, AXIS = "#191919", "#5f5f5f", "#e7e7e7", "#c2c2c2"
ON_WHITE = {"facecolor": "white", "edgecolor": "none", "pad": 0.6}  # hides grid lines behind a label
COMTRADE = "Source: UN Comtrade, exporters' reports, coal (customs code HS 2701), downloaded 6 December 2026."

plt.rcParams.update({
    "font.family": "Segoe UI", "font.size": 8, "text.color": INK,
    "svg.fonttype": "none", "svg.hashsalt": "coal", "axes.edgecolor": AXIS, "axes.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "xtick.color": MUTED, "ytick.color": MUTED, "xtick.major.size": 0, "ytick.major.size": 0,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.7,
    "axes.axisbelow": True, "legend.frameon": False, "legend.fontsize": 8,
})


def main(clean_folder, charts_folder):
    clean, charts = Path(clean_folder), Path(charts_folder)
    charts.mkdir(parents=True, exist_ok=True)
    save(by_year(pd.read_csv(clean / "summary_1_to_israel_by_year.csv")), charts / "chart1_by_year")
    save(by_month(pd.read_csv(clean / "summary_2_to_israel_by_month.csv")), charts / "chart2_by_month")
    save(two_sources(pd.read_csv(clean / "summary_3_two_sources.csv")), charts / "chart3_two_sources")
    save(israel_share(pd.read_csv(clean / "summary_4_israel_share.csv")), charts / "chart4_israel_share")


def save(figure, path):
    figure.savefig(path.with_suffix(".svg"), metadata={"Date": None})
    figure.savefig(path.with_suffix(".png"), dpi=200)
    plt.close(figure)
    print("saved", path.name)


def add_text(figure, title, subtitle, source):
    """Title and subtitle at the top left, source line at the bottom left."""
    height = figure.get_figheight()
    lines = title.count("\n") + 1
    figure.text(0.012, 1 - 0.06 / height, title, size=10.5, weight="semibold", va="top", linespacing=1.15)
    figure.text(0.012, 1 - (0.08 + 0.185 * lines) / height, subtitle, size=8, color=MUTED, va="top", linespacing=1.25)
    figure.text(0.012, 0.04 / height, source, size=6.8, color=MUTED, va="bottom", linespacing=1.3)


def by_year(table):
    figure, axes = plt.subplots(figsize=(7.2, 3.25))
    figure.subplots_adjust(left=0.045, right=0.99, top=0.79, bottom=0.17)
    base = pd.Series(0.0, index=table.index)
    for country, colour in COLOURS.items():
        amount = table[country].fillna(0) / 1e6
        axes.bar(table.year, amount, bottom=base, width=0.56, color=colour)
        for year, start, value in zip(table.year, base, amount):
            if value > 0.05 and start > 0:  # a thin white gap between two countries
                axes.plot([year - 0.28, year + 0.28], [start, start], color="white", linewidth=1, solid_capstyle="butt")
            if value > 0.4:
                axes.text(year, start + value / 2, f"{value:.2f}", ha="center", va="center_baseline", color="white",
                          size=7.5, weight="semibold")
            elif value > 0.05:
                axes.text(year + 0.31, start + value / 2, f"{value:.2f}", ha="left", va="center_baseline",
                          color=MUTED, size=7)
        base += amount
    for year, total in zip(table.year, base):
        axes.text(year, total + 0.12, f"{total:.2f}", ha="center", va="bottom", size=8.5, weight="semibold")

    axes.plot([2021.7, 2025.3], [6.55, 6.55], color=AXIS, linewidth=1)
    axes.text(2023.5, 6.65, "No trade reports from Russia for 2022–2025", ha="center", va="bottom", color=MUTED)
    axes.set_ylim(0, 9.3)
    axes.set_yticks([0, 2, 4, 6, 8])
    axes.set_xticks(table.year)
    axes.tick_params(axis="x", labelsize=8.5, labelcolor=INK)
    handles = [Patch(color=colour, label=SHORT.get(name, name)) for name, colour in COLOURS.items()]
    figure.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.003, 0.875), ncols=5,
                  handlelength=0.9, handleheight=0.9, columnspacing=1.4, handletextpad=0.5)
    add_text(figure, "1. In 2025 South Africa was the largest recorded supplier of coal to Israel",
             "Coal exports to Israel as reported by each exporting country, million tonnes",
             COMTRADE + "\nOther exporters reported less than 0.004 million tonnes a year.")
    return figure


def by_month(table):
    table = table[table.period >= 202401].reset_index(drop=True)
    figure, panels = plt.subplots(2, 1, figsize=(7.2, 3.75), sharex=True, sharey=True)
    figure.subplots_adjust(left=0.045, right=0.99, top=0.765, bottom=0.19, hspace=0.3)
    for axes, country in zip(panels, ("Colombia", "South Africa")):
        amount = table[country] / 1e3
        axes.bar(table.index + 0.5, amount, width=0.68, color=COLOURS[country])
        last = table.period[amount.last_valid_index()]
        axes.set_title(country, loc="left", size=8.5, weight="semibold", color=INK, pad=3)
        axes.set_title(f"data to {month_name(last)}", loc="right", size=7.5, color=MUTED, pad=3)
        axes.set_ylim(0, 700)
        axes.set_yticks([0, 200, 400, 600])
        for when in (date(2024, 8, 14), date(2025, 7, 25), date(2025, 8, 28)):
            axes.axvline(position(when), color=INK if country == "Colombia" else GREY, linewidth=0.8)
        for row in (amount.idxmax(), *table.index[table.period == 202508]):
            axes.text(row + 0.45, amount[row] + 8, f"{amount[row]:.0f}", ha="center", va="bottom", size=7.5)

    top = panels[0]
    notes = [(date(2024, 8, 14), "14 Aug 2024, Decree 1047:\nban, existing contracts exempt", -0.1, "left"),
             (date(2025, 7, 25), "24–25 Jul 2025: last cargo\n(per PICS) and naval order", 0.1, "right"),
             (date(2025, 8, 28), "28 Aug 2025, Decree 0949:\nthe exemption ends", -0.1, "left")]
    for when, text, gap, side in notes:
        top.text(position(when) + gap, 725, text, ha=side, va="bottom", size=7.3, color=INK, linespacing=1.15)
    panels[1].set_xlim(-0.1, len(table) + 0.1)
    panels[1].set_xticks([i + 0.5 for i in table.index if table.period[i] % 100 in (1, 4, 7, 10)])
    panels[1].set_xticklabels([month_name(p) for p in table.period if p % 100 in (1, 4, 7, 10)])
    add_text(figure, "2. Colombia's records show no coal to Israel after August 2025; South Africa's continue",
             "Coal exports to Israel by month of customs record, thousand tonnes",
             COMTRADE + "\nColombia dates coal exports by customs declaration, not by sailing: about 84% (by value) of the coal "
             "it declared in August 2025\nhad been shipped in earlier months (DANE, export bulletin, August 2025) [3].")
    return figure


def position(when):
    """Where a date falls on the month axis, counted in months from 1 January 2024."""
    return (when.year - 2024) * 12 + when.month - 1 + (when.day - 1) / calendar.monthrange(when.year, when.month)[1]


def month_name(period):
    return f"{calendar.month_abbr[period % 100]} {period // 100}"


def two_sources(table):
    table = table[table.window == "Oct 2023 - Feb 2026"].set_index("exporter")
    countries = ["Colombia", "South Africa", "Russian Federation", "Kazakhstan", "Australia", "Netherlands", "China"]
    figure, axes = plt.subplots(figsize=(3.55, 3.5))
    figure.subplots_adjust(left=0.2, right=0.98, top=0.7, bottom=0.145)
    for row, country in enumerate(countries):
        shipping, customs = table.lseg_tonnes[country] / 1e6, table.customs_tonnes[country] / 1e6
        low, high = table.customs_low[country] / 1e6, table.customs_high[country] / 1e6
        axes.barh(row - 0.19, shipping, height=0.32, color=GREY)
        axes.barh(row + 0.19, customs, height=0.32, color=COLOURS.get(country, INK))
        axes.text((shipping if shipping > 0 else 0) + 0.06, row - 0.19, amount_label(shipping, "not listed"),
                  va="center", size=7.3, color=INK if shipping > 0 else MUTED, bbox=ON_WHITE, zorder=0.8)
        if high - low > 0.05:
            axes.plot([low, high], [row + 0.19] * 2, color=INK, linewidth=1)
        axes.text(max(customs if customs > 0 else 0, high if high > 0 else 0) + 0.06, row + 0.19,
                  amount_label(customs, "no reports" if country == "Russian Federation" else "none reported"),
                  va="center", size=7.3, color=INK if customs > 0 else MUTED, bbox=ON_WHITE, zorder=0.8)
    axes.set_ylim(len(countries) - 0.5, -0.5)
    axes.set_yticks(range(len(countries)), [SHORT.get(name, name) for name in countries])
    axes.tick_params(axis="y", labelsize=8, labelcolor=INK)
    axes.grid(axis="y", visible=False)
    axes.grid(axis="x", visible=True)
    axes.set_xlim(0, 4.75)
    axes.set_xticks([0, 1, 2, 3, 4])
    axes.spines.bottom.set_visible(False)
    axes.spines.left.set_visible(True)
    handles = [Patch(color=GREY, label="Shipping data (LSEG), as published by PICS"),
               Patch(color=COLOURS["Colombia"], label="Customs data (UN Comtrade), in each country's colour")]
    figure.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.0, 0.825), handlelength=0.9, handleheight=0.9,
                  handletextpad=0.5, labelspacing=0.3)
    add_text(figure, "3. Customs records show more coal from Colombia\nand South Africa than the shipping data",
             "Coal to Israel, October 2023 to February 2026, million tonnes",
             "Thin line: range when the customs window moves one month.\nSources: Black Gold, Red Hands (PICS, 2026), p. 6 [2]; UN Comtrade [1].")
    return figure


def amount_label(value, if_none):
    if not value > 0:
        return if_none
    return f"{value:.2f}" if value >= 0.01 else "under 0.01"


def israel_share(table):
    figure, axes = plt.subplots(figsize=(3.55, 3.5))
    figure.subplots_adjust(left=0.085, right=0.97, top=0.81, bottom=0.175)
    for country, name_at in (("Colombia", (2022.2, 7.3)), ("South Africa", (2021.9, 1.22))):
        rows = table[table.exporter == country]
        years = rows[~rows.period.str.contains("months")]
        axes.plot(years.period.astype(int), years.israel_share_pct, color=COLOURS[country], linewidth=2, marker="o",
                  markersize=5.5, markeredgecolor="white", markeredgewidth=1)
        newest = rows[rows.period.str.startswith("2026")].iloc[0]
        axes.plot(2026, newest.israel_share_pct, marker="o", markersize=6, color="white",
                  markeredgecolor=COLOURS[country], markeredgewidth=1.6, clip_on=False, zorder=5)
        axes.text(*name_at, country, weight="semibold", size=8.5)
        last = years.iloc[-1]
        axes.text(2025, last.israel_share_pct + (0.35 if country == "South Africa" else -0.4),
                  f"{last.israel_share_pct:.1f}%", ha="center", va="center", size=8)
        months = newest.period.split("-")[1]
        amount = f"{newest.israel_share_pct:.1f}%" if newest.israel_share_pct > 0 else "0%"
        label = f"Jan–{calendar.month_abbr[int(months)]}\n2026: {amount}"
        axes.text(2026, newest.israel_share_pct + 0.3, label, ha="center", va="bottom", size=7.5, linespacing=1.15)
    peak = table[(table.exporter == "Colombia") & (table.period == "2020")].iloc[0]
    axes.text(2020, peak.israel_share_pct + 0.25, f"{peak.israel_share_pct:.1f}%", ha="center", va="bottom", size=8)
    first = table[(table.exporter == "South Africa") & (table.period == "2019")].iloc[0]
    axes.text(2019, first.israel_share_pct + 0.28, f"{first.israel_share_pct:.1f}%", ha="center", va="bottom", size=8)
    axes.set_ylim(0, 9)
    axes.set_yticks([0, 2, 4, 6, 8], ["0", "2", "4", "6", "8%"])
    axes.set_xlim(2018.6, 2026.5)
    axes.set_xticks(range(2019, 2027))
    add_text(figure, "4. Israel's share of South Africa's coal exports\nhas grown; its share of Colombia's has fallen",
             "Coal to Israel as a share of all coal exports, by weight",
             "Hollow points: 2026 to date. PICS's report puts South Africa's share\n"
             "at about 1–3%, with no period given [2]. Source: UN Comtrade [1].")
    return figure


if __name__ == "__main__":
    main(*sys.argv[1:3])
