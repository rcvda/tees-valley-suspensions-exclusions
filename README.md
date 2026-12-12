# Tees Valley Suspensions & Exclusions — a living dataset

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

- `data/suspensions-exclusions-data.json` — the dashboard payload: `meta`, `headline` (latest-year
  rates and counts by borough with England / North East references and the national rank), `by_year`
  (suspension-rate trend), `by_phase`, `reasons` (three families), `characteristics` (sex, FSM, SEN)
  and `days` (learning lost). GSS codes for each borough are in `meta.gss`.
- `data/geo/tv-boroughs.geojson` — the five Local Authority District boundaries, keyed on the ONS GSS
  code (`LAD26CD`) so the choropleth joins by code, not by name.

## Provenance

All figures are from the DfE *Suspensions and permanent exclusions in England* release (local-authority
tables), latest year, under the Open Government Licence v3.0. Rates are DfE definitions: the suspension
rate is suspensions as a percentage of pupil headcount; the permanent-exclusion rate is permanent
exclusions as a percentage of headcount; the one-plus-suspension rate is the percentage of pupils
suspended at least once. Boundaries are ONS Local Authority Districts (GSS-keyed), OGL v3.0.

## How it updates

Each new DfE suspensions/exclusions release is folded into `data/suspensions-exclusions-data.json`
(there is no weekly runner — these are periodic official releases). jsDelivr caches `main` for up to
~12h, so the dashboard picks up a change within half a day of a push.

## Licensing

- **Data** (everything under `data/`): Creative Commons Attribution 4.0 International (CC BY 4.0) — see
  `data/LICENSE`. Underlying DfE source data are Crown copyright, available under the Open Government
  Licence v3.0.
- **Any code** added later (refresh scripts): MIT — see `LICENSE`.

Please cite as in `CITATION.cff`.
