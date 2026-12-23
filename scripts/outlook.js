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
if (typeof module !== 'undefined') module.exports = { unpack, position, outlook, quantile };
