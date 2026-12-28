# farm-reservoirs-england

**Will the river let a farm reservoir fill this winter?**

Farms in England store winter river water for summer crops. The licence says when to stop pumping: when the river at a named gauge falls below a set
flow, the hands-off flow. After a dry autumn that can shut the pumps for weeks. This tool takes your hands-off flow and today's river, and
gives the days you are likely to have before 31 March, against a usual winter, and the chance of filling the reservoir. It covers 830 gauges.

- A **farmer or farm manager** decides whether to plant a thirsty crop, buy water or cut the area.
- A **water abstractors' group or adviser** sees which rivers are behind, and by how much.
- An **engineer sizing a new reservoir** asks how often a given pump and licence would have filled it.

[Open the map and calculator](https://air-and-flood-consultants.github.io/farm-reservoirs-england/) · [Method](docs/METHOD.md) ·
[Data and licences](DATA-LICENCES.md)

## Why now

Many farm reservoirs are low after the drought of 2026. The Environment Agency's
[report of 2 November 2026](https://www.gov.uk/government/publications/drought-prospects-for-agriculture/prospects-for-refilling-agriculture-storage-reservoirs-this-winter) looks at three winters:

- With normal rain, refilling should go well in most of England, and only moderately in East Anglia, the West Midlands, Devon and Cornwall.
- With 80%, prospects are poor in those four areas and moderate in the south, the middle and the east.
- With 60%, "winter hands-off flow restrictions on licences are expected to be widespread".

The farming press took up the [worry about a dry winter](https://www.farminguk.com/news/farmers-face-2027-irrigation-bans-as-drought-fears-deepen_69405.html). The report speaks of whole regions. This tool gives an answer for one gauge
and one licence, from the river as it is now.

## What we found

River records to 21 December 2026, with 100 days left before 31 March, at the flow each river passes for half of the year:

- **19% of gauges have lost 20 or more pumping days** compared with a usual winter. In the east of England it is 34%.

We tested the outlook on twelve winters it had not seen, 2014/15 to 2025/26. The error is in days, lower is better:

| Method | Error, days |
|---|---|
| Every day like today | 31.2 |
| What usually happens | 10.6 |
| **This outlook** | **8.5** |

How much closer it is than the usual winter, with the range we would expect from other winters:

| Where and when | Gain |
|---|---|
| All cases | 20% (12% to 27%) |
| Slow rivers, fed by groundwater | 31% (19% to 41%) |
| Fast rivers | 9% (5% to 13%) |
| East of England (added later) | 28% (20% to 35%) |
| After a dry start (lowest third) | 8% (-14% to 22%) |
| After a dry start, east of England (added later) | 23% (1% to 35%) |
| After a very dry start (lowest tenth, added later) | 17% (-6% to 29%) |

"Added later" means that we chose to look at it after the first results were seen, so it describes these winters more than it tests the method.

- **After a dry start the gain is not certain**, and this winter began dry in much of the east. A range that goes below zero means the outlook could also be worse than the usual winter. In the east it
  gained on average, but not in 5 of the 12 winters. Rain decides, and nobody knows the rain months ahead.
- **It leans to the gloomy side.** When it said an even chance of pumping on at least half of the days, that happened 61% of the time. After a very dry start the winter gave more days than the likely
  range 18% of the time, and fewer 4%. The test winters were wetter than the older ones it replays. We have not corrected for that.
- **The likely range is about right.** It should hold 80% of the time. It held 85% of the time, and 78% after a very dry start.
- **Giving every river its own settings did not help.** The gain was 20% against 20%, so rivers of the same kind share them.

## If the rest of the winter is dry

For your gauge the tool also gives one line each for a rest of winter with about 100%, 80% and 60% of usual rain. **These are not the Environment Agency's cases**: its 60, 80 and 100 per cent are for
the whole winter, November to March, and ours are for the rest of it, from the date you ask. We give no chance for any of them.

A line is shown only where it was clearly closer than the outlook in test winters that really had about that much rain. That is hindsight: it tests the what-if, not whether anybody can know the rain.
It holds for 3 of 15 lines (five Met Office rain regions, three cases each). Everywhere else the tool says why it shows nothing:

| Rain region and rain | Test winters like it | Error, this line | Error, outlook | Gain |
|---|---|---|---|---|
| South east region, about 100% | 5 | 7.8 | 8.2 | 6% (4% to 8%) |
| South west region, about 80% | 6 | 6.3 | 7.7 | 18% (10% to 27%) |
| North west region, about 100% | 7 | 5.6 | 6.0 | 7% (3% to 11%) |

- **The 60% line is shown nowhere.** Only one or two of the twelve test winters were that dry in any region. In the central region, which holds most of East Anglia, no line passed.
- **A second look, added after these results**, went over every winter since 1990/91, each scored with settings chosen on other winters. There the 60% line was 41% closer than the outlook (range 26% to 49%)
  and better in 16 of 17 winters, though its likely range held 71% of the time and not 80%. In the two dry winters of the last twelve it gained nothing clear. So it looks promising, but it did not pass the rule we had set
  beforehand, and we do not show it.

## Use it

Not a programmer? The [map](https://air-and-flood-consultants.github.io/farm-reservoirs-england/) needs nothing installed. Pick your gauge and type in your licence. The rest is for whoever looks after your data.
You need [Python](https://www.python.org/downloads/) 3.10 or later and [Git](https://git-scm.com/downloads). Type the commands into a terminal (Terminal on a Mac, PowerShell on Windows).

```bash
pip install git+https://github.com/air-and-flood-consultants/farm-reservoirs-england
```

**Find your gauge**, near a postcode or by the name of the river. Your licence names the one that counts:

```bash
farm-reservoirs find "CB22 3AB"
```

**Get the outlook** for your hands-off flow, pump and the water you still need. The tool asks the Environment Agency's service for the river's flow now:

```bash
farm-reservoirs outlook 1c1e42b5-f8e3-4811-b5cc-37330e028d61 --hands-off 0.24 --pump 2000 --need 80000
```

It prints something like this:

```
Stapleford, River Granta, 2026-12-21. Hands-off flow 0.24 m3/s (20.7 Ml a day).
Lowest daily flow of the last ten days: 0.005 m3/s (Environment Agency, daily flows to 21 December 2026), lower than on this date in 29 of 31 past winters.
Days above your hands-off flow in the 100 days to 31 March: 9 (likely 1 to 26). In a usual winter: 80 (likely 5 to 100).
Chance of pumping the 80,000 m3 you still need at 2,000 m3 a day: 3%. In a usual winter: 74%.
Middle outcome: 22% of it. One winter in ten: 1% or less.
```

Then come three lines for the rain, from 1 November to 1 February. At Stapleford each says why it is not shown. For Little Puddle on the River Piddle, on 28 December 2026 with a hands-off flow of 0.154 m3/s and
the river at 0.086, one reads:

```
If the rest of the winter is dry, with about 80% of usual rain (some 240 mm in the south west region): 56 of the 93 days above your hands-off flow (likely 13 to 89). In the 6 test winters that had that much rain it was 6.3 days out on average, the outlook above 7.7.
```

Licences often give megalitres a day: add `--unit mld`. Put `--json` before the command to get every number.

### With an AI assistant

The same questions are available to Claude, ChatGPT and other assistants that can use tools through the Model Context Protocol (MCP), the common way to plug a program into an assistant:

```bash
pip install "farm-reservoirs-england[mcp] @ git+https://github.com/air-and-flood-consultants/farm-reservoirs-england"
```

Then add a local server that runs the command `farm-reservoirs-mcp`.

## What is new here

The [Environment Agency](https://www.gov.uk/government/collections/water-situation-reports-for-england) publishes monthly reports on rivers, and the UK Centre for Ecology & Hydrology a [hydrological outlook](https://hydoutuk.net/) by region and for some rivers. Replaying past
years from today's conditions is a known method in river forecasting. We did not find an open tool for England that:

1. answers in days of pumping at the hands-off flow in your own licence, and in the chance of filling;
2. publishes its test on winters it had not seen, including how little it knows after a dry start.

If you know of one, please open an issue and we will link to it.

## Limits

- **It does not forecast rain.** In the outlook every past winter counts as equally likely. The rain lines say what if, not what will be.
- **A rain region is large.** The rain at your river can differ from the region's. We read the regions from a small Met Office picture, so a line between two of them can be some 10 km out. The tool says when a gauge is that close.
- **Your licence and the Environment Agency's notices decide, not this tool.** A licence can use another gauge, another measure than the daily mean, a daily and yearly limit, or other dates.
- **It works from 1 October to 24 March.** It was tested for 1 November to 1 February.
- **Winters since 1990 stand for this one.** If the climate has moved on, the record lags behind.
- **Other pumps are not seen.** If many farms start on the same day, the river falls.
- **One river can differ from its group.** Rivers share settings by how fast they change. A river near the edge of a group could get a clearly different answer in the next one.
- **The latest flows are provisional.** The Agency can correct them.

## Build it again

Give `<folder>` as a full path, outside the repo. First put Ordnance Survey's Code-Point Open there: [DATA-LICENCES.md](DATA-LICENCES.md) says where.

```bash
pip install -e ".[build,test]"
```
```bash
python scripts/fetch_flows.py --raw <folder>
```
```bash
python scripts/fetch_rain.py --raw <folder>
```
```bash
python scripts/build_data.py --raw <folder>
```
```bash
python scripts/build_rain.py --raw <folder>
```
```bash
python scripts/evaluate.py
```
```bash
python scripts/evaluate_rain.py
```
```bash
python scripts/evaluate_rain_long.py
```
```bash
python scripts/make_map.py
```
```bash
pytest
```

The first step takes about half an hour, because the service asks for one request at a time.

## Licence

Code: Apache 2.0. Data: Open Government Licence v3.0, see [DATA-LICENCES.md](DATA-LICENCES.md). Made by [Air & Flood Consultants](https://www.airandfloodconsultants.co.uk), who write flood
risk and drainage reports.
