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

## Which gauges

Open gauges with a daily mean flow in the Environment Agency's Hydrology service. We leave out those with fewer than 25 complete winters since
1990/91, no flow after 1 December 2026, water that runs backwards (tides and structures), or a middle flow under 10 litres a second. Gaps of up to five
days are bridged in a straight line, and a winter with a longer gap is dropped.

## What it does not know

- **The weather to come.** It treats every past winter as equally likely. No seasonal forecast is used.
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
| `docs/g/*.bin` | the same winters for the web page, in the same steps |
