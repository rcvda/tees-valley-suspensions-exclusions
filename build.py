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

# ---------------------------------------------------------------------------
# COST MODEL (provisional). The cost of permanent exclusion, in three layers:
#   (A) annual AP system cost  — EXACT money, from each LA's 2024/25 Section 251
#       outturn (the PRU/AP-setting column), decomposed into local-AP vs
#       independent/out-of-area vs hospital, plus recouped base place funding
#       for the three academised boroughs;
#   (B) forward education commitment — remaining statutory pupil-years committed
#       by this year's permanent exclusions x place cost (computed live below);
#   (C) lifetime societal cost — this year's / the 19-year cohort x IPPR national
#       per-pupil estimate (a RANGE; computed live below).
#
# The s251 decomposition, the GIAS AP-provision facts and the unit-cost/IPPR
# parameters are embedded here with provenance; the exclusion counts, forward
# pupil-years, AP enrolment and lifetime totals are derived from the live DfE
# data in Pass 6. INDEPENDENT/OUT-OF-AREA placement COUNTS are PROVISIONAL,
# estimated from spend / a unit-cost band, pending FOI to Middlesbrough,
# Stockton and Darlington (requested Dec 2026). See build README / SOURCE.
COST_YEAR = "202425"
BASE_PLACE = 10000                    # DfE statutory AP base place value (per place, per year)
INDEP_UNIT = {"low": 50000, "central": 35000, "high": 25000}  # £/placement band (low count<-high £)
IPPR = {"low": 170000, "high": 370000}                        # IPPR lifetime cost per excluded pupil
# s251 2024/25 PRU/AP-setting lines (GBP), decomposed. type: maintained PRU vs AP academy.
COST_AP = {
    "DAR": {"type": "maintained", "school": "Rise Carr College", "roll": 67,
            "place": 480049, "topup": 577133, "indep": 695538, "hosp": 231762, "other": 11391},
    "HAR": {"type": "maintained", "school": "The Horizon School", "roll": 91,
            "place": 400000, "topup": 896526, "indep": 0, "hosp": 0, "other": 24433},
    "MID": {"type": "academy", "school": "River Tees Academy (3 sites)", "roll": 166,
            "place": 0, "topup": 1997707, "indep": 8111145, "hosp": 0, "other": 287321},
    "RED": {"type": "academy", "school": "Archway Academy", "roll": 75,
            "place": 0, "topup": 903929, "indep": 0, "hosp": 0, "other": 5404},
    "STO": {"type": "academy", "school": "Bishopton PRU (AP academy)", "roll": 63,
            "place": 0, "topup": 781592, "indep": 1896015, "hosp": 165000, "other": 3852},
}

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
    f_termly = rel / "exc_termly_by_geography.csv"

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
    schools = {a: {"Total": [None] * N, "primary": [None] * N,
                   "secondary": [None] * N, "special": [None] * N} for a in AREAS}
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
            schools[a]["Total"][i] = ipart(num(row["num_schools"]))
        else:
            pk = {"State-funded primary": "primary",
                  "State-funded secondary": "secondary",
                  "Special": "special"}.get(ph)
            if pk:
                phase[a][pk]["rate"][i] = rnd(num(row["susp_rate"]))
                phase[a][pk]["num"][i] = ipart(num(row["suspension"]))
                phase[a][pk]["den"][i] = ipart(num(row["headcount"]))
                schools[a][pk][i] = ipart(num(row["num_schools"]))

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
            chars[grp][a] = {lab: {"rate": [None] * N, "num": [None] * N, "den": [None] * N,
                                   "perm_rate": [None] * N, "perm_num": [None] * N}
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
        cell["perm_rate"][i] = rnd(num(row["perm_excl_rate"]), 2)
        cell["perm_num"][i] = ipart(num(row["perm_excl"]))

    # ---- Pass 3: reasons (3 families), Total phase; two eras + basis flag ----
    reasons = {"families": FAM_ORDER, "basis": [None] * N}
    for a in AREAS:
        reasons[a] = {"pct": {f: [None] * N for f in FAM_ORDER},
                      "num": {f: [None] * N for f in FAM_ORDER},
                      "all": [None] * N,
                      "perm_pct": {f: [None] * N for f in FAM_ORDER},
                      "perm_num": {f: [None] * N for f in FAM_ORDER},
                      "perm_all": [None] * N}

    def ingest_reasons(path, basis):
        for row in read(path):
            tp = row["time_period"]
            if tp not in yidx or row["education_phase"] != "Total":
                continue
            a = area_of(row)
            if a is None:
                continue
            i = yidx[tp]
            reasons["basis"][i] = basis
            for pfx, akey, nkey, pkey in (("susp_", "all", "num", "pct"),
                                          ("perm_", "perm_all", "perm_num", "perm_pct")):
                allc = num(row.get(pfx + "all"))
                if not allc:
                    continue
                reasons[a][akey][i] = ipart(allc)
                for fam in FAM_ORDER:
                    tot = 0.0
                    ok = False
                    for k in FAM[fam]:
                        v = num(row.get(pfx + k))
                        if v is not None:
                            tot += v
                            ok = True
                    if ok:
                        reasons[a][nkey][fam][i] = ipart(tot)
                        reasons[a][pkey][fam][i] = rnd(tot / allc * 100)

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

    # ---- Pass 5: termly (within-year) — Autumn/Spring/Summer, from exc_termly_by_geography ----
    TERMS = ["Autumn term", "Spring term", "Summer term"]
    t_years_set = set()
    if f_termly.exists():
        for row in read(f_termly):
            if row["education_phase"] == "Total" and area_of(row) and row["time_identifier"] in TERMS:
                t_years_set.add(row["time_period"])
    t_years_tp = sorted(t_years_set)
    t_years = [yr_label(tp) for tp in t_years_tp]
    tyidx = {tp: i for i, tp in enumerate(t_years_tp)}
    TN = len(t_years)
    termly = {"years": t_years, "terms": TERMS}
    for a in AREAS:
        termly[a] = {t: {"susp_rate": [None] * TN, "susp_num": [None] * TN, "den": [None] * TN,
                         "perm_rate": [None] * TN, "perm_num": [None] * TN,
                         "one_plus_rate": [None] * TN, "one_plus_num": [None] * TN} for t in TERMS}
    if f_termly.exists():
        for row in read(f_termly):
            if row["education_phase"] != "Total":
                continue
            t = row["time_identifier"]
            tp = row["time_period"]
            if t not in TERMS or tp not in tyidx:
                continue
            a = area_of(row)
            if a is None:
                continue
            i = tyidx[tp]
            c = termly[a][t]
            c["susp_rate"][i] = rnd(num(row["susp_rate"]))
            c["susp_num"][i] = ipart(num(row["suspension"]))
            c["den"][i] = ipart(num(row["headcount"]))
            c["perm_rate"][i] = rnd(num(row["perm_excl_rate"]), 2)
            c["perm_num"][i] = ipart(num(row["perm_excl"]))
            c["one_plus_rate"][i] = rnd(num(row["one_plus_susp_rate"]))
            c["one_plus_num"][i] = ipart(num(row["one_plus_susp"]))

    # ---- Pass 6: cost of permanent exclusion (provisional) ----
    ci = yidx.get(COST_YEAR, N - 1)
    # AP enrolment (headcount) per borough, from exc_ap_nat_reg_la (AP-settings view)
    ap_enrol = {b: None for b in BOR}
    f_ap = rel / "exc_ap_nat_reg_la.csv"
    if f_ap.exists():
        for row in read(f_ap):
            if (row["time_period"] == COST_YEAR and row["geographic_level"] == "Local authority"
                    and row["education_phase"] == "Alternative Provision"):
                a = area_of({"geographic_level": "Local authority", "new_la_code": row["new_la_code"]})
                if a in BOR:
                    ap_enrol[a] = ipart(num(row["headcount"]))
    # forward statutory pupil-years committed by COST_YEAR permanent exclusions
    def _yrN(ch):
        ch = ch.lower()
        if "below" in ch:
            return 1
        if "above" in ch or "unclassified" in ch:
            return None
        import re as _re
        m = _re.search(r"(\d+)", ch)
        return int(m.group(1)) if m else None
    pupil_years = {b: 0.0 for b in BOR}
    for row in read(f_char):
        if (row["time_period"] != COST_YEAR or row["education_phase"] != "Total"
                or row["characteristic_group"] != "Year group"):
            continue
        a = area_of(row)
        if a not in BOR:
            continue
        nN = _yrN(row["characteristic"])
        v = num(row["perm_excl"])
        if nN is not None and v is not None:
            pupil_years[a] += v * max(0, 11 - nN)

    def _ippr(n):
        return None if n is None else {"low": int(round(n)) * IPPR["low"], "high": int(round(n)) * IPPR["high"]}

    cost = {
        "meta": {
            "year": yr_label(COST_YEAR), "provisional": True,
            "base_place": BASE_PLACE, "indep_unit": INDEP_UNIT, "ippr": IPPR,
            "foi": {"authorities": ["Middlesbrough", "Stockton-on-Tees", "Darlington"],
                    "requested": "December 2026",
                    "what": "independent / out-of-area AP placement counts (s251 lines 1.2.3 / 1.2.7)"},
            "sources": [
                "DfE Section 251 outturn 2024/25 (PRU/AP-setting column)",
                "DfE Get Information About Schools (GIAS), establishment register",
                "DfE AP census (AP enrolment) via Suspensions & permanent exclusions release",
                "IPPR, Making the Difference (2017) — lifetime cost per permanently excluded pupil",
            ],
        },
        "ap": {}, "annual": {}, "indep_est": {}, "excl": {}, "cumulative": {},
    }
    agg = {k: 0 for k in ("local", "indep", "hosp", "other", "base", "total",
                          "perm", "pyears", "cum_perm")}
    for b in BOR:
        s = COST_AP[b]
        enrol = ap_enrol[b] or 0
        local = s["place"] + s["topup"]
        base = enrol * BASE_PLACE if s["type"] == "academy" else 0
        total = local + s["indep"] + s["hosp"] + s["other"] + base
        per_place = round((local + base) / enrol) if enrol else None
        cost["ap"][b] = {"type": s["type"], "school": s["school"], "roll": s["roll"], "enrol": enrol}
        cost["annual"][b] = {"local": local, "indep": s["indep"], "hosp": s["hosp"],
                             "other": s["other"], "base": base, "total": total,
                             "per_place_local": per_place}
        if s["indep"] > 0:
            cost["indep_est"][b] = {"spend": s["indep"],
                                    "low": round(s["indep"] / INDEP_UNIT["low"]),
                                    "central": round(s["indep"] / INDEP_UNIT["central"]),
                                    "high": round(s["indep"] / INDEP_UNIT["high"])}
        perm = headline["perm"]["num"][b][ci]
        py = round(pupil_years[b])
        cum_perm = sum(v for v in headline["perm"]["num"][b] if v is not None)
        cost["excl"][b] = {
            "perm": perm, "pupil_years": py,
            "fwd_base": py * BASE_PLACE, "fwd_allin": py * (BASE_PLACE + 12000),
            "lifetime": _ippr(perm),
        }
        cost["cumulative"][b] = {"perm": cum_perm, "lifetime": _ippr(cum_perm)}
        agg["local"] += local; agg["indep"] += s["indep"]; agg["hosp"] += s["hosp"]
        agg["other"] += s["other"]; agg["base"] += base; agg["total"] += total
        agg["perm"] += (perm or 0); agg["pyears"] += py; agg["cum_perm"] += cum_perm
    cost["annual"]["TV"] = {"local": agg["local"], "indep": agg["indep"], "hosp": agg["hosp"],
                            "other": agg["other"], "base": agg["base"], "total": agg["total"],
                            "per_place_local": None}
    cost["excl"]["TV"] = {"perm": agg["perm"], "pupil_years": agg["pyears"],
                          "fwd_base": agg["pyears"] * BASE_PLACE,
                          "fwd_allin": agg["pyears"] * (BASE_PLACE + 12000),
                          "lifetime": _ippr(agg["perm"])}
    cost["cumulative"]["TV"] = {"perm": agg["cum_perm"], "lifetime": _ippr(agg["cum_perm"]),
                                "years": years[0] + "–" + years[N - 1]}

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
        "schools": schools,
        "reasons": reasons,
        "characteristics": chars,
        "days": days,
        "termly": termly,
        "cost": cost,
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
