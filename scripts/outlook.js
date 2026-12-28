// The outlook, as in src/farm_reservoirs/model.py and tool.py. tests/test_page.py checks that both give the same answer.
const LAST = 182, ML = 86.4, STEP = 0.005, FLOOR = Math.log(0.001);

// One river's file: number of winters n, n bytes (year - 1990), then for each winter 183 daily flows as 16 bit steps of half a per cent, as in data/winters.npz.
function unpack(buf) {
  const v = new DataView(buf), n = v.getUint8(0), years = [], rows = [];
  for (let i = 0; i < n; i++) years.push(1990 + v.getUint8(1 + i));
  for (let i = 0; i < n; i++) rows.push(Float64Array.from({ length: 183 }, (_, d) => v.getUint16(1 + n + (i * 183 + d) * 2, true) * STEP + FLOOR));
  return { years, rows };
}

const leap = y => (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;
// Where a date (yyyy-mm-dd) sits in the winter: 30 September is 0, 31 March is 182, 29 February counts as 28 February. Outside the season: null.
function position(iso) {
  let [y, m, d] = iso.split('-').map(Number);
  if (m === 2 && d === 29) d = 28;
  const start = m >= 9 ? y : y - 1;
  let n = Math.round((Date.UTC(y, m - 1, d) - Date.UTC(start, 8, 30)) / 864e5);
  if (m >= 3 && m <= 8 && leap(y)) n -= 1;
  return n >= 1 && n <= LAST - 7 ? n : null;
}

const state = (r, day) => { let s = Infinity; for (let d = Math.max(0, day - 9); d <= day; d++) s = Math.min(s, r[d]); return s; };
function quantile(x, q) {
  const s = [...x].sort((a, b) => a - b), k = (s.length - 1) * q, i = Math.floor(k);
  return s[i] + (k - i) * ((s[i + 1] ?? s[i]) - s[i]);
}

// river: from unpack; now and handsOff in m3/s; pump in m3 a day and need in m3, or null.
function outlook(river, day, now, handsOff, keep, fade, pump, need) {
  const h = Math.log(handsOff), start = Math.log(Math.max(now, 0.001)), days = [], usual = [], vol = [], volUsual = [];
  river.rows.forEach(r => {
    const gap = keep * (start - state(r, day));
    let a = 0, b = 0, va = 0, vb = 0;
    for (let d = day + 1; d <= LAST; d++) {
      const x = r[d] + gap * Math.exp(-(d - day) / fade);
      if (x > h) a++;
      if (r[d] > h) b++;
      if (pump) {
        va += Math.min(Math.max(Math.exp(x) - handsOff, 0) * ML * 1000, pump);
        vb += Math.min(Math.max(Math.exp(r[d]) - handsOff, 0) * ML * 1000, pump);
      }
    }
    days.push(a); usual.push(b); vol.push(va); volUsual.push(vb);
  });
  const share = f => f.filter(Boolean).length / f.length, q3 = x => [0.1, 0.5, 0.9].map(q => quantile(x, q));
  const out = { left: LAST - day, days, usual, spread: q3(days), usualSpread: q3(usual), lower: river.rows.filter(r => state(r, day) < start).length, n: river.rows.length };
  if (pump && need) Object.assign(out, { fill: share(vol.map(v => v >= need)), fillUsual: share(volUsual.map(v => v >= need)), middle: Math.min(1, quantile(vol, 0.5) / need), poor: Math.min(1, quantile(vol, 0.1) / need) });
  return out;
}

// The rain cases, as in src/farm_reservoirs/rain.py, sentence by sentence.
// rain.regions[code] = {name, tests, show, rows}: rows holds daily rain in hundredths of a millimetre for each winter since rain.first.
const RAIN_CASES = [['100', 1, 'as wet as usual, with about 100% of usual rain'], ['80', 0.8, 'dry, with about 80% of usual rain'], ['60', 0.6, 'very dry, with about 60% of usual rain']];
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

function weightedQuantile(x, w, qs) {
  const o = x.map((_, i) => i).sort((a, b) => x[a] - x[b] || w[a] - w[b]), at = [0];
  for (let i = 1; i < o.length; i++) at.push(at[i - 1] + (w[o[i]] + w[o[i - 1]]) / 2);
  const end = at[at.length - 1];
  return qs.map(q => {
    let i = 0;
    while (i < o.length - 2 && at[i + 1] / end < q) i++;
    const a = at[i] / end, b = at[i + 1] / end, f = b > a ? Math.min(1, Math.max(0, (q - a) / (b - a))) : 0;
    return x[o[i]] + f * (x[o[i + 1]] - x[o[i]]);
  });
}

function unpackRain(buf, codes) {
  const v = new Uint16Array(buf), per = v.length / codes.length / 183, out = {};
  codes.forEach((c, r) => { out[c] = Array.from({ length: per }, (_, i) => v.subarray((r * per + i) * 183, (r * per + i + 1) * 183)); });
  return out;
}

function dayAfter(iso) {
  const d = new Date(iso + 'T00:00Z');
  do d.setUTCDate(d.getUTCDate() + 1); while (d.getUTCMonth() === 1 && d.getUTCDate() === 29);
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
}

const fill = (text, words) => text.replace(/\{(\w+)\}/g, (_, k) => words[k]);

// Which of the tested flows (logs, highest first) is nearest. -1 if it is outside them by more than half the step to the next one.
function flowBand(t, h) {
  const n = t.length;
  if (h > t[0] + (t[0] - t[1]) / 2 + 1e-9 || h < t[n - 1] - (t[n - 2] - t[n - 1]) / 2 - 1e-9) return -1;
  const far = t.map(x => Math.round(Math.abs(x - h) * 1e9));
  return far.indexOf(Math.min(...far));
}

// where: {region, kind, near, flows}: the rain region's code, slow, middle or fast, whether the gauge is within 10 km of the line to the next region, and the
// flows it passes for 20, 30, 50 and 70% of the year. The words are those of rain.py, in rain.words.
function rainCases(rain, where, river, iso, now, handsOff, keep, fade) {
  const day = position(iso), R = rain.regions[where.region], s = rain.settings[where.kind], left = LAST - day, h = Math.log(handsOff), start = Math.log(Math.max(now, 0.001));
  const fell = R.rows.map(r => { let t = 0; for (let d = day + 1; d <= LAST; d++) t += r[d]; return t / 100; }), usual = fell.reduce((a, b) => a + b, 0) / fell.length;
  const share = river.years.map(y => fell[y - rain.first] / usual);
  const W = rain.words, some = n => n ? 'only ' + n : 'none', band = flowBand(where.flows.map(Math.log), h), flow = rain.flows[band];
  const date = Object.keys(rain.dates).reduce((a, b) => Math.abs(rain.dates[b] - day) < Math.abs(rain.dates[a] - day) ? b : a);
  const cases = RAIN_CASES.map(([key, part, words]) => {
    const m = R.tests[key], head = `If the rest of the winter is ${words}`, answer = day < 32 || day > 124 ? 'date' : band < 0 ? 'flow' : R.show[key][date][flow][where.kind];
    if (answer !== 'yes') return { percent: +key, shown: false, text: `${head}: not shown. ${fill(W.why[answer], { region: R.name, n: m.winters, winters: some(m.winters), winters_on_date: some(m.winters_by_date[date]), date, kind: W.kinds[where.kind] })}` };
    const w= share.map(x => Math.exp(-0.5 * ((x - part) / s.width) ** 2)), days = river.rows.map((r, i) => {
      const gap = keep * (start - state(r, day)), move = s.pull * (Math.log(part) - Math.log(Math.max(share[i], 0.2)));
      let n = 0;
      for (let d = day + 1; d <= LAST; d++) if (r[d] + gap * Math.exp(-(d - day) / fade) + move * (1 - Math.exp(-(d - day) / s.lag)) > h) n++;
      return n;
    });
    const [lo, mid, hi] = weightedQuantile(days, w, [0.1, 0.5, 0.9]).map(v => Math.floor(v + 0.5)), mm = Math.floor(usual * part / 10 + 0.5) * 10;
    const [line, other] = m.by_date_and_flow[date][flow].map(v => v.toFixed(1));
    return { percent: +key, shown: true, days: [lo, mid, hi], text: `${head} ${fill(W.shown, { mm, region: R.name, middle: mid, left, low: lo, high: hi, winters_on_date: m.winters_by_date[date], date, line, outlook: other })}` };
  });
  const any = cases.some(c => c.shown), note = (any ? '' : W.none) + fill(W.note, { since: dayAfter(iso) }) + (any ? W.hindsight + (where.near ? fill(W.near, { name: R.name }) : '') : '');
  return { region: R.name, cases, note };
}
if (typeof module !== 'undefined') module.exports = { unpack, position, outlook, quantile, rainCases, unpackRain, weightedQuantile, flowBand };
