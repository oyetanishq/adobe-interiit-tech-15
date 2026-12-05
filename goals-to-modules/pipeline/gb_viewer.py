"""Writes the standalone HTML viewer for any domain."""
import json


def write_viewer(S, E, GS, G, title, path, resources=None, orientation="top_to_bottom"):
    E = E.fillna("") if len(E) else E
    data = dict(
        skills=[dict(id=r.skill_id, label=r.label, domain=r.domain, level=int(r.level), tier=r.tier, desc=r.description,
                     res=int(r.n_resources), mins=int(r.minutes_total), pages=int(r.n_text_pages)) for r in S.itertuples()],
        edges=[dict(a=r.prereq_skill_id, b=r.skill_id, st=r.strength, conf=r.confidence, why=r.rationale, k=int(r.order_support),
                    c=int(r.order_conflict), q=r.source_quote, ev=r.evidence_level, adj=r.adjudication) for r in E.itertuples()] if len(E) else [],
        goals=[dict(id=r.goal_id, label=r.label, skills=GS[GS.goal_id == r.goal_id].skill_id.tolist(),
                    targets=GS[(GS.goal_id == r.goal_id) & (GS.kind == "target")].skill_id.tolist()) for r in G.itertuples()],
    )
    data["res"] = resources or dict(units={}, skillunits={}, resx={})
    page = (
        HTML.replace("__TITLE__", title.replace("<", "&lt;"))
        .replace("__LEFT_TO_RIGHT__", json.dumps(orientation == "left_to_right"))
        .replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    )
    open(path, "w", encoding="utf-8").write(page)


HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--bg:#fafaf7;--panel:#fff;--fg:#1f1f1c;--mut:#6b6a63;--line:#d9d7cd;--hard:#3b3a35;--soft:#9a988e;--hl:#c2410c}
@media(prefers-color-scheme:dark){:root{--bg:#1b1b19;--panel:#252523;--fg:#ecebe4;--mut:#a3a197;--line:#3a3935;--hard:#d8d6cc;--soft:#7d7b72;--hl:#fb923c}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
header{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;padding:12px 16px;border-bottom:1px solid var(--line);background:var(--panel)}
h1{font-size:16px;margin:0 8px 0 0;font-weight:600}select,input{font:inherit;padding:6px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
.leg{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:var(--mut)}.leg label{cursor:pointer;display:flex;align-items:center;gap:5px}
.sw{width:11px;height:11px;border-radius:3px;display:inline-block}
main{display:grid;grid-template-columns:1fr 410px;height:calc(100vh - 96px);min-height:520px}
#cv{overflow:auto;position:relative}aside{border-left:1px solid var(--line);background:var(--panel);padding:14px 16px;overflow:auto;font-size:13px}
aside h2{font-size:15px;margin:0 0 4px}aside .m{color:var(--mut);font-size:12px}aside h3{font-size:12px;text-transform:none;color:var(--mut);margin:14px 0 4px;font-weight:600}
.pill{display:inline-block;padding:1px 7px;border-radius:9px;border:1px solid var(--line);font-size:11px;margin-right:4px;color:var(--mut)}
.e{padding:6px 0;border-top:1px solid var(--line)}details.rs{border-top:1px solid var(--line);padding:6px 0}details.rs summary{cursor:pointer}.u{padding:6px 0 6px 10px;border-left:2px solid var(--line);margin:6px 0 6px 4px}.u a{color:var(--hl);word-break:break-all}.fl{margin:2px 0 0;padding-left:16px;font-size:12px;color:var(--mut)}.fl code{font-size:11px;word-break:break-all}.nt{color:var(--mut);font-style:italic}.q{font-style:italic;color:var(--mut)}
svg text{font-size:11px;fill:var(--fg);pointer-events:none}.nd{cursor:pointer}.nd rect{stroke-width:1}
.dim{opacity:.13}.ed{fill:none;stroke-width:1.2}.ed.soft{stroke-dasharray:4 3}.ed.low{opacity:.5}
@media(max-width:820px){main{grid-template-columns:1fr;height:auto}aside{border-left:0;border-top:1px solid var(--line)}#cv{height:70vh}}
</style></head><body>
<header><h1>__TITLE__</h1>
<select id="goal" aria-label="Goal"></select><input id="q" placeholder="Find a skill" aria-label="Find a skill">
<span class="m" style="color:var(--mut);font-size:12px" id="count"></span><div class="leg" id="leg"></div></header>
<main><div id="cv"><svg id="g" role="img" aria-label="Prerequisite graph of skills, foundations at the top"></svg></div>
<aside id="side"><h2>Click a skill</h2><p class="m">Highlights everything you need before it. Solid lines are hard prerequisites, dashed lines are recommended order. Fainter lines have less supporting evidence.</p></aside></main>
<script>
const D=__DATA__;
const leftToRight=__LEFT_TO_RIGHT__;
const PAL=["#2563eb","#0891b2","#16a34a","#ca8a04","#ea580c","#dc2626","#db2777","#9333ea","#4f46e5","#0d9488","#65a30d","#b45309","#475569","#a21caf"];
const doms=[...new Set(D.skills.map(s=>s.domain))];const col=Object.fromEntries(doms.map((d,i)=>[d,PAL[i%PAL.length]]));
const S=Object.fromEntries(D.skills.map(s=>[s.id,s]));const off=new Set();let sel=null;
const gsel=document.getElementById("goal");gsel.innerHTML='<option value="">All '+D.skills.length+' skills</option>'+(D.goals.length?'<option value="core">Core tier</option>':"")+D.goals.map(g=>`<option value="${g.id}">${g.label} (${g.skills.length})</option>`).join("");if(!D.goals.length)gsel.style.display="none";
const esc=t=>String(t??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const okurl=u=>/^https?:\/\//i.test(u||"");const lnk=(u,t)=>okurl(u)?`<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a>`:esc(t);
const SCOPE={"url":"matched by URL","unit id":"matched by unit id","url + unit id":"matched by URL and unit id","whole resource":"whole resource"};
function fileList(fl,nf){return `<ul class="fl">${fl.map(f=>`<li><code>${esc(f[0])}</code> · ${f[1].toLocaleString()} words${okurl(f[2])?` · ${lnk(f[2],"source page")}`:""}</li>`).join("")}${nf>fl.length?`<li>… and ${nf-fl.length} more file(s)</li>`:""}</ul>`}
function resHTML(id){const us=D.res.skillunits[id]||[];if(!us.length)return '<div class="m">No resource is mapped to this skill yet.</div>';
 const by={};us.forEach(([u,p,c])=>{const x=D.res.units[u];if(!x)return;(by[x.r]??(by[x.r]={r:x.r,name:x.rn,ty:x.ty,rows:[]})).rows.push([u,x,p,c])});
 const gs=Object.values(by).sort((a,b)=>b.rows.some(r=>r[2])-a.rows.some(r=>r[2])||b.rows.filter(r=>r[1].nf).length-a.rows.filter(r=>r[1].nf).length||a.name.localeCompare(b.name));
 return gs.map((g,i)=>{const mins=g.rows.reduce((a,r)=>a+r[1].min,0),withText=g.rows.filter(r=>r[1].nf).length,ox=D.res.resx[g.r];
  return `<details class="rs"${i===0?" open":""}><summary><b>${esc(g.name)}</b> <span class="m">${esc(g.ty)} · ${g.rows.length} unit(s) · ${mins} min${withText?` · text for ${withText}`:" · no text in the DB"}</span></summary>`+
  g.rows.map(([u,x,p,c])=>`<div class="u"><div>${lnk(x.url,x.sec||u)} ${x.df?`<span class="pill">${esc(x.df)}</span>`:""}</div>
   <div class="m">${esc(u)}${x.min?` · ${x.min} min`:""}${p?" · main skill here":""}${c!=="high"?` · mapping ${esc(c)}`:""}${x.us&&!/^(Resolved|Existing link)$/.test(x.us)?` · URL: ${esc(x.us)}`:""}</div>
   ${x.url?"":'<div class="m nt">No URL recorded</div>'}
   ${x.nf?`<div class="m">Content in DB (${SCOPE[x.sc]||x.sc}): ${x.nf} file(s), ${x.w.toLocaleString()} words</div>${fileList(x.fl,x.nf)}`:'<div class="m nt">No text in the DB for this unit yet</div>'}</div>`).join("")+
  (ox?`<div class="u"><div class="m">Other text files of this resource, not matched to a unit: ${ox.nf} file(s), ${ox.w.toLocaleString()} words</div>${fileList(ox.fl,ox.nf)}</div>`:"")+`</details>`}).join("")}
document.getElementById("leg").innerHTML=doms.map(d=>`<label><input type="checkbox" checked data-d="${d}"><span class="sw" style="background:${col[d]}"></span>${d}</label>`).join("");
function visible(){const g=gsel.value;let ids=D.skills.map(s=>s.id);
 if(g==="core")ids=D.skills.filter(s=>s.tier==="core").map(s=>s.id);else if(g)ids=D.goals.find(x=>x.id===g).skills;
 return new Set(ids.filter(i=>!off.has(S[i].domain)));}
function layout(V){const ed=D.edges.filter(e=>V.has(e.a)&&V.has(e.b));const pre={},suc={};V.forEach(v=>{pre[v]=[];suc[v]=[]});ed.forEach(e=>{pre[e.b].push(e.a);suc[e.a].push(e.b)});
 const depth={};const f=v=>depth[v]??(depth[v]=pre[v].length?1+Math.max(...pre[v].map(f)):0);V.forEach(f);
 const L=[];V.forEach(v=>(L[depth[v]]??(L[depth[v]]=[])).push(v));
 L.forEach((l,i)=>l&&l.sort((a,b)=>doms.indexOf(S[a].domain)-doms.indexOf(S[b].domain)||S[a].label.localeCompare(S[b].label)));
 const pos={};const idx=()=>L.forEach(l=>l&&l.forEach((v,j)=>pos[v]=j));idx();
 for(let it=0;it<4;it++){for(let i=1;i<L.length;i++){if(!L[i])continue;const bc=v=>pre[v].length?pre[v].reduce((a,p)=>a+pos[p],0)/pre[v].length:pos[v];L[i].sort((a,b)=>bc(a)-bc(b));idx()}
  for(let i=L.length-2;i>=0;i--){if(!L[i])continue;const bc=v=>suc[v].length?suc[v].reduce((a,p)=>a+pos[p],0)/suc[v].length:pos[v];L[i].sort((a,b)=>bc(a)-bc(b));idx()}}
 return{L,ed,depth,pre,suc}}
const NW=152,NH=40,GX=14,GY=74;let xy={},lay;
function wrap(t){if(t.length<=24)return[t];let i=t.lastIndexOf(" ",24);if(i<8)i=24;let a=t.slice(0,i),b=t.slice(i).trim();if(b.length>26)b=b.slice(0,25)+"…";return[a,b]}
function horizontalPositions(vertices, graph) {
 const visited = new Set();
 const groups = [];
 for (const start of vertices) {
  if (visited.has(start) || (!graph.pre[start].length && !graph.suc[start].length)) continue;
  const group = new Set([start]);
  const pending = [start];
  visited.add(start);
  while (pending.length) {
   const id = pending.pop();
   for (const neighbor of [...graph.pre[id], ...graph.suc[id]]) {
    if (visited.has(neighbor)) continue;
    visited.add(neighbor);
    group.add(neighbor);
    pending.push(neighbor);
   }
  }
  const columns = graph.L.map(layer => layer.filter(id => group.has(id))).filter(layer => layer.length);
  const links = graph.ed.filter(edge => group.has(edge.a));
  groups.push({columns, links, size: group.size});
 }
 groups.sort((a, b) => b.size - a.size || b.links.length - a.links.length);

 const left = 24, columnGap = 92, rowGap = 14, groupGap = 34, laneGap = 13;
 const W = Math.max(700, ...groups.map(({columns}) =>
  2 * left + columns.length * NW + (columns.length - 1) * columnGap
 ));
 const positions = {};
 const lanes = new Map();
 let top = 26;
 for (const {columns, links} of groups) {
  const jumps = links.filter(edge => graph.depth[edge.b] - graph.depth[edge.a] > 1);
  jumps.forEach((edge, index) => lanes.set(edge, top + index * laneGap));
  top += jumps.length * laneGap;
  const rows = Math.max(...columns.map(column => column.length));
  columns.forEach((column, index) => {
   const x = left + index * (NW + columnGap);
   const y = top + (rows - column.length) * (NH + rowGap) / 2;
   column.forEach((id, row) => { positions[id] = [x, y + row * (NH + rowGap)]; });
  });
  top += rows * (NH + rowGap) + groupGap;
 }
 const isolated = (graph.L[0] || []).filter(id => !visited.has(id));
 const columns = Math.max(1, Math.floor((W - 2 * left + GX) / (NW + GX)));
 isolated.forEach((id, index) => {
  positions[id] = [left + index % columns * (NW + GX), top + Math.floor(index / columns) * (NH + rowGap)];
 });
 return {W, H: top + Math.ceil(isolated.length / columns) * (NH + rowGap) + 16, positions, lanes};
}

function horizontalPath(edge, lanes) {
 const [ax, ay] = xy[edge.a], [bx, by] = xy[edge.b];
 const start = ax + NW, end = bx, sy = ay + NH / 2, ty = by + NH / 2;
 if (lanes.has(edge)) {
  // Leave the node columns clear when a link skips an intermediate layer.
  const upper = lanes.get(edge), exit = start + 30, enter = end - 30;
  return `M${start},${sy} Q${exit},${sy} ${exit},${sy - 12} V${upper + 9}
   Q${exit},${upper} ${exit + 9},${upper} H${enter - 9} Q${enter},${upper} ${enter},${upper + 9}
   V${ty - 12} Q${enter},${ty} ${end},${ty}`;
 }
 const mid = (start + end) / 2;
 return `M${start},${sy} C${mid},${sy} ${mid},${ty} ${end},${ty}`;
}

function draw(){const V=visible();lay=layout(V);const q=document.getElementById("q").value.trim().toLowerCase();
 let W, H, lanes;
 if (leftToRight) {
  const horizontal = horizontalPositions(V, lay);
  ({W, H, lanes} = horizontal);
  xy = horizontal.positions;
 } else {
  const maxN=Math.max(1,...lay.L.map(l=>l?l.length:0));
  W=Math.max(700,maxN*(NW+GX)+60);H=lay.L.length*(NH+GY)+40;
  xy={};lay.L.forEach((l,i)=>{if(!l)return;const w=l.length*(NW+GX)-GX;l.forEach((v,j)=>xy[v]=[(W-w)/2+j*(NW+GX),30+i*(NH+GY)])});
 }
 const svg=document.getElementById("g");svg.setAttribute("width",W);svg.setAttribute("height",H);svg.setAttribute("viewBox",`0 0 ${W} ${H}`);
 if(leftToRight)svg.setAttribute("aria-label","Prerequisite graph of skills, foundations on the left");
 let h="";lay.ed.forEach(e=>{
  let path;
  if (leftToRight) {
   path = horizontalPath(e, lanes);
  } else {
   const [x1,y1]=xy[e.a], [x2,y2]=xy[e.b];
   const sx=x1+NW/2, sy=y1+NH, tx=x2+NW/2, ty=y2, my=(sy+ty)/2;
   path = `M${sx},${sy} C${sx},${my} ${tx},${my} ${tx},${ty}`;
  }
  h+=`<path class="ed ${e.st==="soft"?"soft":""} ${e.conf==="low"?"low":""}" data-a="${e.a}" data-b="${e.b}" stroke="var(--${e.st==="soft"?"soft":"hard"})" d="${path}"/>`});
 V.forEach(v=>{const s=S[v],[x,y]=xy[v],t=wrap(s.label);const hit=q&&(s.label.toLowerCase().includes(q)||v.includes(q));
  h+=`<g class="nd" data-id="${v}"><rect x="${x}" y="${y}" width="${NW}" height="${NH}" rx="6" fill="var(--panel)" stroke="${col[s.domain]}" stroke-width="${hit?3:s.tier==="core"?2:1}"/><rect x="${x}" y="${y}" width="5" height="${NH}" rx="2" fill="${col[s.domain]}"/>`+
  t.map((ln,k)=>`<text x="${x+12}" y="${y+(t.length===1?NH/2+4:15+k*14)}">${ln.replace(/&/g,"&amp;")}</text>`).join("")+`</g>`});
 svg.innerHTML=h;document.getElementById("count").textContent=`${V.size} skills, ${lay.ed.length} edges`;
 svg.querySelectorAll(".nd").forEach(n=>n.onclick=()=>{sel=n.dataset.id;focus();});apply();}
function anc(id){const s=new Set([id]),st=[id];while(st.length){const u=st.pop();(lay.pre[u]||[]).forEach(p=>{if(!s.has(p)){s.add(p);st.push(p)}})}return s}
function apply(){const svg=document.getElementById("g");if(!sel||!lay.pre[sel]){svg.querySelectorAll(".dim").forEach(e=>e.classList.remove("dim"));return}
 const A=anc(sel);svg.querySelectorAll(".nd").forEach(n=>n.classList.toggle("dim",!A.has(n.dataset.id)));
 svg.querySelectorAll(".ed").forEach(e=>{const on=A.has(e.dataset.a)&&A.has(e.dataset.b);e.classList.toggle("dim",!on);if(on)e.style.stroke="var(--hl)";else e.style.stroke=""});}
function focus(){apply();const s=S[sel];const A=anc(sel);const ins=lay.ed.filter(e=>e.b===sel),outs=lay.ed.filter(e=>e.a===sel);
 const ev=e=>`<div class="e"><b>${S[e.a].label}</b> <span class="pill">${e.st}</span><span class="pill">${e.conf} confidence</span><div>${e.why}</div>${e.k||e.c?`<div class="m">Teaching order: ${e.k} course(s) agree, ${e.c} disagree</div>`:""}${e.q?`<div class="q">“${e.q}”</div><div class="m">Excerpt from the content DB (${e.ev.replace("_"," ")})</div>`:""}${e.adj?`<div class="m">Reviewed: ${e.adj}</div>`:""}</div>`;
 document.getElementById("side").innerHTML=`<h2>${s.label}</h2><div class="m"><span class="sw" style="background:${col[s.domain]}"></span> ${s.domain} · level ${s.level}${s.tier?" · "+s.tier:""}</div><p>${s.desc}</p>
 <div class="m">${s.res} resource(s), about ${s.mins} min of material (reading time est. when the sheet has no minutes)${s.pages?`, ${s.pages} page(s) of text in the DB`:", no full text in the DB yet"}</div>
 <h3>Resources (${(D.res.skillunits[sel]||[]).length} unit(s))</h3>${resHTML(sel)}
 <h3>Needs ${ins.length} directly, ${A.size-1} in total</h3>${ins.map(ev).join("")||'<div class="m">A starting point: nothing required before it.</div>'}
 <h3>Leads to</h3>${outs.map(e=>`<div class="e">${S[e.b].label} <span class="pill">${e.st}</span></div>`).join("")||'<div class="m">Nothing further in this view.</div>'}`}
gsel.value=D.goals.length?D.goals[0].id:"";gsel.onchange=()=>{sel=null;draw()};document.getElementById("q").oninput=draw;
document.getElementById("leg").onchange=e=>{e.target.checked?off.delete(e.target.dataset.d):off.add(e.target.dataset.d);draw()};
draw();
</script></body></html>"""
