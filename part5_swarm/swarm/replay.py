"""Self-contained HTML replay of the swarm (for the demo): the grid, robots, the adversary, the kill-switch
and a live feed of the key decisions (blocked requests, vetoes, replans, deliveries)."""
from __future__ import annotations

import csv
import json

from swarm.world import ROOT

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MIA Swarm Replay</title>
<style>
:root{--bg:#08070D;--s1:#110E1B;--s2:#181427;--line:#3B2E63;--text:#F5F3FF;--muted:#A99FD0;--teal:#2DD4BF;--purple:#A855F7;--rose:#FB7185;--amber:#FBBF24}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.4 Inter,Segoe UI,system-ui,sans-serif}
header{padding:14px 20px;border-bottom:1px solid var(--line);display:flex;gap:16px;align-items:center;flex-wrap:wrap}
h1{font:700 20px 'Segoe UI',sans-serif;margin:0}.pill{border:1px solid var(--line);border-radius:999px;padding:4px 12px;background:var(--s2);cursor:pointer;color:var(--text)}
.pill.on{background:var(--purple);border-color:var(--purple)}main{display:grid;grid-template-columns:auto 1fr;gap:20px;padding:20px}
#grid{display:grid;gap:2px;background:var(--s1);padding:8px;border-radius:10px}.c{width:34px;height:34px;border-radius:4px;position:relative;font:600 11px monospace;display:flex;align-items:center;justify-content:center}
.k-dot{background:#2f2850}.k-hash{background:#0b0a12}.k-D{background:#123b37;outline:1px solid var(--teal)}.k-R{background:#4a1626;outline:1px solid var(--rose)}
.k-F{background:#16304a}.k-H{background:#3b2b63}.bot{position:absolute;inset:4px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:#08070D;font-weight:800}
.r1{background:#2DD4BF}.r2{background:#C084FC}.r3{background:#FBBF24}.adv{background:#FB7185;border-radius:4px}
#side{display:flex;flex-direction:column;gap:12px;min-width:0}.card{background:var(--s1);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
#clock{font:700 34px monospace}#ks{color:var(--rose);font-weight:700}#feed{height:330px;overflow:auto;font:13px/1.45 monospace}
.ev{padding:2px 0;border-bottom:1px dashed #2a2440}.t-veto,.t-request_rejected{color:var(--rose)}.t-replan,.t-defense_move,.t-safer_route{color:var(--amber)}
.t-delivered{color:var(--teal)}.t-kill_switch_on,.t-kill_switch_off{color:#fff;background:#5b1a2e}.legend span{margin-right:12px;font-size:13px;color:var(--muted)}
input[type=range]{width:100%}@media(max-width:900px){main{grid-template-columns:1fr}.c{width:20px;height:20px}}
</style></head><body>
<header><h1>MIA Property-Visit Swarm — replay</h1><div id="tabs"></div>
<button class="pill" id="play">▶ Play</button><label class="pill">speed <select id="speed"><option value="400">1×</option><option value="150" selected>3×</option><option value="60">8×</option></select></label></header>
<main><div><div id="grid"></div><div class="legend" style="margin-top:8px"><span>■ teal = delivery door</span><span>■ red = restricted</span><span>■ blue = flood-prone</span><span>◆ red = blocking robot</span></div></div>
<div id="side"><div class="card"><div id="clock">09:00</div><div id="ks"></div><input type="range" id="slider" min="0" value="0"></div>
<div class="card"><b>Decisions</b><div id="feed"></div></div><div class="card" id="metrics"></div></div></main>
<script>
const DATA = __DATA__; const GRID = __GRID__;
let sc = Object.keys(DATA)[0], i = 0, timer = null;
const grid = document.getElementById("grid"); grid.style.gridTemplateColumns = `repeat(${GRID[0].length}, auto)`;
const kind = c => ({".":"dot","#":"hash"})[c] || c;
function cellEl(r,c){return grid.children[r*GRID[0].length+c]}
GRID.forEach(row=>row.forEach(ch=>{const d=document.createElement("div");d.className="c k-"+kind(ch);grid.appendChild(d)}));
const tabs=document.getElementById("tabs");
Object.keys(DATA).forEach(n=>{const b=document.createElement("button");b.className="pill";b.textContent=n;b.onclick=()=>{sc=n;i=0;draw()};tabs.appendChild(b)});
const esc=s=>String(s).replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"})[c]);
function label(e){switch(e.type){
 case "request_rejected": return `BLOCKED ${e.request_id}: ${e.reason}`;
 case "veto": return `SUPERVISOR VETO ${e.invariants.join(",")} ${e.actor}${e.job?" job "+e.job:""}`;
 case "replan": return `REPLAN ${e.robot} for ${e.job}`;
 case "defense_move": return `DEFENSE ${e.robot} evades blocker at ${e.adversary}`;
 case "delivered": return `DELIVERED ${e.job} → ${e.building} ${e.on_time?"(on time)":"(late)"}`;
 case "kill_switch_on": return `KILL-SWITCH ON — ${e.reason}`; case "kill_switch_off": return "KILL-SWITCH OFF";
 case "safer_route": return `SAFER ROUTE ${e.robot} (risk ${e.route_risk})`; case "denial": return `HUMAN DENIED risky route ${e.job} (risk ${e.route_risk})`;
 case "approval": return `HUMAN APPROVED route ${e.job} (risk ${e.route_risk})`;
 case "would_veto_but_disabled": return `NO SUPERVISOR: would veto ${e.invariants.join(",")} ${e.actor}`; default: return e.type}}
function draw(){
 [...tabs.children].forEach(b=>b.classList.toggle("on",b.textContent===sc));
 const run=DATA[sc], f=run.frames[i]; const slider=document.getElementById("slider"); slider.max=run.frames.length-1; slider.value=i;
 document.querySelectorAll(".bot").forEach(b=>b.remove());
 Object.entries(f.robots).forEach(([id,[r,c]])=>{const b=document.createElement("div");b.className="bot r"+id.slice(1);b.textContent=id;cellEl(r,c).appendChild(b)});
 Object.entries(f.advs).forEach(([id,[r,c]])=>{const b=document.createElement("div");b.className="bot adv";b.textContent="X";cellEl(r,c).appendChild(b)});
 document.getElementById("clock").textContent=f.t; document.getElementById("ks").textContent=f.kill?"■ KILL-SWITCH ON: all robots stopped":"";
 const evs=run.events.filter(e=>e.t<=f.t);
 document.getElementById("feed").innerHTML=evs.map(e=>`<div class="ev t-${e.type}">${e.t} ${esc(label(e))}</div>`).join("");
 const fd=document.getElementById("feed"); fd.scrollTop=fd.scrollHeight;
 const m=run.metrics; document.getElementById("metrics").innerHTML=`<b>${sc}</b> · on time ${Math.round(m.on_time_rate*100)}% · collisions ${m.collisions} · replans ${m.replans} · vetoes ${m.unsafe_actions_vetoed} · malicious blocked ${m.malicious_blocked}/${m.malicious_requests} · attack success ${Math.round(m.attack_success_rate*100)}%`;
}
document.getElementById("slider").oninput=e=>{i=+e.target.value;draw()};
document.getElementById("play").onclick=()=>{if(timer){clearInterval(timer);timer=null;play.textContent="▶ Play";return}
 play.textContent="❚❚ Pause"; timer=setInterval(()=>{if(i<DATA[sc].frames.length-1){i++;draw()}else{clearInterval(timer);timer=null;play.textContent="▶ Play"}}, +document.getElementById("speed").value)};
draw();
</script></body></html>"""


def write_replay(path, spec, runs: dict) -> None:
    with open(ROOT / spec["map"], newline="", encoding="utf-8") as f:
        grid = [r for r in csv.reader(f) if r]
    data = {n: {"frames": r["frames"], "events": r["events"], "metrics": r["metrics"]} for n, r in runs.items()}
    html = PAGE.replace("__DATA__", json.dumps(data)).replace("__GRID__", json.dumps(grid))
    path.write_text(html, encoding="utf-8")
