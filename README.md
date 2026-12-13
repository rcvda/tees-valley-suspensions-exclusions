# Tees Valley Suspensions & Exclusions — a living dataset

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25157050.svg)](https://doi.org/10.5281/zenodo.25157050)

The figures and boundaries behind RCVDA's **suspensions & exclusions** dashboard for the five Tees
Valley local authorities (Darlington, Hartlepool, Middlesbrough, Redcar & Cleveland, Stockton-on-Tees):
suspension and permanent-exclusion rates, the share of pupils suspended at least once, reasons,
breakdowns by phase, sex, free school meals and SEN, and days of learning lost.

This repo is the live source the
[`rcvda-suspensions-exclusions`](https://github.com/rcvda/rcvda-suspensions-exclusions) WordPress plugin
reads over the jsDelivr CDN
(`cdn.jsdelivr.net/gh/rcvda/tees-valley-suspensions-exclusions@main/…`), with a bundled copy inside the
plugin as a fallback.

## Files

- `data/suspensions-exclusions-data.json` — the **year-aware** dashboard payload. `meta` carries the
  full `years` array (2006/07 onward) and `latest_index`; every panel is indexed by year and carries
  **both counts and rates** for the five boroughs, the North East region and England — `headline`
  (suspension / permanent-exclusion / one-plus, each as `rate` + `num` + `den`), `rank`, `phase`,
  `reasons` (three families, with a per-year single/multiple-reason `basis` flag for the 2019/20
  methodology break), `characteristics` (sex, FSM, SEN) and `days` (learning lost, from 2013/14). GSS
  codes for each borough are in `meta.gss`.
- `data/geo/tv-boroughs.geojson` — the five Local Authority District boundaries, keyed on the ONS GSS
  code (`LAD26CD`) so the choropleth joins by code, not by name.
- `build.py` — the reproducible builder: reads the DfE release from the canonical RCVDA Data store and
  writes `data/suspensions-exclusions-data.json`. The raw DfE CSVs (one ~140 MB) stay out of this repo.

## Provenance

All figures are from the DfE *Suspensions and permanent exclusions in England* release (local-authority
tables), latest year, under the Open Government Licence v3.0. Rates are DfE definitions: the suspension
rate is suspensions as a percentage of pupil headcount; the permanent-exclusion rate is permanent
exclusions as a percentage of headcount; the one-plus-suspension rate is the percentage of pupils
suspended at least once. Boundaries are ONS Local Authority Districts (GSS-keyed), OGL v3.0.

## How it updates

These are periodic official releases, not a weekly feed. The DfE *Suspensions and permanent
exclusions in England* release restates the whole back-series (2006/07 → latest) in every annual
edition, so the latest full-year release alone holds the entire time series — there is no need to
stitch editions together. On a new release, point `build.py` at the new release's `data/` folder and
re-run it (`python3 build.py --release-dir /path/to/<new release>/data`), then commit the regenerated
JSON. jsDelivr caches `main` for up to ~12h, so the dashboard picks up a change within half a day of a
push (purge the file to force it sooner).

## Licensing

- **Data** (everything under `data/`): Creative Commons Attribution 4.0 International (CC BY 4.0) — see
  `data/LICENSE`. Underlying DfE source data are Crown copyright, available under the Open Government
  Licence v3.0.
- **Any code** added later (refresh scripts): MIT — see `LICENSE`.

Please cite as in `CITATION.cff`.
