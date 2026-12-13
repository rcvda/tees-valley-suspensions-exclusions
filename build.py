#!/usr/bin/env python3
"""Build the Tees Valley suspensions & exclusions dashboard payload.

Reads the DfE "Suspensions and permanent exclusions in England" release
(local-authority tables) from the canonical RCVDA Data store and emits the
year-aware JSON the rcvda-suspensions-exclusions dashboard reads.

The DfE release restates the whole back-series (2006/07 -> latest) in every
annual release, so the latest full-year release alone holds the full time
series. Run on a new release by pointing --release-dir at the new release's
data/ folder; the default is the canonical Data-store path on Peter's Mac.

Only the small derived JSON is committed to this public repo; the raw DfE
CSVs (one is ~140MB) stay out of version control (see .gitignore).

Usage:
    python3 build.py                 # uses the default canonical release
    python3 build.py --release-dir /path/to/other/release/data
"""
import csv, json, argparse, sys, datetime
from pathlib import Path

# Canonical DfE release on Peter's Mac (the latest full-year release).
DEFAULT_RELEASE = Path(
    "/Users/peterneal/Library/CloudStorage/OneDrive-RCVDA-RCVDA/Data/"
    "Department for Education (DfE)/Suspensions and Exclusions/"
    "2024-25 Suspensions and Permanent Exclusions/data"
)

OUT = Path(__file__).resolve().parent / "data" / "suspensions-exclusions-data.json"

BOR = ["DAR", "HAR", "MID", "RED", "STO"]
AREAS = BOR + ["NE", "ENG"]
GSS = {"DAR": "E06000005", "HAR": "E06000001", "MID": "E06000002",
       "RED": "E06000003", "STO": "E06000004"}
CODE_BOR = {v: k for k, v in GSS.items()}
NAMES = {"DAR": "Darlington", "HAR": "Hartlepool", "MID": "Middlesbrough",
         "RED": "Redcar & Cleveland", "STO": "Stockton-on-Tees"}
SPOTLIGHT = "RED"

PHASE_SRC = {"primary": "State-funded primary",
             "secondary": "State-funded secondary",
             "special": "Special"}
PHASE_ORDER = ["primary", "secondary", "special"]

# Reason families (DfE up-to-17 reasons grouped into three).
FAM = {
    "Disruptive behaviour": ["persistent_disruptive"],
    "Violence & abuse": ["physical_pupils", "physical_adult", "verbal_pupil",
                         "verbal_adult", "bullying", "racist_abuse",
                         "sexual_misconduct", "abuse_disability",
                         "abuse_sex_gender", "offensive_weapon"],
    "Other": ["drug_alcohol", "damage", "theft", "media_technology",
              "public_health", "other"],
}
FAM_ORDER = ["Disruptive behaviour", "Violence & abuse", "Other"]


def num(x):
    """DfE cell -> float or None (suppression codes c/x/z/low/: and blanks)."""
    if x is None:
        return None
    s = str(x).replace(",", "").strip()
    if s == "" or s.lower() in ("c", "x", "z", "k", "low", ":", "n/a", "na", ".."):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def rnd(v, d=1):
    return None if v is None else round(v, d)


def ipart(v):
    return None if v is None else int(round(v))


def yr_label(tp):
    """'202425' -> '2024/25'."""
    tp = str(tp)
    return tp[:4] + "/" + tp[4:]


def area_of(row):
    """Return the AREA code for a row, or None if not one we track."""
    lvl = row["geographic_level"]
    if lvl == "National":
        return "ENG"
    if lvl == "Regional":
        return "NE" if row.get("region_name") == "North East" else None
    if lvl == "Local authority":
        return CODE_BOR.get(row.get("new_la_code"))
    return None


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        yield from csv.DictReader(fh)


def blank_series(years):
    return {a: [None] * len(years) for a in AREAS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--release-dir", type=Path, default=DEFAULT_RELEASE)
    args = ap.parse_args()
    rel = args.release_dir
    if not rel.exists():
        sys.exit("Release dir not found: %s" % rel)

    f_main = rel / "exc_nat_region_la.csv"
    f_char = rel / "exc_char_subset.csv"
    f_rmul = rel / "exc_multiple_reasons.csv"
    f_rsng = rel / "exc_single_reason_to1920.csv"
    f_days = rel / "exc_av_days_missed_susp.csv"

    # ---- Pass 1: headline + phase + the year spine, from exc_nat_region_la ----
    years_set = set()
    for row in read(f_main):
        if row["education_phase"] == "Total" and area_of(row):
            years_set.add(row["time_period"])
    years_tp = sorted(years_set)                       # e.g. ['200607', ...]
    years = [yr_label(tp) for tp in years_tp]
    yidx = {tp: i for i, tp in enumerate(years_tp)}
    N = len(years)

    headline = {
        "susp": {"rate": blank_series(years), "num": blank_series(years), "den": blank_series(years)},
        "perm": {"rate": blank_series(years), "num": blank_series(years), "den": blank_series(years)},
        "one_plus": {"rate": blank_series(years), "num": blank_series(years), "den": blank_series(years)},
    }
    phase = {"order": PHASE_ORDER}
    for a in AREAS:
        phase[a] = {p: {"rate": [None] * N, "num": [None] * N, "den": [None] * N} for p in PHASE_ORDER}
    # rank of each borough's suspension rate among all LAs, per year
    rank = {a: [None] * N for a in BOR}
    la_n = [None] * N
    la_rates = {tp: [] for tp in years_tp}             # (code, susp_rate) per LA per year

    for row in read(f_main):
        tp = row["time_period"]
        if tp not in yidx:
            continue
        i = yidx[tp]
        ph = row["education_phase"]
        a = area_of(row)
        # collect all-LA rates for ranking (Total phase)
        if ph == "Total" and row["geographic_level"] == "Local authority":
            sr = num(row["susp_rate"])
            if sr is not None:
                la_rates[tp].append((row["new_la_code"], sr))
        if a is None:
            continue
        if ph == "Total":
            headline["susp"]["rate"][a][i] = rnd(num(row["susp_rate"]))
            headline["susp"]["num"][a][i] = ipart(num(row["suspension"]))
            headline["susp"]["den"][a][i] = ipart(num(row["headcount"]))
            headline["perm"]["rate"][a][i] = rnd(num(row["perm_excl_rate"]), 2)
            headline["perm"]["num"][a][i] = ipart(num(row["perm_excl"]))
            headline["perm"]["den"][a][i] = ipart(num(row["headcount"]))
            headline["one_plus"]["rate"][a][i] = rnd(num(row["one_plus_susp_rate"]))
            headline["one_plus"]["num"][a][i] = ipart(num(row["one_plus_susp"]))
            headline["one_plus"]["den"][a][i] = ipart(num(row["headcount"]))
        else:
            pk = {"State-funded primary": "primary",
                  "State-funded secondary": "secondary",
                  "Special": "special"}.get(ph)
            if pk:
                phase[a][pk]["rate"][i] = rnd(num(row["susp_rate"]))
                phase[a][pk]["num"][i] = ipart(num(row["suspension"]))
                phase[a][pk]["den"][i] = ipart(num(row["headcount"]))

    for tp, i in yidx.items():
        rows = la_rates[tp]
        if not rows:
            continue
        la_n[i] = len(rows)
        ordered = sorted(rows, key=lambda x: x[1], reverse=True)
        pos = {code: n + 1 for n, (code, _) in enumerate(ordered)}
        for b in BOR:
            rank[b][i] = pos.get(GSS[b])

    # ---- Pass 2: characteristics (sex / FSM / SEN), Total phase, from subset ----
    CH = {
        "sex": {"labels": ["Male", "Female"], "keys": ["Sex male", "Sex female"]},
        "fsm": {"labels": ["FSM-eligible", "Not eligible"],
                "keys": ["FSM - Eligible", "FSM - Not eligible"]},
        "sen": {"labels": ["EHC plan", "SEN support", "No identified SEN"],
                "keys": ["EHC plan", "SEN support", "No identified SEN"]},
    }
    chars = {}
    for grp, spec in CH.items():
        chars[grp] = {"labels": spec["labels"]}
        for a in AREAS:
            chars[grp][a] = {lab: {"rate": [None] * N, "num": [None] * N, "den": [None] * N}
                             for lab in spec["labels"]}
    key_to = {}
    for grp, spec in CH.items():
        for lab, k in zip(spec["labels"], spec["keys"]):
            key_to[(grp, k)] = lab
    grp_of = {"Sex": "sex", "FSM": "fsm", "SEN provision": "sen"}

    for row in read(f_char):
        tp = row["time_period"]
        if tp not in yidx or row["education_phase"] != "Total":
            continue
        grp = grp_of.get(row["characteristic_group"])
        if not grp:
            continue
        lab = key_to.get((grp, row["characteristic"]))
        if not lab:
            continue
        a = area_of(row)
        if a is None:
            continue
        i = yidx[tp]
        cell = chars[grp][a][lab]
        cell["rate"][i] = rnd(num(row["susp_rate"]))
        cell["num"][i] = ipart(num(row["suspension"]))
        cell["den"][i] = ipart(num(row["headcount"]))

    # ---- Pass 3: reasons (3 families), Total phase; two eras + basis flag ----
    reasons = {"families": FAM_ORDER, "basis": [None] * N}
    for a in AREAS:
        reasons[a] = {"pct": {f: [None] * N for f in FAM_ORDER},
                      "num": {f: [None] * N for f in FAM_ORDER},
                      "all": [None] * N}

    def ingest_reasons(path, basis):
        for row in read(path):
            tp = row["time_period"]
            if tp not in yidx or row["education_phase"] != "Total":
                continue
            a = area_of(row)
            if a is None:
                continue
            i = yidx[tp]
            allc = num(row.get("susp_all"))
            reasons["basis"][i] = basis
            if not allc:
                continue
            reasons[a]["all"][i] = ipart(allc)
            for fam in FAM_ORDER:
                tot = 0.0
                ok = False
                for k in FAM[fam]:
                    v = num(row.get("susp_" + k))
                    if v is not None:
                        tot += v
                        ok = True
                if ok:
                    reasons[a]["num"][fam][i] = ipart(tot)
                    reasons[a]["pct"][fam][i] = rnd(tot / allc * 100)

    if f_rsng.exists():
        ingest_reasons(f_rsng, "single")     # to 2019/20 — one reason per suspension
    if f_rmul.exists():
        ingest_reasons(f_rmul, "multiple")   # 2020/21 on — multiple reasons per suspension

    # ---- Pass 4: days of learning lost (from 2013/14) ----
    days = {}
    for a in AREAS:
        days[a] = {"avg_days": [None] * N, "avg_num": [None] * N,
                   "total_days": [None] * N, "pupils": [None] * N}
    for row in read(f_days):
        tp = row["time_period"]
        if tp not in yidx or row["education_phase"] != "Total":
            continue
        a = area_of(row)
        if a is None:
            continue
        i = yidx[tp]
        days[a]["avg_days"][i] = rnd(num(row["average_days_missed_susp"]))
        days[a]["avg_num"][i] = rnd(num(row["average_number_susp"]))
        days[a]["total_days"][i] = ipart(num(row["number_days_susp"]))
        days[a]["pupils"][i] = ipart(num(row["one_plus_susp"]))

    latest = N - 1
    out = {
        "meta": {
            "title": "Tees Valley suspensions & exclusions dashboard data",
            "generated": datetime.date.today().isoformat(),
            "release": years[latest],
            "years": years,
            "latest_index": latest,
            "areas": AREAS,
            "boroughs": BOR,
            "borough_names": NAMES,
            "gss": GSS,
            "spotlight": SPOTLIGHT,
            "source": "DfE Suspensions and permanent exclusions in England, " + years[latest],
        },
        "headline": headline,
        "rank": {"pos": rank, "la_n": la_n},
        "phase": phase,
        "reasons": reasons,
        "characteristics": chars,
        "days": days,
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write("\n")
    size = OUT.stat().st_size
    print("Wrote %s  (%d years %s..%s, %d areas, %.0f KB)" %
          (OUT, N, years[0], years[latest], len(AREAS), size / 1024))


if __name__ == "__main__":
    main()
