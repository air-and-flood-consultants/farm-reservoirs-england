# Method

## The question

A winter abstraction licence usually says: stop pumping when the river at a named gauge falls below a set flow, the hands-off flow. So the
question is how many days between now and 31 March the river will be above that line, and how much water that adds up to.

## The idea

Take every past winter at the gauge since 1990/91 and play it again from today's date. Two corrections make it fit this winter:

1. **Start from today's river.** Each past winter began the period higher or lower than the river is now. The state of the river is its lowest
   daily flow in the last ten days, because rain that has already run off says little about the weeks ahead. We take the gap between then and
   now, on a log scale.
2. **Let the gap fade.** The gap is added to the past winter on day one and shrinks day by day:

   `log flow on day k = log flow that winter on day k + keep × exp(−k / fade) × gap`

   `keep` is how much of the gap counts at all and `fade` is how many days it lasts. A chalk stream fed by groundwater has a long memory. A river
   on clay forgets in days.

That gives about 35 possible winters. Counting the days above the hands-off flow in each gives the middle outcome, the likely range (the middle 80
per cent of winters) and the chance of filling. The volume on a day is what the pump can take, and never more than the river carries above the
hands-off flow.

If `keep` is zero, this is the plain record of past winters. That is the simple method we have to beat.

## Settings

There are 25 pairs of `keep` and `fade` to choose from. Gauges are sorted into ten groups by how fast their flow changes from day to day. Each gauge
gets the pair that works best for the *other* rivers of its group, in winters up to 2013/14. Giving every river its own pair was tested as well. The
result is in `results/metrics.json` under `own_settings`: a gain too small to be worth the risk of fitting noise.

## The test

Fixed in writing before any score was seen.

- **Winters.** 2014/15 to 2025/26, twelve winters that no setting was chosen on. For each one only earlier winters are replayed, as in real use.
- **Dates.** 1 November, 1 December, 1 January and 1 February.
- **Hands-off flows.** The flows each river passes for 20, 30, 50 and 70 per cent of the year. The Agency's licensing strategies use the last three
  of these.
- **Score.** The continuous ranked probability score (CRPS), in days. It is the average miss, with credit for a narrow range when the range is right. For
  a single figure without a range it is simply the size of the miss.
- **Against.** What usually happens (the replay without the correction), and every day being like today.
- **Range of the result.** Winters are resampled, not rivers, because rivers rise and fall together: twelve winters are twelve pieces of evidence,
  however many gauges there are.
- **Dry starts.** The third of cases that start lowest for that river and date. This is judged from the start alone, never from what followed.

**Added after the first results were seen**, and so a description more than a test: the east of England (latitude 51.5 to 53.6, east of longitude −0.6,
roughly Suffolk to the Humber), the very dry starts (the lowest tenth), and on which side of the likely range the truth fell. No setting was changed because of them.

`results/metrics.json` also has the result by date, by hands-off flow and by winter, how often the likely range held, and a check of the chances:
when the tool says 70 per cent, how often does it happen?

One thing in the test is easier than real life: the usual flows of each river (the hands-off flows tested) come from the whole record, including the
test winters. They only set where the line is, and both methods get the same line.

## If the rest of the winter is dry

**The question.** How many days are left above the hands-off flow if the rain from tomorrow to 31 March is about 100%, 80% or 60% of usual? The Environment Agency's
60, 80 and 100 per cent are for the whole winter, November to March, so they are other cases.

**The rain.** Met Office HadUKP daily rain for five regions of England and Wales. Each gauge gets the region it lies in. The Met Office publishes the regions as a small picture. We
read the lines from it and tied it to nine places on the coast, which it misses by 5 km on average and 11 km at most. A gauge within 10 km of a line (14% of them) gets a warning. Usual rain is
the average of the same days in the past winters since 1990/91.

**The method.** It starts from the replayed winters of the outlook and changes two things:

1. Past winters with rain near the case count for more: `weight = exp(−0.5 × ((share − case) / width)²)`, where `share` is that winter's rain divided by usual rain.
2. The rest of the difference in rain moves the flow: `log flow on day k + pull × log(case / share) × (1 − exp(−k / lag))`.

The settings are those with the lowest error in winters up to 2013/14:

| Rivers | pull | lag, days | width |
|---|---|---|---|
| Slow | 0.5 | 40 | 0.1 |
| In between | 0.25 | 10 | 0.1 |
| Fast | 0.0 | 10 | 0.1 |

Nearly all of the gain comes from the weights. The width of 0.1 is the smallest we tried, so a smaller one might do better.

**The test.** The same twelve winters, dates and hands-off flows as above. Rules fixed in writing before any score was seen: 60% stands for winters with 50 to 70% of usual rain, 80% for 70 to
90%, 100% for 90 to 110%. Each test winter was given the case it really had, never its real share. That is hindsight.

Two measures are used, and they are not the same:

- **The miss of the middle number.** How far the middle number, as the tool prints it, was from the real number of days. This is what a reader takes from "48 days".
- **The score of the whole spread** (CRPS, as above). It also rewards a narrow range, so a line can gain in it while its middle number is no closer.

The first rule asked for at least three test winters like it in the region, and a gain in the score with the lower end of its range above zero. The results, for all regions, dates and flows together:

| | Middle number, days from what happened | The outlook's | Gain | Gain in the score |
|---|---|---|---|---|
| All cases | 11.1 | 11.4 | 2% (-7% to 11%) | 7% (-2% to 14%) |
| About 100% | 10.9 | 10.8 | -1% (-4% to 2%) | 5% (3% to 7%) |
| About 80% | 11.5 | 12.3 | 6% (-14% to 23%) | 9% (-9% to 24%) |
| About 60% (two winters) | 10.8 | 10.6 | -2% (-14% to 11%) | 1% (-14% to 16%) |

So over all of England no case has a middle number that is clearly closer than the outlook's. The likely range held 81% of the time.

- **Against plain rules on the same rain.** Usual days times the share of rain: 17.0 days from what happened, far worse. The outlook's days times the share to a power tuned on the older winters: 11.4 days, about the same as the method. In the score the method was
  9% closer than that rule.
- **The 60% case** had 2, 1, 1, 1 and 1 test winters like it in the five regions, so it is shown nowhere. In the south east, the region with two, its middle number was 14.6 days from what happened, against 12.5 for the outlook.
- **Left out.** The test winters were wet. Of all pairs of region and winter at each date, 121 of 240 had 110% of usual rain or more and belong to no case. One had less than 50%. With it counted as a 60% case the gain in the score in England is 6% (-14% to 21%), still not certain.
- **From 1 March**, scored apart: 6% (-3% to 13%) in the score. By our rule that is not enough, so the lines stop after 1 February.

**Changed after the first results.** Every change only took lines away.

1. The ranges were first drawn at random. Now they are worked out over every possible draw of the winters, which took away the south west at 100%, a case on the edge.
2. A line must also hold with the settings next to the chosen ones. That took away the north east at 80%.
3. A line must also gain in the miss of its middle number. That took away the south east and the north west at 100%: their ranges were narrower, but their middle numbers were no closer (12.0 days against 11.7, and 8.7 against 8.7).
4. A line must pass, in both measures and with at least three winters, for questions like the one asked: at that time of the winter, at that size of hands-off flow, at the two together, and on that kind of river (slow, in between, fast).
   Date and flow are the nearest tested ones. A flow above the highest or below the lowest tested one by more than half the step to the next gets no line. The south west at 80%, the only line left, passed for 1 November (used from 1 to 16 November), for the two highest
   flows, and on rivers that are neither slow nor fast. From 1 January its middle number was 7.3 days from what happened, against 7.1 for the outlook. At the flow passed for 70% of the year it was clearly worse.

The days that a shown line quotes are those of its own group: the same region, date, flow and kind of river. For the two groups that are shown they were 11.3 days against 23.8 at the flow passed 20% of the year, and 12.5 against 24.9 at the one passed 30%. Both groups pass on
their own too, over three winters each. Over slow, in between and fast rivers together the figures are 15.8 against 28.4, and 16.2 against 27.5.

Why not judge each date and flow alone? There are 240 such groups, and 88 have three winters or more. With three winters a pass only means that all three were better, which luck does one time in eight. 7 groups pass alone, 2 pass every step.

**A second look, added after these results.** It decides nothing that the tool shows. All winters since 1990/91 were cut into three blocks of twelve. For each block every setting, `keep` and `fade` too, was chosen on the
other two. Each winter was compared with all the others, also later ones, which real use cannot do.

- **The 60% case:** the middle number was 12.6 days from what happened, against 20.5 for the outlook. That is 39% closer (range 25% to 46%), and it was better in 15 of 17 winters. In the score it was 41% closer (26% to 49%). Its likely range held 71% of the time
  and not 80%, so it is too narrow.
- **The one line that is shown** (south west, 80%, early November): 15.6 days against 23.5 over 8 winters, 34% closer (8% to 48%). Two of the 8 began in 2014 or later, so six are new evidence.
- **The south west at 80% over all dates, flows and rivers:** 6% closer (-6% to 15%), not certain, which fits with showing it only early in November.

The results by region, date, flow and kind of river are in `results/metrics.json` under `rain_cases` and `rain_cases_long`.

## Which gauges

Open gauges with a daily mean flow in the Environment Agency's Hydrology service. We leave out those with fewer than 25 complete winters since
1990/91, no flow after 1 December 2026, water that runs backwards (tides and structures), or a middle flow under 10 litres a second. Gaps of up to five
days are bridged in a straight line, and a winter with a longer gap is dropped.

## What it does not know

- **The weather to come.** The outlook treats every past winter as equally likely. No seasonal forecast is used. The rain cases say what if, and give no chance for any case.
- **Climate change.** Winters since 1990 stand for this one. If winters are getting wetter or drier, the record lags behind.
- **Your licence.** Many licences have other conditions: another gauge, a daily and yearly limit, other dates, a measure other than the daily mean, or a
  groundwater level. Notices from the Environment Agency come on top.
- **Other people's pumping.** If more farms pump on the first good days, the flow at the gauge falls. Past flows only hold past pumping.
- **Whether the gauge is right today.** The latest flows are provisional. Five gauges showed no more than three different flows in the first three weeks of
  December 2026 (stuck, or below a dam). The map leaves them open; the command line tool says so when it meets one.
- **What is upstream.** Reservoir releases, sewage works and river transfers are in the record as they were, not as they may be this year.

## Files

| File | What it holds |
|---|---|
| `data/gauges.csv` | each gauge, its river, place, number of complete winters and usual flows in m³/s |
| `data/settings.csv` | `keep`, `fade` and the group from 0 (slowest) to 9 (fastest) |
| `data/winters.npz` | daily flow for each winter, as whole steps of half a per cent, stored as the change from day to day |
| `data/tests.json` | the few test results that the tool quotes |
| `data/regions.csv` | the rain region of each gauge and its distance from the nearest line between two regions, in km |
| `data/rain.npz` | daily rain of each region and past winter, in hundredths of a millimetre |
| `data/rain_tests.json` | settings of the rain cases, their test, and for which regions, dates, flows and rivers each one is shown |
| `docs/g/*.bin` | the same winters for the web page, in the same steps |
