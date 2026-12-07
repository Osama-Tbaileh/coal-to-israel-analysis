"""Step 2: clean the data and check it.

Reads the saved answers in data/raw and writes tidy tables to data/clean. No value is
changed or guessed: rows that look odd are flagged and kept.

Run:  python -I -X utf8 src/02_clean.py data/raw data/clean
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

WORLD = 0            # partner code for the total of all destinations
OTHER_ASIA = 490     # "Other Asia, nes": where Comtrade records Taiwan's trade
COLOMBIA, SOUTH_AFRICA, ISRAEL = 170, 710, 376
KILOGRAMS = 8        # Comtrade's unit code for kilograms
NO_QUANTITY = -1     # Comtrade's unit code for "no quantity given"

WORLD_GAP = 0.005    # destinations must add up to World within 0.5%
YEAR_GAP = 0.02      # a year and the sum of its months may differ by 2%
PRICE_FACTOR = 4     # flag a price under 1/4 or over 4 times the year's median


def main(raw_folder, clean_folder):
    raw, clean = Path(raw_folder), Path(clean_folder)
    clean.mkdir(parents=True, exist_ok=True)
    places = read_places(raw)

    monthly = read_pull(raw, "A_monthly", places)
    yearly = read_pull(raw, "B_yearly", places)
    to_israel = read_pull(raw, "C_to_israel", places)
    imports = read_pull(raw, "D_israel_imports", places)
    bituminous = read_pull(raw, "E_yearly_270112", places)

    exports = monthly[monthly.partner_code != WORLD].copy()
    flag_prices(exports)

    write(clean / "coal_exports_all.csv", main_table(exports))
    yearly_clean = yearly_table(yearly, bituminous, exports)
    write(clean / "coal_exports_yearly.csv", yearly_clean)
    write(clean / "coal_exports_to_israel.csv", israel_table(to_israel))
    write(clean / "israel_coal_imports.csv", imports_table(imports))
    write(clean / "price_flags.csv", price_flag_table(exports))
    write(clean / "cleaning_log.csv", cleaning_log(monthly, exports))

    checks = run_checks(monthly, yearly, to_israel, imports, bituminous, exports, yearly_clean)
    write(clean / "checks.csv", checks)
    for row in checks.itertuples():
        print(f"{row.result:<10}  {row.check}: {row.detail}")


# --- Reading ----------------------------------------------------------------------------

def read_places(raw):
    """Comtrade's list of partner codes, with a mark for the ones that are countries."""
    answer = json.loads((raw / "reference/partnerAreas.json").read_text(encoding="utf-8-sig"))
    places = pd.DataFrame(answer["results"])[["id", "text", "PartnerCodeIsoAlpha3"]]
    places.columns = ["code", "name", "iso"]
    places["code"] = pd.to_numeric(places.code, errors="coerce")
    places = places.dropna(subset=["code"]).astype({"code": int}).set_index("code")
    # A country has a three-letter ISO code. Bunkers, Free Zones, "Areas, nes" and so on do not.
    places["is_country"] = places.iso.fillna("").map(lambda iso: bool(re.fullmatch("[A-Z]{3}", iso)))
    places.loc[OTHER_ASIA, "is_country"] = True
    return places


def read_pull(raw, folder, places):
    """All the saved answers in one folder as one table, with names and tonnes added."""
    rows = []
    for path in sorted((raw / folder).glob("*.json")):
        for row in json.loads(path.read_bytes())["data"]:
            rows.append({**row, "source": f"{folder}/{path.name}"})
    data = pd.DataFrame(rows)
    data = data.rename(columns={"reporterCode": "reporter_code", "partnerCode": "partner_code",
                                "freqCode": "freq", "primaryValue": "value_usd"})
    data["period"] = data.period.astype(int)
    data["year"] = data.refYear
    data["month"] = data.refMonth.where(data.freq == "M").astype("Int64")
    data["reporter"] = data.reporter_code.map(places.name)
    data["partner"] = data.partner_code.map(places.name)
    data["is_country"] = data.partner_code.map(places.is_country)
    # Weights are in kilograms. A missing or zero weight means that none was reported.
    data["weight_reported"] = data.netWgt.fillna(0) > 0
    data["tonnes"] = (data.netWgt / 1000).where(data.weight_reported).round(3)
    data["weight_estimated"] = data.isNetWgtEstimated & data.weight_reported
    data["value_usd"] = data.value_usd.round(2)
    return data


# --- Tables -----------------------------------------------------------------------------

def flag_prices(exports):
    """Compare each row's dollars per tonne with the exporter's median for that year."""
    exports["usd_per_tonne"] = (exports.value_usd / exports.tonnes).round(2)
    exports["median_price"] = exports.groupby(["reporter", "year"]).usd_per_tonne.transform("median")
    exports["price_flag"] = ""
    exports.loc[exports.usd_per_tonne < exports.median_price / PRICE_FACTOR, "price_flag"] = "low"
    exports.loc[exports.usd_per_tonne > exports.median_price * PRICE_FACTOR, "price_flag"] = "high"


def main_table(exports):
    table = exports.rename(columns={"reporter": "exporter", "partner_code": "destination_code",
                                    "partner": "destination"})
    columns = ["period", "year", "month", "exporter", "destination_code", "destination", "is_country",
               "tonnes", "value_usd", "weight_reported", "weight_estimated", "usd_per_tonne", "price_flag"]
    return table.sort_values(["exporter", "period", "destination_code"])[columns]


def yearly_table(yearly, bituminous, exports):
    """The yearly figures, without World, with the part that is bituminous coal (270112).

    A few yearly rows have a value but no weight, although the months do have weights (South Africa
    to China in 2021 is the largest). There the weight is the sum of the months.
    """
    keys = ["reporter_code", "year", "partner_code"]
    months = exports.groupby(keys).tonnes.sum().rename("tonnes_in_months").reset_index()
    table = yearly[yearly.partner_code != WORLD].merge(months, on=keys, how="left")
    table = table.merge(bituminous[keys + ["tonnes"]].rename(columns={"tonnes": "tonnes_270112"}), on=keys, how="left")

    table["weight_from"] = "yearly figure"
    table.loc[table.weight_estimated, "weight_from"] = "yearly figure, estimated by Comtrade"
    use_months = ~table.weight_reported & (table.tonnes_in_months > 0)
    table.loc[use_months, "weight_from"] = "sum of months"
    table.loc[~table.weight_reported & ~use_months, "weight_from"] = "none"
    table["tonnes"] = table.tonnes.where(~use_months, table.tonnes_in_months.round(3))

    table = table.rename(columns={"reporter": "exporter", "partner_code": "destination_code",
                                  "partner": "destination"})
    columns = ["year", "exporter", "destination_code", "destination", "is_country", "tonnes",
               "weight_from", "value_usd", "tonnes_in_months", "tonnes_270112"]
    return table.sort_values(["exporter", "year", "destination_code"])[columns].round(3)


def israel_table(to_israel):
    table = to_israel.rename(columns={"reporter_code": "exporter_code", "reporter": "exporter"})
    columns = ["freq", "period", "year", "month", "exporter_code", "exporter", "tonnes", "value_usd",
               "weight_reported", "weight_estimated", "source"]
    return table.sort_values(["freq", "period", "exporter_code"])[columns]


def imports_table(imports):
    columns = ["year", "partner_code", "partner", "is_country", "tonnes", "value_usd",
               "weight_reported", "weight_estimated", "source"]
    return imports.sort_values(["year", "partner_code"])[columns]


def price_flag_table(exports):
    table = exports[exports.price_flag != ""].rename(columns={"reporter": "exporter", "partner": "destination"})
    columns = ["period", "exporter", "destination", "tonnes", "value_usd", "usd_per_tonne",
               "median_price", "price_flag"]
    return table.sort_values("tonnes", ascending=False)[columns]


def cleaning_log(monthly, exports):
    no_weight = exports[~exports.weight_reported]
    flagged = exports[exports.price_flag != ""]
    steps = [
        ("rows downloaded (main dataset)", len(monthly), monthly.tonnes.where(monthly.partner_code != WORLD).sum()),
        ("left out: 'World' rows, which are totals", len(monthly) - len(exports), None),
        ("rows kept: one per exporter, month and destination", len(exports), exports.tonnes.sum()),
        ("flagged, kept: no weight reported", len(no_weight), 0),
        ("flagged, kept: weight estimated by UN Comtrade", exports.weight_estimated.sum(),
         exports.tonnes[exports.weight_estimated].sum()),
        ("flagged, kept: price far from the year's median", len(flagged), flagged.tonnes.sum()),
        ("flagged, kept: destination is not a country", (~exports.is_country).sum(),
         exports.tonnes[~exports.is_country].sum()),
    ]
    return pd.DataFrame(steps, columns=["step", "rows", "tonnes"]).round({"tonnes": 0})


# --- Checks -----------------------------------------------------------------------------

def run_checks(monthly, yearly, to_israel, imports, bituminous, exports, yearly_clean):
    pulls = {"A monthly": monthly, "B yearly": yearly, "C to Israel": to_israel,
             "D Israel imports": imports, "E yearly 270112": bituminous}
    results = []

    def check(name, problems, detail=""):
        results.append({"check": name, "result": "ok" if not len(problems) else "see detail",
                        "detail": "; ".join(map(str, problems)) or detail})

    every = pd.concat(pulls.values())
    keys = ["freq", "period", "reporter_code", "partner_code", "cmdCode", "flowCode"]
    check("no duplicate rows", [f"{name}: {n}" for name, data in pulls.items()
                                if (n := data.duplicated(keys).sum())], f"{len(every)} rows in 5 pulls")
    check("only total rows (all transport modes and customs procedures)",
          every[(every.motCode != 0) | (every.customsCode != "C00") | (every.partner2Code != 0)].source.unique())
    check("weights are in kilograms", every[~every.qtyUnitCode.isin([KILOGRAMS, NO_QUANTITY])].source.unique())
    check("every code has a name", every[every.reporter.isna() | every.partner.isna()].source.unique())
    check("no answer near the 500-row limit", [s for s, n in every.source.value_counts().items() if n > 400],
          f"largest answer: {every.source.value_counts().max()} rows")

    for name, data in (("months", monthly), ("years", yearly)):
        for column in ("tonnes", "value_usd"):
            gaps, tested, skipped = compare_with_world(data, column)
            check(f"destinations add up to World, {name}, {column}", gaps,
                  f"{tested} tested, {skipped} skipped because World has no figure")

    check("yearly rows have a weight", [
        f"{row.exporter} to {row.destination} {row.year}: {row.tonnes / 1e6:.2f} Mt taken from the months"
        for row in yearly_clean[yearly_clean.weight_from == "sum of months"].itertuples() if row.tonnes > 1000])
    check("each year equals the sum of its months (2%)", compare_year_with_months(yearly_clean), "14 tested")
    check("the same, for coal to Israel only",
          compare_year_with_months(yearly_clean[yearly_clean.destination_code == ISRAEL]), "14 tested")
    check("no missing months", missing_months(exports))
    check("large monthly rows have a weight (over 5 million dollars)", [
        f"{row.reporter} to {row.partner} {row.period}: ${row.value_usd / 1e6:.0f}m"
        for row in exports[~exports.weight_reported & (exports.value_usd > 5e6)].itertuples()])
    check("the same rows in pulls A and C agree", compare_two_pulls(exports, to_israel))
    return pd.DataFrame(results)


def compare_with_world(data, column):
    """Does the sum of the destinations match Comtrade's own total?"""
    data = data.assign(amount=data[column].fillna(0))
    world = data[data.partner_code == WORLD].set_index(["reporter", "period"]).amount
    total = data[data.partner_code != WORLD].groupby(["reporter", "period"]).amount.sum()
    both = pd.DataFrame({"world": world, "total": total})
    tested = both[both.world > 0]
    gap = tested.total / tested.world - 1
    gaps = [f"{who} {when}: {value:+.1%}" for (who, when), value in gap.items() if abs(value) > WORLD_GAP]
    return gaps, len(tested), len(both) - len(tested)


def compare_year_with_months(yearly_clean):
    total = yearly_clean.groupby(["exporter", "year"])[["tonnes", "tonnes_in_months"]].sum()
    gap = total.tonnes_in_months / total.tonnes - 1
    return [f"{who} {year}: months {value:+.1%}" for (who, year), value in gap.items() if abs(value) > YEAR_GAP]


def missing_months(exports):
    missing = []
    for exporter, periods in exports.groupby("reporter").period:
        have, last = set(periods), periods.max()
        wanted = [y * 100 + m for y in range(2019, last // 100 + 1) for m in range(1, 13) if y * 100 + m <= last]
        missing += [f"{exporter} {period}" for period in wanted if period not in have]
    return missing


def compare_two_pulls(exports, to_israel):
    """Coal to Israel was downloaded twice, with two different questions. Same answer?"""
    keys = ["reporter", "period"]
    first = exports[exports.partner_code == ISRAEL].set_index(keys).tonnes
    second = to_israel[(to_israel.freq == "M") & to_israel.reporter_code.isin([COLOMBIA, SOUTH_AFRICA])]
    second = second.set_index(keys).tonnes
    window = first[(first.index.get_level_values("period") >= 202309) & (first.index.get_level_values("period") <= 202603)]
    both = pd.DataFrame({"first": window, "second": second}).fillna(0)
    return [f"{who} {when}" for (who, when), row in both.iterrows() if abs(row["first"] - row["second"]) > 0.001]


def write(path, table):
    table.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


if __name__ == "__main__":
    main(*sys.argv[1:3])
