"""Step 3: the calculations.

Reads the clean tables and the figures typed in from PICS's report, and writes the
summary_*.csv files. Every number in the report comes from one of them.

Run:  python -I -X utf8 src/03_analysis.py data/clean data/published
"""
import sys
from pathlib import Path

import pandas as pd

NAMED = ["Colombia", "South Africa", "Russian Federation", "Kazakhstan", "Australia"]
LSEG_WINDOW = (202310, 202602)  # October 2023 to February 2026: the shipping data in PICS's report
SARS_WINDOW = (202310, 202512)  # October 2023 to December 2025: the South African customs figure it quotes


def main(clean_folder, published_folder):
    clean, published = Path(clean_folder), Path(published_folder)
    exports = pd.read_csv(clean / "coal_exports_all.csv")
    yearly = pd.read_csv(clean / "coal_exports_yearly.csv")
    israel = pd.read_csv(clean / "coal_exports_to_israel.csv")
    imports = pd.read_csv(clean / "israel_coal_imports.csv")
    lseg = pd.read_csv(published / "pics_lseg_by_country.csv")
    phases = pd.read_csv(published / "pics_phases.csv")
    other = pd.read_csv(published / "other_figures.csv", index_col="id")
    monthly = monthly_to_israel(exports)

    summaries = {
        "summary_1_to_israel_by_year": to_israel_by_year(israel, imports),
        "summary_2_to_israel_by_month": monthly.rename_axis("period").reset_index(),
        "summary_3_two_sources": two_sources(israel, lseg, float(other.value["sars"])),
        "summary_4_israel_share": israel_share(yearly, exports),
        "summary_5_phases": compare_phases(monthly, phases),
        "summary_6_top_buyers_2025": top_buyers(yearly, 2025),
        "summary_7_facts": facts(exports, yearly, israel, monthly),
    }
    for name, table in summaries.items():
        table = table.convert_dtypes()  # whole numbers without ".0"
        table.to_csv(clean / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
        print(f"\n{name}\n{table.to_string(index=False)}")


def to_israel_by_year(israel, imports):
    """Tonnes by exporter and year, next to what Israel itself reported."""
    rows = israel[israel.freq == "A"]
    exporter = rows.exporter.where(rows.exporter.isin(NAMED), "Other")
    table = rows.pivot_table(index="year", columns=exporter, values="tonnes", aggfunc="sum")
    table = table.reindex(columns=NAMED + ["Other"]).round(0)
    table["all_exporters"] = rows.groupby("year").tonnes.sum().round(0)
    table["exporters_value_usd"] = rows.groupby("year").value_usd.sum().round(0)

    # Israel reports dollars only. Comtrade estimates the weight, so it is kept apart.
    total = imports[imports.partner_code == 0].set_index("year")
    table["israel_value_usd"] = total.value_usd.round(0)
    table["israel_value_vs_exporters"] = (table.israel_value_usd / table.exporters_value_usd).round(2)
    table["israel_tonnes_un_estimate"] = total.tonnes.round(0)
    table["israel_weight_is_estimated"] = total.weight_estimated
    partners = imports[imports.partner_code != 0].sort_values("value_usd").groupby("year").last()
    table["israel_main_partner_code"] = partners.partner + " (" + partners.partner_code.astype(str) + ")"
    table["israel_main_partner_share_pct"] = (100 * partners.value_usd / total.value_usd).round(1)
    return table.reset_index()


def monthly_to_israel(exports):
    """Coal to Israel by month. 0 = the country reported, with no coal to Israel. Empty = no report."""
    reported = exports.groupby(["period", "exporter"]).size().unstack()
    tonnes = exports[exports.destination == "Israel"].pivot_table(
        index="period", columns="exporter", values="tonnes", aggfunc="sum")
    return tonnes.reindex(index=reported.index).fillna(0).where(reported.notna()).round(0)


def two_sources(israel, lseg, sars_tonnes):
    """The same months in the shipping data and in customs data. Customs records are dated by the
    export declaration, so the window is also moved one month each way to give a range."""
    shipping = lseg.set_index("country")[["deliveries", "tonnes"]].add_prefix("lseg_")
    shipping.loc["All countries"] = shipping.sum()
    table = customs_range(israel, *LSEG_WINDOW).join(shipping, how="outer")
    table["customs_minus_lseg"] = table.customs_tonnes - table.lseg_tonnes
    table["customs_vs_lseg_pct"] = (100 * (table.customs_tonnes / table.lseg_tonnes - 1)).round(0)
    table["window"] = "Oct 2023 - Feb 2026"
    table = table.sort_values("lseg_tonnes", ascending=False)

    sars = customs_range(israel, *SARS_WINDOW).loc[["South Africa"]]
    sars["sars_tonnes_at_least"] = sars_tonnes
    sars["window"] = "Oct 2023 - Dec 2025"
    return pd.concat([table, sars]).rename_axis("exporter").reset_index()


def customs_range(israel, first, last):
    windows = {shift: window_tonnes(israel, move(first, shift), move(last, shift)) for shift in (0, -1, 1)}
    table = pd.DataFrame(windows).fillna(0)
    table.loc["All countries"] = table.sum()
    table = table.round(0)
    return pd.DataFrame({"customs_tonnes": table[0], "customs_low": table.min(axis=1),
                         "customs_high": table.max(axis=1)})


def window_tonnes(israel, first, last):
    """Tonnes per exporter between two months. A full calendar year uses the yearly figure, which is
    more complete (Kazakhstan's monthly reports have gaps). The other months use the monthly figures."""
    full_years = [year for year in range(first // 100, last // 100 + 1)
                  if first <= year * 100 + 1 and year * 100 + 12 <= last]
    in_full_year = israel.year.isin(full_years)
    by_year = israel[(israel.freq == "A") & in_full_year]
    by_month = israel[(israel.freq == "M") & israel.period.between(first, last) & ~in_full_year]
    return pd.concat([by_year, by_month]).groupby("exporter").tonnes.sum()


def move(period, months):
    """202312 moved by 1 month is 202401."""
    count = (period // 100) * 12 + period % 100 - 1 + months
    return (count // 12) * 100 + count % 12 + 1


def israel_share(yearly, exports):
    """Israel's share of each country's coal exports, and its place among the buyers."""
    rows = []
    for (exporter, year), data in yearly.groupby(["exporter", "year"]):
        rows.append({"exporter": exporter, "period": str(year), **share(data)})
    for exporter, data in exports.groupby("exporter"):
        last = data.period.max()  # the newest month, for example 202605
        for year in (last // 100 - 1, last // 100):
            months = data[data.period.between(year * 100 + 1, year * 100 + last % 100)]
            rows.append({"exporter": exporter, "period": f"{year} months 1-{last % 100}", **share(months)})
    return pd.DataFrame(rows).sort_values(["exporter", "period"]).astype({"israel_rank": "Int64"})


def share(data):
    """The total counts every destination. The rank counts countries only. The share by value is a
    cross-check: a few of South Africa's weights are missing, but no values are."""
    israel = data[data.destination == "Israel"]
    total, to_israel = data.tonnes.sum(), israel.tonnes.sum()
    buyers = data[data.is_country].groupby("destination").tonnes.sum()
    buyers = buyers[buyers > 0]
    rank = int((buyers > to_israel).sum()) + 1 if to_israel > 0 else None
    return {"all_coal_tonnes": round(total), "to_israel_tonnes": round(to_israel),
            "israel_share_pct": round(100 * to_israel / total, 3), "israel_rank": rank, "buyers": len(buyers),
            "israel_share_by_value_pct": round(100 * israel.value_usd.sum() / data.value_usd.sum(), 3)}


def compare_phases(monthly, phases):
    """South Africa's share of the coal that Colombia and South Africa together sent to Israel."""
    def customs_share(first, last):
        tonnes = monthly[(monthly.index >= first) & (monthly.index <= last)].sum()
        return 100 * tonnes["South Africa"] / (tonnes["South Africa"] + tonnes["Colombia"])

    rows = []
    for phase in phases.itertuples():
        shares = [customs_share(move(phase.first_month, n), move(phase.last_month, n)) for n in (0, -1, 1)]
        rows.append({
            "phase": phase.phase, "first_month": phase.first_month, "last_month": phase.last_month,
            "pics_share_pct": round(100 * phase.south_africa_pct / (phase.south_africa_pct + phase.colombia_pct), 1),
            "customs_share_pct": round(shares[0], 1),
            "customs_low_pct": round(min(shares), 1), "customs_high_pct": round(max(shares), 1)})
    return pd.DataFrame(rows)


def top_buyers(yearly, year):
    data = yearly[(yearly.year == year) & yearly.is_country]
    total = yearly[yearly.year == year].groupby("exporter").tonnes.sum()
    top = data.sort_values("tonnes", ascending=False).groupby("exporter").head(10).sort_values(
        ["exporter", "tonnes"], ascending=[True, False])
    top["rank"] = top.groupby("exporter").cumcount() + 1
    top["share_pct"] = (100 * top.tonnes / top.exporter.map(total)).round(1)
    return top[["year", "exporter", "rank", "destination", "tonnes", "share_pct"]].round({"tonnes": 0})


def facts(exports, yearly, israel, monthly):
    """Single numbers quoted in the report or the README."""
    both_years = yearly[yearly.destination == "Israel"].groupby("exporter")[["tonnes", "tonnes_270112"]].sum()
    colombia = israel[(israel.freq == "A") & (israel.exporter == "Colombia")].set_index("year")
    free_zones = yearly[(yearly.exporter == "Colombia") & (yearly.destination == "Free Zones")]
    rows = [
        ("rows in the main dataset", len(exports)),
        *((f"rows, {name}", n) for name, n in exports.exporter.value_counts().items()),
        ("countries among the destinations", exports[exports.is_country].destination_code.nunique()),
        *((f"months reported, {name}", data.period.nunique()) for name, data in exports.groupby("exporter")),
        *((f"newest month, {name}", data.period.max()) for name, data in exports.groupby("exporter")),
        *((f"last month with coal to Israel, {name}", monthly.index[monthly[name] > 0].max()) for name in monthly),
        *((f"bituminous coal (270112) in coal to Israel 2019-2025, percent, {name}",
           round(100 * row.tonnes_270112 / row.tonnes, 1)) for name, row in both_years.iterrows()),
        ("Colombia to Israel, change 2024 to 2025, tonnes", round(colombia.tonnes[2025] - colombia.tonnes[2024])),
        ("Colombia to Israel, change 2024 to 2025, US dollars", round(colombia.value_usd[2025] - colombia.value_usd[2024])),
        *((f"Colombia to Free Zones, tonnes, {row.year}", round(row.tonnes)) for row in free_zones.itertuples()),
    ]
    return pd.DataFrame(rows, columns=["fact", "value"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
