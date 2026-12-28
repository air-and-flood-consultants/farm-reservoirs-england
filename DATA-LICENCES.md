# Data, licences and attribution

The code is Apache 2.0. The tables in `data/` and the files in `docs/g/` are made from the open data below and are published under the same
terms, which allow commercial use with attribution. None needs an account or a key.

| Data | Publisher | Licence | Used for |
|---|---|---|---|
| [Daily mean river flow](https://environment.data.gov.uk/hydrology/), October 1990 to 21 December 2026, downloaded 23 December 2026 | Environment Agency | [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/), as each answer of the service states | everything |
| The same service, when you ask for an outlook | Environment Agency | Open Government Licence v3.0 | the river's flow now |
| [HadUKP daily rain](https://www.metoffice.gov.uk/hadobs/hadukp/data/download.html) for five regions of England and Wales, and the map of the regions, downloaded 28 December 2026 | Met Office Hadley Centre | [Open Government Licence](https://www.metoffice.gov.uk/hadobs/hadukp/terms_and_conditions.html): "HadUKP data are freely available for use under Open Government License" | the rain cases. The winters 1990/91 to 2025/26 are kept |
| [Code-Point Open](https://www.ordnancesurvey.co.uk/products/code-point-open), November 2026 | Ordnance Survey | Open Government Licence v3.0 | finding gauges near a postcode. Only the middle of each postcode sector is kept |

Attribution to keep if you reuse the tables:

> Uses Environment Agency data from the Hydrology data service, © Environment Agency copyright and database right 2026. Contains OS data
> © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026. Contains National
> Statistics data © Crown copyright and database right 2026. Licensed under the Open Government Licence v3.0. Contains Met Office HadUKP
> data, www.metoffice.gov.uk/hadobs, © Crown copyright, licensed under the Open Government Licence.

The Met Office asks users of HadUKP to cite: Alexander, L.V. and Jones, P.D. (2001), Updated precipitation series for the U.K. and discussion of
recent extremes, Atmospheric Science Letters, doi:10.1006/asle.2001.0025.

The map page draws its background from OpenStreetMap tiles, © OpenStreetMap contributors. No OpenStreetMap data is in the tables or the
results.

**What leaves your computer.** The tool asks the Environment Agency's service for the recent flow at one gauge. Your hands-off flow, pump rate and
volume are never sent anywhere. Give `--flow` and nothing is sent at all.

## Where the build script looks for the downloads

```
rivers/stations.json, rivers/flow/   written by scripts/fetch_flows.py, about half an hour, one request at a time as the service asks
rain/                                written by scripts/fetch_rain.py, a few seconds
os/codepo/                           Code-Point Open, CSV version, unzipped
```
