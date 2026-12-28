"""Write docs/index.html, the map page, and docs/g/, one small file for each river gauge.

    python scripts/make_map.py
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from farm_reservoirs import rain, tables  # noqa: E402
from farm_reservoirs.model import SEASON_LAST, replay, state  # noqa: E402
from page import SEQUENTIAL, bars, legend, render, table  # noqa: E402

LEVELS = {"q30": "flow passed 30% of the year", "q50": "flow passed half the year", "q70": "flow passed 70% of the year"}
EXAMPLE = "1c1e42b5-f8e3-4811-b5cc-37330e028d61"  # River Granta at Stapleford
CLASSES = ((40, "40 or more days fewer"), (20, "20 to 39 fewer"), (10, "10 to 19 fewer"), (4, "4 to 9 fewer"), (-999, "as usual, or more"))


def pack(past, years) -> bytes:
    """Complete winters in the same steps as data/winters.npz, so that the page and the tool count the same days."""
    code = np.round((past - np.log(tables.FLOOR)) / tables.STEP).astype("<u2")
    return bytes([len(years)]) + bytes(int(y) - 1990 for y in years) + code.tobytes()


def main():
    g, m = tables.gauges(), json.loads((ROOT / "results/metrics.json").read_text())
    where, tests = tables.regions(), tables.rain_tests()
    codes = list(tests["names"])
    fell = np.array([np.round(tables.rain(c)[0] * 100) for c in codes]).astype("<u2")
    rain_data = {"settings": tests["settings"], "first": tables.rain(codes[0])[1], "codes": codes, "data": base64.b64encode(fell.tobytes()).decode(), "dates": tests["dates"], "flows": tests["flows"],
                 "words": {"why": rain.WHY_NOT, "kinds": rain.KINDS, "shown": rain.SHOWN, "none": rain.NONE, "note": rain.NOT_THEIRS, "hindsight": rain.HINDSIGHT, "near": rain.NEAR},
                 "regions": {c: {"name": tests["names"][c], "tests": tests["tests"][c], "show": tests["show"][c]} for c in codes}}
    (ROOT / "docs/g").mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "docs/g").glob("*.bin"):
        f.unlink()
    points, rows, size, lasts = [], [], 0, []
    for i, (gid, r) in enumerate(g.iterrows()):
        a, first = tables.winters(i)
        ok = np.isfinite(a).all(1)
        past, years = a[ok], first + np.flatnonzero(ok)
        b = pack(past, years)
        (ROOT / f"docs/g/{gid}.bin").write_bytes(b)
        size += len(b)
        if gid == EXAMPLE:
            example = base64.b64encode(b).decode()
        run = a[-1]  # the winter that is running
        day = int(np.flatnonzero(np.isfinite(run)).max(initial=-1))
        lately = run[max(0, day - 20) : day + 1]
        stuck = len(np.unique(np.round(lately[np.isfinite(lately)], 4))) <= 3  # a gauge that hardly moves in three weeks is stuck or below a dam
        if day < 70 or stuck or not np.isfinite(run[day - 9 : day + 1]).all():
            now, res = None, {}
        else:
            lasts.append(day)
            now = float(state(run, day))
            x = replay(past, now, day, r.keep, r.fade)
            res = {q: (int(np.median((x > np.log(r[q])).sum(1)) + 0.5), int(np.median((past[:, day + 1 :] > np.log(r[q])).sum(1)) + 0.5)) for q in LEVELS}
        points.append([gid, r["name"], r.river if isinstance(r.river, str) else "", round(r.lat, 4), round(r.lon, 4), r.keep, r.fade, r.q30, r.q50, r.q70, None if now is None else round(float(np.exp(now)), 4), day,
                       *[v for q in LEVELS for v in (res.get(q) or (None, None))], r.q95,
                       "slow" if r.kind < 3 else "fast" if r.kind > 6 else "middle", where.region[gid], int(where.km_to_line[gid] < 10), r.q20])
        if res:
            rows.append((r["name"], r.river if isinstance(r.river, str) else "", *res["q50"], res["q50"][1] - res["q50"][0], r.lat, r.lon, float((state(past, day) < now).mean())))
    when = int(np.median(lasts))
    date = dt.date(2026, 9, 30) + dt.timedelta(days=when)
    left = SEASON_LAST - when
    east = [x for x in rows if 51.5 < x[5] < 53.6 and x[6] > -0.6]
    dry_now = float(np.mean([x[7] <= 1 / 3 for x in east]))
    short = lambda s: float(np.mean([x[4] >= 20 for x in s]))  # noqa: E731
    js = (ROOT / "scripts/outlook.js").read_text().split("if (typeof module")[0] + """
const C=%s,CUT=%s,$=i=>document.getElementById(i),LV={q30:12,q50:14,q70:16},P=DATA.points,b64=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer;
const cls=(p,q)=>{const a=p[LV[q]],b=p[LV[q]+1];if(a===null)return -1;const f=b-a;return CUT.findIndex(c=>f>=c)};
const col=k=>k<0?'#fff':C[C.length-1-k];
const label=p=>p[1]+(p[2]?', '+p[2]:'');
const dots=P.map((p,i)=>L.circleMarker([p[3],p[4]],{radius:5,color:'#5c5c5c',weight:.6,fillOpacity:.95}).bindTooltip(()=>{const q=$('layer').value;
 return tip(p[LV[q]]===null?{[label(p)]:'no recent flow we can trust'}:{'Gauge':label(p),'Days above that flow to 31 March, middle outlook':p[LV[q]],'In a usual winter':p[LV[q]+1]})}).on('click',()=>choose(i)).addTo(map));
const RAIN=DATA.rain,fallen=unpackRain(b64(RAIN.data),RAIN.codes);RAIN.codes.forEach(c=>RAIN.regions[c].rows=fallen[c]);
const paint=()=>{const q=$('layer').value;dots.forEach((d,i)=>d.setStyle({fillColor:col(cls(P[i],q))}))};
$('layer').addEventListener('change',paint);paint();
map.on('zoomend',()=>dots.forEach(d=>d.setRadius(Math.max(5,(map.getZoom()-4)*2))));
$('names').innerHTML=P.map(p=>`<option value="${label(p).replace(/"/g,'&quot;').replace(/</g,'&lt;')}">`).join('');
let cur=null,river=null,ask=0,example=false;
const shown=f=>$('unit').value==='mld'?+(f*ML).toPrecision(4):+f.toPrecision(4);
const hint=()=>{$('eg').textContent=`Try ${shown(cur[7])}`;$('egt').textContent=` ${$('unit').value==='mld'?'megalitres a day':'m³ a second'}: this river passes that on 30%% of days in the year. It is only an example, not your limit.`};
const iso=(d)=>{const t=new Date(Date.UTC(2026,8,30+d));return t.toISOString().slice(0,10)};
const nice=s=>new Date(s+'T00:00Z').toLocaleDateString('en-GB',{day:'numeric',month:'long',year:'numeric',timeZone:'UTC'});
async function choose(i){
 const p=P[i],mine=++ask;cur=p;$('gauge').value=label(p);if(example)$('hof').value='';example=false;$('flow').value=p[10]===null?'':shown(p[10]);hint();$('when').value=p[10]===null?'%s':iso(p[11]);$('src').textContent='';
 try{river=p[0]===DATA.example.id?unpack(b64(DATA.example.data)):unpack(await(await fetch('g/'+p[0]+'.bin')).arrayBuffer())}catch(e){if(mine===ask){river=null;$('out').textContent='This river could not be loaded. The page needs to be opened from the web for that.'}return}
 if(mine!==ask)return;show();}
async function live(){
 const p=cur,since=new Date(Date.now()-14*864e5).toISOString().slice(0,10);$('src').textContent='Asking the Environment Agency...';
 try{const r=await fetch(`https://environment.data.gov.uk/hydrology/id/measures/${p[0]}-flow-m-86400-m3s-qualified/readings.json?_view=min&min-date=${since}`);
  const x=(await r.json()).items.filter(k=>k.value!=null).sort((a,b)=>a.date<b.date?-1:1);if(p!==cur)return;
  if(x.length<5)throw 0;const last=x[x.length-1].date,near=x.filter(k=>(Date.parse(last)-Date.parse(k.date))/864e5<10);
  if(position(last)===null){$('src').textContent='The season is over, or has not begun: this works from 1 October to 24 March.';return}
  const f=Math.min(...near.map(k=>k.value));$('flow').value=shown(f);$('when').value=last;$('src').textContent='Lowest daily flow in the ten days to '+nice(last)+'.'+(new Set(x.map(k=>k.value)).size<=3?' The gauge has shown no more than three different flows in two weeks, so it may be stuck or below a dam: look at the river.':'');show();
 }catch(e){if(p===cur)$('src').textContent='The service has no recent daily flow for this gauge, or did not answer. You can type a flow yourself.'}}
// the river's flow is ours and is converted; a hands-off flow you typed stays as typed, because it was in the unit of your licence
$('unit').addEventListener('change',()=>{if($('flow').value)$('flow').value=+($('flow').value*($('unit').value==='mld'?ML:1/ML)).toPrecision(4);if(example)$('hof').value=shown(cur[7]);hint();show()});
$('eg').addEventListener('click',()=>{example=true;$('hof').value=shown(cur[7]);show()});$('hof').addEventListener('input',()=>{example=false});
$('gauge').addEventListener('change',()=>{const v=$('gauge').value.trim().toLowerCase();let i=P.findIndex(p=>label(p).toLowerCase()===v);if(i<0&&v)i=P.findIndex(p=>label(p).toLowerCase().includes(v));if(i>=0){choose(i);map.setView([P[i][3],P[i][4]],10)}else $('out').textContent='No gauge with that name. Try the river, or click a dot on the map.'});
['hof','flow','when','pump','need'].forEach(i=>$(i).addEventListener('input',show));$('live').addEventListener('click',live);
function show(){
 if(!river)return;const k=$('unit').value==='mld'?1/ML:1,h=$('hof').value*k,f=$('flow').value*k,pump=+$('pump').value||null,need=+$('need').value||null,day=$('when').value?position($('when').value):null;
 if(!(h>0)||!$('flow').value||day===null){$('out').innerHTML=!(h>0)?'<b>Type the hands-off flow in your licence</b> to see the days left at this gauge.':'Give the lowest flow of the last ten days and a date from 1 October to 24 March.';$('strip').innerHTML=$('rain').innerHTML='';return}
 const o=outlook(river,day,f,h,cur[5],cur[6],pump,need),r=x=>Math.round(x),pc=x=>Math.round(100*x)+'%%';
 const name=label(cur).replace(/&/g,'&amp;').replace(/</g,'&lt;');let t=`<p class="small">${example?'<b>Example, not your licence.</b> ':''}${name}, hands-off flow ${+h.toPrecision(3)} m³ a second, which is ${+(h*ML).toPrecision(3)} megalitres a day.</p>`;
 if(o.usualSpread[2]===0||h>15*cur[7]||h<Math.max(cur[18]/2,cur[9]/30))t+='<p><b>Check the unit and the gauge.</b> That flow is far from what this river usually carries.</p>';
 t+=`<p><b>${r(o.spread[1])} of the ${o.left} days</b> left to 31 March with the river above that flow (likely ${r(o.spread[0])} to ${r(o.spread[2])}). In a usual winter: ${r(o.usualSpread[1])} (likely ${r(o.usualSpread[0])} to ${r(o.usualSpread[2])}).</p>`;
 if(pump&&need)t+=`<p><b>${pc(o.fill)} chance</b> of pumping the ${need.toLocaleString('en-GB')} m³ you still need. In a usual winter: ${pc(o.fillUsual)}. Middle outcome: ${pc(o.middle)} of it. One winter in ten: ${pc(o.poor)} or less.</p>`;
 t+=`<p class="small">The river is lower than on this date in ${o.n-o.lower} of ${o.n} past winters.</p>`;$('out').innerHTML=t;
 const c=rainCases(RAIN,{region:cur[20],kind:cur[19],near:cur[21],flows:[cur[22],cur[7],cur[8],cur[9]]},river,$('when').value,f,h,cur[5],cur[6]);
 $('rain').innerHTML=c.cases.map(k=>`<p${k.shown?'':' class="small"'}>${k.text.replace(/: (\\d+ of the \\d+ days)/,': <b>$1</b>')}</p>`).join('')+`<p class="small">${c.note}</p>`;
 const W=640,x=v=>120+v/o.left*(W-140),row=(v,y,c,name)=>{const seen={};return `<text x="0" y="${y+4}" font-size="13" fill="#5c5c5c">${name}</text>`+v.map((d,i)=>{const b=Math.round(x(d)/9),n=seen[b]=(seen[b]||0)+1;return `<circle cx="${b*9}" cy="${y-(n-1)*8}" r="4" fill="${c}" stroke="#fff"><title>Winter ${river.years[i]}/${String(river.years[i]+1).slice(2)}: ${d} days</title></circle>`}).join('')};
 const deep=v=>{const s={};let m=0;v.forEach(d=>{const b=Math.round(x(d)/9);s[b]=(s[b]||0)+1;m=Math.max(m,s[b])});return m*8},a=deep(o.days)+14,b=a+deep(o.usual)+26,H=b+34;
 const ticks=[0,.25,.5,.75,1].map(q=>Math.round(q*o.left));
 $('strip').innerHTML=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Days above the hands-off flow in each past winter, started from today's river and as it was">${row(o.days,a,'#257de0','From today')}${row(o.usual,b,'#a9b0b8','As it was')}<line x1="${x(0)}" x2="${x(o.left)}" y1="${b+10}" y2="${b+10}" stroke="#e3e5e8"/>${ticks.map(q=>`<text x="${x(q)}" y="${b+28}" font-size="12" fill="#5c5c5c" text-anchor="middle">${q}</text>`).join('')}</svg><p class="small">Each dot is one past winter: days above that flow from today to 31 March.</p>`;
}
choose(P.findIndex(p=>p[0]===DATA.example.id));
""" % (json.dumps(SEQUENTIAL), json.dumps([c for c, _ in CLASSES]), date.isoformat())
    worst = sorted(rows, key=lambda x: (-x[4], x[2]))[:40]
    pct = lambda k: f"{m[k]['better_by']:.0%} (range {m[k]['range'][0]:.0%} to {m[k]['range'][1]:.0%})"  # noqa: E731
    nice = f"{date.day} {date:%B %Y}"
    opts = "".join(f'<option value="{q}"{" selected" if q == "q50" else ""}>{t}</option>' for q, t in LEVELS.items())
    def cell(c, x):
        v = tests["tests"][c][x]
        if v["whole"] == "few winters":
            return f"no, {v['winters']} winter{'' if v['winters'] == 1 else 's'} like it"
        return f"{'early November only' if v['whole'] == 'yes' else 'no'}, {v['middle_number'][0]} against {v['middle_number'][1]}"

    rain_rows = [[tests["names"][c].capitalize(), *[cell(c, x) for x in rain.CASES]] for c in codes]
    driest = max(tests["tests"][c]["60"]["winters"] for c in codes)
    # the words below hold only as long as this is all that is shown
    assert [(c, x, d, q, s) for c in codes for x, a in tests["show"][c].items() for d, b in a.items() for q, e in b.items() for s, ok in e.items() if ok == "yes"] == [("SWEP", "80", "1 November", q, "middle") for q in ("q20", "q30")]
    body = f"""<style>.ctl{{display:flex;flex-wrap:wrap;gap:12px 18px;margin:0 0 12px;align-items:end}}.ctl label{{font-size:14px;color:var(--ink2);display:grid;gap:4px}}
input,select,button{{font:inherit;font-size:15px;padding:7px 9px;border:1px solid #b9bec5;border-radius:6px;background:#fff;color:var(--ink);max-width:100%}}button{{cursor:pointer}}.panel{{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:16px}}
.small{{color:var(--ink2);font-size:14px;margin:6px 0 0}}#out p{{margin:6px 0}}#rain:not(:empty){{border-top:1px solid var(--line);margin-top:12px;padding-top:6px}}#strip{{overflow-x:auto}}#strip svg{{width:100%;min-width:520px;max-width:680px;height:auto;display:block;margin-top:10px}}.scroll{{max-height:460px;overflow:auto}}</style>
<h2>Your own licence</h2><p class="lede">Click a gauge on the map or type its name, then type the hands-off flow from your licence: the river flow below which you must stop. Choose its unit first.</p>
<div class="panel"><div class="ctl"><label>Gauge named in the licence<input id="gauge" list="names" size="34"><datalist id="names"></datalist></label><label>Unit in the licence<select id="unit"><option value="m3s">m³ a second</option><option value="mld">megalitres a day</option></select></label>
<label>Hands-off flow<input id="hof" type="number" min="0" step="any" size="8" placeholder="from your licence"></label><label>Pump rate, m³ a day<input id="pump" type="number" min="0" step="any" value="2000"></label><label>Still needed, m³<input id="need" type="number" min="0" step="any" value="80000"></label></div>
<div class="ctl"><label>Lowest flow of the last ten days<input id="flow" type="number" min="0" step="any"></label><label>Date<input id="when" type="date"></label><button id="live" type="button">Get the latest flow</button><span id="src" class="small"></span></div>
<p class="small" style="margin:0 0 12px">No licence to hand? <button id="eg" type="button" style="padding:3px 8px;font-size:14px"></button><span id="egt"></span></p>
<div id="out" aria-live="polite"></div><div id="strip"></div><div id="rain"></div></div>
<h2>How good is it?</h2><p class="lede">Tested on twelve winters it had not seen, 2014/15 to 2025/26, at {m['gauges']:,} gauges. Error in days; lower is better.</p>
{bars([("Every day like today", m['against_today']['today'], True), ("What usually happens", m['all']['usual'], True), ("This outlook", m['all']['model'], False)], top=max(m['against_today']['today'], 1), fmt="{:.1f}")}
<p class="lede" style="margin-top:14px">It is {pct('all')} closer than the usual winter: {pct('slow_rivers')} on slow rivers fed by groundwater, {pct('fast_rivers')} on fast ones. After a dry start, in the lowest third for the date, the gain is not certain: {pct('dry_start')} in the country, {pct('east_dry_start')} in the east (an area we chose to look at after the first results), where {dry_now:.0%} of gauges are that low now. It leans to the gloomy side: what it called an even chance happened {m['chance_said_and_seen'][2]['seen']:.0%} of the time.</p>
<h2>If the rest of the winter is dry: what we can say</h2><p class="lede">We tested pumping days for a rest of winter with about 100%, 80% and 60% of usual rain, in five rain regions, on the test winters that really had that much rain (known afterwards). <b>From 17 November on we show no such line, because none passed our test against the outlook, which ignores the rain.</b> One of 15 passed in its region, the south west at about 80%, and it held only for questions asked from 1 to 16 November, on rivers that are neither slow nor fast, at the higher hands-off flows. At 60% no region had more than {driest} test winters that dry, too few to test.</p>
<p class="lede">In the table: how far the middle number was from the real number of pumping days, over all the dates, flows and rivers tested, then the same for the outlook. Lower is better. These are not the Environment Agency's cases: its 60, 80 and 100 per cent are for the whole winter, November to March, and ours are for the rest of it.</p>
{table(["Rain region", "About 100% of usual rain", "About 80%", "About 60%"], rain_rows)}
<h2>Where the outlook has fallen most</h2><p class="lede">Days to 31 March above the flow that the river passes for half of the year. {nice}. Some of these gauges are below a reservoir or a sluice, where people decide the flow.</p>
<div class="scroll">{table(["Gauge", "River", "Middle outlook", "Usual winter", "Days fewer"], [[x[0], x[1], x[2], x[3], x[4]] for x in worst])}</div>"""
    page = render(
        title="Will the river let a farm reservoir fill this winter?",
        lede=f"Farms may pump from a river in winter only while it runs above the hands-off flow in their licence. This map compares the days left before 31 March with a usual winter, "
        f"from river records of {nice}. Darker dots have lost more days.",
        tiles=[
            (f"{short(rows):.0%}", f"of {len(rows):,} gauges have lost 20 or more pumping days of the {left} left, at the flow passed half the year"),
            (f"{short(east):.0%}", f"of the {len(east)} gauges in the east of England have (Suffolk to the Humber, east of about Bedford)"),
            (f"{m['all']['better_by']:.0%}", "closer than the usual winter in twelve winters it had not seen"),
        ],
        data={"points": points, "example": {"id": EXAMPLE, "data": example}, "rain": rain_data},
        map_js=js,
        legend_html=f'<div class="ctl" style="margin:12px 0 0"><label>Hands-off flow on the map<select id="layer">{opts}</select></label></div>'
        + legend([(c, t) for c, (_, t) in zip(SEQUENTIAL, reversed(CLASSES))] + [("dot", "no recent flow we can trust")]),
        body=body,
        footer="An outlook from past winters, not a forecast of rain and not advice on a licence. Your licence and the Environment Agency's notices decide whether you may pump. Choosing a gauge keeps your "
        "figures in this browser; the button asks the Environment Agency's service for that gauge's flow. Uses Environment Agency river flow data from the Hydrology data service, "
        "&copy; Environment Agency copyright and database right 2026, under the Open Government Licence v3.0, and Met Office HadUKP rain, www.metoffice.gov.uk/hadobs, "
        "&copy; Crown copyright, under the Open Government Licence. Built by Air &amp; Flood Consultants. Code: Apache 2.0.",
        centre=(52.9, -1.4), zoom=6,
    )
    (ROOT / "docs/index.html").write_text(page)
    print(f"docs/index.html {len(page) / 1e6:.2f} MB, {len(points)} river files {size / 1e6:.1f} MB; {date}, {left} days left; 20 or more days lost: {short(rows):.0%} of all, {short(east):.0%} of {len(east)} in the east")


if __name__ == "__main__":
    main()
