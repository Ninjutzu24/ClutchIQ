// ClutchIQ front-end — vanilla JS, no build step.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const api = async (p, opt) => { const r = await fetch(p, opt); if (!r.ok) throw new Error(await r.text()); return r.json(); };
const pct = (v, d = 0) => v == null ? "–" : (v * 100).toFixed(d) + "%";
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const cap = (s) => s ? s[0].toUpperCase() + s.slice(1) : "";
const md = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|\s)_(.+?)_(?=\s|$)/gm, "$1<i class='sub'>$2</i>").replace(/\n/g, "<br>");
const MAPS = ["abyss", "ascent", "bind", "breeze", "corrode", "fracture", "haven", "icebox", "lotus", "pearl", "split", "sunset"];
const RATING_COL = { "A+": "#1fd6c4", A: "#3ddc97", B: "#7bd88f", C: "#ffc94d", D: "#ff9f43", F: "#ff4d5e" };
const ratingOf = (imp) => imp >= 6 ? "A+" : imp >= 3 ? "A" : imp >= 1 ? "B" : imp >= -1 ? "C" : imp >= -4 ? "D" : "F";
const badge = (r) => `<span class="rating" style="background:${RATING_COL[r]}">${r}</span>`;
const STATE = { team: localStorage.getItem("ciq_team2") || "", ctx: {} };

/* ---------- team identity: generated monogram badges (no third-party logos) ---------- */
function hue(name) { let h = 0; for (const c of String(name)) h = (h * 31 + c.charCodeAt(0)) % 360; return h; }
function initials(name) {
  const clean = String(name || "?").replace(/\(.*?\)/g, "").trim();
  const caps = clean.match(/[A-Z0-9]/g) || [];
  if (caps.length >= 2 && caps.length <= 4) return caps.join("").slice(0, 3);
  const w = clean.split(/\s+/).filter(Boolean);
  return (w.length > 1 ? w.slice(0, 3).map(x => x[0]) : [clean.slice(0, 2)]).join("").toUpperCase();
}
const slug = (n) => String(n || "").toLowerCase().replace(/\(.*?\)/g, "").trim().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
// Optional: your own images in web/img/teams/<team-slug>.png and web/img/players/<player-slug>.png replace the monograms.
const IMG = { teams: new Set(), players: new Set() };
fetch("/api/images").then(r => r.json()).then(d => { IMG.teams = new Set(d.teams); IMG.players = new Set(d.players); }).catch(() => {});
function teamBadge(name, size = 40) {
  const h = hue(name), sl = slug(name);
  const img = IMG.teams.has(sl) ? `<img src="/static/img/teams/${sl}.png" alt="">` : esc(initials(name));
  return `<span class="tbadge" title="${esc(name)}" style="width:${size}px;height:${size}px;font-size:${Math.round(size * .36)}px;background:${IMG.teams.has(sl) ? "#0f1822" : `linear-gradient(135deg,hsl(${h},70%,45%),hsl(${(h + 40) % 360},70%,30%))`}">${img}</span>`;
}
function avatar(name, color, size = 38) {
  const sl = slug(name), img = IMG.players.has(sl) ? `<img src="/static/img/players/${sl}.png" alt="">` : esc(String(name || "?").slice(0, 2).toUpperCase());
  return `<span class="avatar" style="width:${size}px;height:${size}px;font-size:${Math.round(size * .38)}px;background:${color}">${img}</span>`;
}

/* ---------- shell: routing, crumbs, back, search ---------- */
let V = null; // current view container (detached when the user navigates away, so late async writes are harmless)
const q1 = (s) => V.querySelector(s), qa = (s) => [...V.querySelectorAll(s)];
function setCrumbs(list) {
  $("#crumbs").innerHTML = list.map((c, i) => i === list.length - 1 ? `<span class="cur">${esc(c[0])}</span>` : `<a href="${c[1]}">${esc(c[0])}</a><span class="sep">›</span>`).join("");
  STATE.parent = list.length > 1 ? list[list.length - 2][1] : "#/";
}
function bindLinks() { qa("[data-href]").forEach(x => x.onclick = (e) => { if (e.target.closest("a,button") && e.target.closest("a,button") !== x) return; location.hash = x.dataset.href; }); }
const setCtx = (c) => { STATE.ctx = c; renderChips(); };

async function boot() {
  api("/api/status").then(st => $("#status").textContent = `${st.series} pro series analysed`).catch(() => $("#status").textContent = "API offline");
  $("#back").onclick = () => { if (history.length > 1) history.back(); else location.hash = STATE.parent || "#/"; };
  initChat();
  window.addEventListener("hashchange", route);
  route();
}
function route() {
  if (window.REPLAY) { window.REPLAY.stop(); window.REPLAY = null; }
  const h = location.hash.slice(1) || "/";
  const [path, qs] = h.split("?");
  const q = Object.fromEntries(new URLSearchParams(qs || ""));
  const parts = path.split("/").filter(Boolean);
  const nav = { review: "home", player: "home", profile: "players" }[parts[0]] || parts[0] || "home";
  $$(".side nav a").forEach(a => a.classList.toggle("on", a.dataset.nav === nav));
  // back only makes sense on pages opened from a top-level page (a match, a player, a profile)
  $("#back").classList.toggle("hidden", !["review", "player", "profile"].includes(parts[0]));
  V = document.createElement("div"); V.className = "fade";
  V.innerHTML = `<div class="loading">Running the engine…</div>`;
  $("#app").replaceChildren(V);
  $(".main").scrollTop = 0;
  const go = { review: () => viewReview(parts[1], parts[2], q), player: () => viewPlayer(parts[1], parts[2], parts[3]),
    players: () => viewPlayers(q), profile: () => viewProfile(parts[1]), lab: () => viewLab(q), scout: () => viewScout(q), about: viewAbout };
  const view = V;
  nudge(nav === "home" && parts[0] === "review" ? "review" : nav === "home" && parts[0] === "player" ? "player" : nav);
  (go[parts[0]] || (() => viewHome(q)))().catch(e => { view.innerHTML = `<div class="card">Something went wrong: ${esc(e.message)}</div>`; console.error(e); });
}
function initSearch() {
  const inp = $("#gsearch"), box = $("#gresults"); let t;
  inp.oninput = () => { clearTimeout(t); t = setTimeout(async () => {
    const v = inp.value.trim(); if (v.length < 2) { box.classList.add("hidden"); return; }
    const [ps, ts] = await Promise.all([api(`/api/players?q=${encodeURIComponent(v)}&limit=8`), api(`/api/teams?q=${encodeURIComponent(v)}&limit=5`)]);
    box.innerHTML = ts.map(x => `<div class="gi" data-go="#/?team=${x.id}">${teamBadge(x.name, 28)}<div><b>${esc(x.name)}</b><div class="sub">team · ${x.games} maps</div></div></div>`).join("") +
      ps.map(x => `<div class="gi" data-go="#/profile/${x.id}">${avatar(x.name, `hsl(${hue(x.team_name)},60%,40%)`, 28)}<div><b>${esc(x.name)}</b><div class="sub">${esc(x.team_name)} · ${esc(x.agents.join(", "))}</div></div></div>`).join("") || `<div class="sub" style="padding:8px">Nothing found</div>`;
    box.classList.remove("hidden");
    $$(".gi", box).forEach(g => g.onclick = () => { location.hash = g.dataset.go; box.classList.add("hidden"); inp.value = ""; });
  }, 180); };
  document.addEventListener("click", (e) => { if (!e.target.closest(".search")) box.classList.add("hidden"); });
}
async function teamOptions(selected, blank) {
  const ts = await api("/api/teams?limit=400");
  ts.sort((a, b) => a.name.localeCompare(b.name));
  return `${blank ? `<option value="">${blank}</option>` : ""}${ts.map(t => `<option value="${t.id}" ${t.id === selected ? "selected" : ""}>${esc(t.name)}</option>`).join("")}`;
}
const mapOptions = (sel, all) => `${all ? `<option value="">${all}</option>` : ""}${MAPS.map(m => `<option value="${m}" ${m === sel ? "selected" : ""}>${cap(m)}</option>`).join("")}`;

/* ================= Matches ================= */
async function viewHome(q) {
  const team = q.team ?? STATE.team, map = q.map || "";
  setCrumbs([["Matches", "#/"]]); setCtx({ team_id: team || undefined });
  const [opts, series] = await Promise.all([teamOptions(team, "All teams"), api(`/api/series?team=${team}&limit=${team ? 60 : 40}`)]);
  const list = series.map(s => ({ ...s, maps: map ? s.maps.filter(m => m.map === map) : s.maps })).filter(s => s.maps.length);
  V.innerHTML = `<h1>Matches</h1><div class="sub">Pick a series, then a map. Every map has a full review for the team and for each player.</div>
  <div class="filters labelled"><label><span>Team</span><select id="fteam">${opts}</select></label><label><span>Map</span><select id="fmap">${mapOptions(map, "All maps")}</select></label></div>
  <div>${list.map(s => seriesCard(s, team)).join("") || "<div class='card sub'>No matches for this filter.</div>"}</div>`;
  const upd = () => { STATE.team = q1("#fteam").value; localStorage.setItem("ciq_team2", STATE.team); location.hash = `#/?team=${STATE.team}&map=${q1("#fmap").value}`; };
  q1("#fteam").onchange = upd; q1("#fmap").onchange = upd;
  bindLinks();
  qa(".series").forEach(card => card.addEventListener("click", (e) => { if (e.target.closest(".mapchip")) return; pickMap(JSON.parse(card.dataset.maps), card.dataset.title); }));
}
function seriesCard(s, focus) {
  const first = s.maps[0]; const ids = Object.keys(first.teams); const names = first.teams;
  let [a, b] = ids; if (focus && b === focus) [a, b] = [b, a];
  const wins = { [a]: 0, [b]: 0 }; s.maps.forEach(m => { if (m.winner in wins) wins[m.winner]++; });
  const wa = wins[a] > wins[b], wb = wins[b] > wins[a];
  const maps = JSON.stringify(s.maps.map((m, i) => ({ href: `#/review/${s.series_id}/${m.game_id}?focus=${a}`, n: i + 1, map: m.map, sa: m.score[a], sb: m.score[b], wa: m.winner === a }))).replace(/"/g, "&quot;");
  return `<div class="series" data-maps="${maps}" data-title="${esc(names[a])} vs ${esc(names[b])}">
    <div class="vs">${teamBadge(names[a], 34)}<span class="tn ${wa ? "win" : "lose"}">${esc(names[a])}</span>
      <span class="ss"><span class="${wa ? "up" : ""}">${wins[a]}</span> – <span class="${wb ? "up" : ""}">${wins[b]}</span></span>
      <span class="tn ${wb ? "win" : "lose"}">${esc(names[b])}</span>${teamBadge(names[b], 34)}</div>
    <div class="mapchips">${s.maps.map((m, i) => `<div class="mapchip" data-href="#/review/${s.series_id}/${m.game_id}?focus=${a}" title="Open the ${m.map} review">
      <b>Map ${i + 1} · ${esc(m.map)}</b><span><span class="${m.winner === a ? "up" : ""}">${m.score[a]}</span> – <span class="${m.winner === b ? "up" : ""}">${m.score[b]}</span></span></div>`).join("")}</div>
    <div class="meta">${esc(s.event)} · ${esc(s.stage)} · ${s.date}</div></div>`;
}

function pickMap(maps, title) {
  if (maps.length === 1) { location.hash = maps[0].href; return; }
  const m = document.createElement("div"); m.className = "modal";
  m.innerHTML = `<div class="mbox"><div class="row" style="justify-content:space-between"><h3 style="margin:0">${title}</h3><button class="x soft">×</button></div>
    <div class="sub" style="margin:4px 0 14px">Which map do you want to review?</div>
    <div class="mpick">${maps.map(x => `<a href="${x.href}"><b>Map ${x.n}</b><span class="mn">${esc(x.map)}</span><span class="${x.wa ? "up" : "down"}">${x.sa} – ${x.sb}</span></a>`).join("")}</div></div>`;
  document.body.appendChild(m);
  const close = () => m.remove();
  m.onclick = (e) => { if (e.target === m || e.target.closest(".x") || e.target.closest("a")) close(); };
  document.addEventListener("keydown", function esc1(e) { if (e.key === "Escape") { close(); document.removeEventListener("keydown", esc1); } });
}

/* ================= Match review ================= */
async function viewReview(sid, gid, q) {
  const tab = q.tab || (q.round ? "replay" : "overview");
  const rv = await api(`/api/review/${sid}/${gid}${q.focus ? "?focus=" + q.focus : ""}`);
  const F = rv.focus, O = rv.opponent, T = rv.teams, won = rv.winner === F;
  setCrumbs([["Matches", "#/"], [`${T[F]} vs ${T[O]}`, `#/?team=${F}`], [cap(rv.map), "#"]]);
  setCtx({ series_id: sid, game_id: gid, team_id: F, opponent_id: O, map: rv.map, team: T[F], opponent: T[O] });
  const base = `#/review/${sid}/${gid}?focus=${F}`;
  V.innerHTML = `
  <div class="scoreboard">
    <div class="sb-team">${teamBadge(T[F], 64)}<div><div class="nm">${esc(T[F])}</div><div class="res ${won ? "up" : "down"}">${won ? "WIN" : "LOSS"}</div></div></div>
    <div class="sb-mid"><div class="sb-score"><span class="${won ? "up" : ""}">${rv.final_score[F]}</span><span class="dash">:</span><span class="${!won ? "up" : ""}">${rv.final_score[O]}</span></div>
      <div class="sb-map">${esc(rv.map)}</div><div class="sb-ev">${esc(rv.event)} · ${rv.date}</div></div>
    <div class="sb-team right">${teamBadge(T[O], 64)}<div><div class="nm">${esc(T[O])}</div><div class="res ${!won ? "up" : "down"}">${!won ? "WIN" : "LOSS"}</div></div></div>
  </div>
  <div class="persp"><span class="sub">Review from the side of</span><div class="seg"><a class="on">${esc(T[F])}</a><a href="#/review/${sid}/${gid}?focus=${O}&tab=${tab}">${esc(T[O])}</a></div>
    <button class="ghost" style="margin-left:12px" onclick="location.hash='#/lab?team=${F}&them=${O}&map=${rv.map}'">Plan the rematch →</button></div>
  <div class="bigtabs">${[["overview", "📊", "Overview", "What decided the map, round by round"], ["replay", "▶", "Round replay", "Watch every round on the map, moment by moment"], ["players", "👥", "Player reviews", "Each player's mistakes and best plays"]].map(([k, i, l, d]) => `<a href="${base}&tab=${k}" class="${tab === k ? "on" : ""}"><span class="bi">${i}</span><span><b>${l}</b><small>${d}</small></span></a>`).join("")}</div>
  <div id="tabbody"></div>`;
  const body = q1("#tabbody");
  if (tab === "overview") overviewTab(body, rv, sid, gid, base);
  else if (tab === "players") playersTab(body, rv, sid, gid);
  else replayTab(body, rv, q.round);
  bindLinks();
}

function overviewTab(el, rv, sid, gid, base) {
  const F = rv.focus, O = rv.opponent, T = rv.teams;
  const ord = { high: 0, medium: 1, good: 2 };
  const ins = [...rv.insights].sort((a, b) => ord[a.severity] - ord[b.severity]);
  const mine = rv.players.filter(p => p.team === F), theirs = rv.players.filter(p => p.team !== F);
  el.innerHTML = `
  <div class="grid g32">
    <div class="card"><h2>What decided this map</h2>
      ${ins.map(i => `<div class="insight ${i.severity}">${esc(i.text)}${i.rounds ? ` <span class="sub">→ rounds ${i.rounds.map(n => `<a href="${base}&tab=replay&round=${n}">${n}</a>`).join(", ")}</span>` : ""}</div>`).join("")}</div>
    <div class="card"><h2>Player reviews</h2><div class="sub" style="margin-bottom:10px">Open a player to see their costliest moments on the map, explained, with what to change.</div>
      <div class="plist" style="grid-template-columns:1fr">${mine.map(p => playerCard(p, sid, gid, F)).join("")}</div></div>
  </div>
  <div class="card" style="margin-top:16px"><h2>${esc(T[F])}'s chance to win each round</h2>
    <div class="sub">Above the dashed line = ${esc(T[F])} was favoured. Every jump is a kill, plant or defuse. <span style="color:var(--blun)">▼ thrown</span> = was winning and lost, <span style="color:var(--brill)">▲ comeback</span>. Click a round to replay it.</div>
    <div id="evalgraph"></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h2>${esc(T[F])}</h2>${teamTable(mine, sid, gid)}</div>
    <div class="card"><h2>${esc(T[O])}</h2>${teamTable(theirs, sid, gid)}</div></div>`;
  drawEvalGraph(q1("#evalgraph"), rv, (i) => location.hash = `${base}&tab=replay&round=${rv.rounds[i].n}`);
}
function playerCard(p, sid, gid, F) {
  return `<div class="pcard" data-href="#/player/${sid}/${gid}/${p.id}">${avatar(p.name, p.team === F ? "#1f7fbf" : "#b03a4a")}
    <div><b>${esc(p.name)}</b><div class="sub">${esc(p.agents.join(", "))} · ${p.kills}/${p.deaths}</div></div>
    <span style="margin-left:auto">${badge(ratingOf(p.impact))}</span><span class="arrow">›</span></div>`;
}
async function playersTab(el, rv, sid, gid) {
  el.innerHTML = `<div class="loading">Reviewing all 10 players…</div>`;
  const d = await api(`/api/players_summary/${sid}/${gid}?focus=${rv.focus}`);
  const F = rv.focus, all = d.players, mvp = [...all].sort((a, b) => b.impact - a.impact)[0];
  const card = (p) => `<div class="card prev">
    <div class="row" style="gap:12px">${avatar(p.name, p.team === F ? "#1f7fbf" : "#b03a4a", 46)}<div><b style="font-size:16px">${esc(p.name)}</b> ${badge(p.rating)}<div class="sub">${esc(p.agents.join(", "))} · ${p.kills}/${p.deaths} · impact ${p.impact > 0 ? "+" : ""}${p.impact.toFixed(1)}</div></div>
      <a class="btnlink" href="#/player/${sid}/${gid}/${p.id}">Full review →</a></div>
    ${p.worst.length ? `<div class="mini bad"><b>Costliest moment · R${p.worst[0].round} · ${esc(p.worst[0].zone || "")}</b><span class="down">${(p.worst[0].swing * 100).toFixed(0)}%</span><div>${esc(p.worst[0].facts)}</div><div class="tipline">→ ${esc(p.worst[0].tip)}</div></div>` : ""}
    ${p.best.length ? `<div class="mini good"><b>Best play · R${p.best[0].round} · ${esc(p.best[0].zone || "")}</b><span class="up">+${(p.best[0].swing * 100).toFixed(0)}%</span><div>${esc(p.best[0].facts)}</div></div>` : ""}
    ${p.patterns[0] ? `<div class="sub" style="margin-top:8px">Pattern: ${esc(p.patterns[0])}</div>` : ""}</div>`;
  el.innerHTML = `
  <div class="card mvp"><div class="row" style="gap:16px">${avatar(mvp.name, mvp.team === F ? "#1f7fbf" : "#b03a4a", 64)}
    <div><div class="sub" style="text-transform:uppercase;letter-spacing:1px;font-weight:800">🏆 Player of the map</div><h2 style="margin:2px 0;font-size:24px;color:var(--txt);text-transform:none;letter-spacing:0">${esc(mvp.name)} ${badge(mvp.rating)}</h2>
      <div class="sub">${esc(d.teams[mvp.team])} · ${esc(mvp.agents.join(", "))} · ${mvp.kills}/${mvp.deaths} · added ${mvp.impact > 0 ? "+" : ""}${mvp.impact.toFixed(1)} pp of win chance per round</div></div>
    <a class="btnlink" style="margin-left:auto" href="#/player/${sid}/${gid}/${mvp.id}">See why →</a></div></div>
  <div class="sub" style="margin:14px 0 10px">Each card shows the player's costliest moment with what to change, and their best play. Open “Full review” for all moments on the map.</div>
  <div class="grid g2">${[F, rv.opponent].map(t => `<div><h2>${esc(d.teams[t])}</h2><div class="grid" style="gap:12px">${all.filter(p => p.team === t).sort((a, b) => b.impact - a.impact).map(card).join("")}</div></div>`).join("")}</div>`;
}
function teamTable(ps, sid, gid) {
  return `<table><tr><th>Player</th><th class="n">Rating</th><th class="n" title="Win chance added per round (percentage points)">Impact</th><th class="n">K / D</th><th class="n">First duels</th><th class="n">Big plays</th><th class="n">Costly deaths</th></tr>
  ${ps.map(p => `<tr class="clk" data-href="#/player/${sid}/${gid}/${p.id}"><td><b>${esc(p.name)}</b> <span class="sub">${esc(p.agents.join(", "))}</span></td>
    <td class="n">${badge(ratingOf(p.impact))}</td><td class="n ${p.impact >= 0 ? "up" : "down"}">${p.impact > 0 ? "+" : ""}${p.impact.toFixed(1)}</td>
    <td class="n">${p.kills} / ${p.deaths}</td><td class="n">${p.opening_kills}W · ${p.opening_deaths}L</td>
    <td class="n up">${p.grades.brilliant + p.grades.great}</td><td class="n down">${p.grades.mistake + p.grades.blunder}</td></tr>`).join("")}</table>`;
}
function drawEvalGraph(el, rv, onPick) {
  const W = 1240, H = 170, pad = 22, n = rv.rounds.length, w = (W - pad * 2) / n, F = rv.focus;
  let path = "", bars = "";
  rv.rounds.forEach((r, i) => {
    const tl = r.review.timeline, dur = tl[tl.length - 1].t || 1, flip = r.attacker !== F;
    tl.forEach((p, j) => { const x = pad + i * w + (p.t / dur) * (w - 2), v = flip ? 1 - p.wp_att : p.wp_att, y = pad + (1 - v) * (H - pad * 2); path += (i === 0 && j === 0 ? "M" : "L") + x.toFixed(1) + "," + y.toFixed(1); });
    const mark = r.tag === "thrown" ? `<text x="${pad + i * w + w / 2}" y="${H - 3}" text-anchor="middle" style="fill:var(--blun);font-size:13px">▼</text>` : r.tag === "comeback" ? `<text x="${pad + i * w + w / 2}" y="${H - 3}" text-anchor="middle" style="fill:var(--brill);font-size:13px">▲</text>` : "";
    bars += `<rect x="${pad + i * w + 1}" y="${pad}" width="${w - 2}" height="${H - pad * 2}" rx="3" fill="${r.won ? "rgba(61,220,151,.07)" : "rgba(255,90,106,.07)"}" data-i="${i}" style="cursor:pointer"/><text x="${pad + i * w + w / 2}" y="14" text-anchor="middle" style="fill:#8b9bb0;font-size:10px">${r.n}</text>${mark}`;
  });
  const mid = pad + (H - pad * 2) / 2;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%">${bars}<defs><clipPath id="ct"><rect x="0" y="0" width="${W}" height="${mid}"/></clipPath><clipPath id="cb"><rect x="0" y="${mid}" width="${W}" height="${H}"/></clipPath></defs>
    <path d="${path}L${W - pad},${mid}L${pad},${mid}Z" fill="rgba(47,181,255,.35)" clip-path="url(#ct)" pointer-events="none"/><path d="${path}L${W - pad},${mid}L${pad},${mid}Z" fill="rgba(255,90,106,.3)" clip-path="url(#cb)" pointer-events="none"/>
    <path d="${path}" fill="none" stroke="#dfe9f5" stroke-width="1.2" pointer-events="none"/><line x1="${pad}" x2="${W - pad}" y1="${mid}" y2="${mid}" stroke="#41536b" stroke-dasharray="4 4"/></svg>`;
  $$("rect[data-i]", el).forEach(r => r.onclick = () => onPick(+r.dataset.i));
}

/* ---------- replay ---------- */
function eventSentence(e, P, F) {
  const nm = (id) => id ? `<b style="color:${P[id]?.team === F ? "var(--c9)" : "var(--opp)"}">${esc(P[id]?.name || "?")}</b>` : "";
  if (e.type === "kill") return e.killer ? `${nm(e.killer)} killed ${nm(e.victim)} <span class="sub">· ${esc(e.vzone || "?")} · ${esc(e.weapon || "")}</span>${e.opening ? ' <span class="pill">first kill</span>' : ""}${e.traded ? ' <span class="pill">traded</span>' : ""}` : `${nm(e.victim)} died`;
  if (e.type === "plant") return `${nm(e.player)} planted on <b>${esc(e.site || "?")}</b>`;
  if (e.type === "defuse") return `${nm(e.player)} defused the spike`;
  return `Spike exploded`;
}
function replayTab(el, rv, roundN) {
  const F = rv.focus, T = rv.teams;
  el.innerHTML = `<div class="card"><div class="row" style="justify-content:space-between"><h2 style="margin:0">Pick a round</h2>
    <div class="legend" style="margin:0"><span><i class="dot" style="background:#12392b"></i>won</span><span><i class="dot" style="background:#3b1621"></i>lost</span><span style="color:var(--blun)">THROWN = was ≥85% and lost</span><span style="color:var(--brill)">COMEBK = won from ≤15%</span></div></div>
    <div class="rounds" style="margin-top:10px">${rv.rounds.map((r, i) => `<div class="rnd ${r.won ? "w" : "l"} ${r.n === 13 ? "half" : ""}" data-i="${i}" title="Round ${r.n}">
      <b>${r.n}</b><span class="t ${r.tag || ""}">${r.tag ? { thrown: "THROWN", comeback: "COMEBK", upset: "UPSET" }[r.tag] : r.side === "attacker" ? "ATK" : "DEF"}</span></div>`).join("")}</div></div>
  <div id="rdetail" style="margin-top:16px"></div>`;
  const pick = (i) => { qa(".rnd").forEach(x => x.classList.toggle("sel", +x.dataset.i === i)); roundView(q1("#rdetail"), rv, i); };
  qa(".rnd").forEach(x => x.onclick = () => pick(+x.dataset.i));
  let i0 = roundN ? rv.rounds.findIndex(r => r.n == roundN) : rv.rounds.findIndex(r => r.tag === "thrown");
  pick(Math.max(0, i0));
}
function roundView(el, rv, i) {
  const r = rv.rounds[i], F = rv.focus, T = rv.teams, P = r.players, flip = r.attacker !== F;
  const fwp = (v) => flip ? 1 - v : v, evs = r.review.events;
  const verdict = r.tag === "thrown" ? `<span class="down">Thrown</span>: ${esc(T[F])} reached ${pct(r.best_wp)} and lost` : r.tag === "comeback" ? `<span class="up">Comeback</span>: ${esc(T[F])} was at ${pct(r.worst_wp)} and won` : r.won ? `<span class="up">Won</span> · ${esc(r.win_type || "")}` : `<span class="down">Lost</span> · ${esc(r.win_type || "")}`;
  el.innerHTML = `<div class="card"><div class="row" style="justify-content:space-between;margin-bottom:12px">
      <h3 style="margin:0">Round ${r.n} · ${esc(T[F])} ${r.side === "attacker" ? "attacking" : "defending"} · ${verdict}</h3>
      <div class="row"><span class="pill">Buy ${r.buy[F]} vs ${r.buy[rv.opponent]}</span><span class="pill">Start ${pct(r.start_wp)}</span>${r.clutch ? `<span class="pill w">Clutch 1v${r.clutch.vs} · ${esc(P[r.clutch.player]?.name)}</span>` : ""}</div></div>
    <div class="replay">
      <div><div class="sub" style="margin-bottom:8px">Click a moment to replay just that moment (slow, on loop) with an explanation.</div>
        <div class="evlist">${evs.map((e, j) => { const sw = fwp(e.wp_att_after) - fwp(e.wp_att_before);
          return `<div class="ev" data-j="${j}"><span class="time">${fmtClock(e.t)}</span><span>${eventSentence(e, P, F)}</span>
          <span class="swing"><i style="width:${Math.min(100, Math.abs(sw) * 200)}%;background:${sw >= 0 ? "var(--good)" : "var(--opp)"}"></i></span>
          <span class="sw ${sw >= 0 ? "up" : "down"}">${sw >= 0 ? "+" : ""}${(sw * 100).toFixed(0)}%</span></div>`; }).join("")}</div>
        <div class="sub" style="margin-top:8px">% = change in ${esc(T[F])}'s chance to win the round.</div></div>
      <div><div class="mapwrap"><canvas width="900" height="900"></canvas>
          <div class="hud"><div class="box clock">1:40</div><div class="box alive"></div></div><div class="killfeed"></div><div class="caption" style="opacity:0"></div></div>
        <div class="ctl"><button class="playbtn">▶ Play round</button><input type="range" min="0" step="0.1"><span class="speed">${[1, 2, 4].map(s => `<a data-s="${s}" class="${s === 2 ? "on" : ""}">${s}×</a>`).join("")}</span></div>
        <div class="legend"><span><i class="dot" style="background:var(--c9)"></i>${esc(T[F])}</span><span><i class="dot" style="background:var(--opp)"></i>${esc(T[rv.opponent])}</span><span>✕ death</span><span>▲ spike</span><span>Every dot is a real position reported by GRID (about once per second); between two reports the player moves along the walkable path. Circle = agent initials, weapon under the name, ▲ = spike carrier, rings = abilities. Space = play/pause, ←/→ = moments.</span></div>
        <div class="momentbox card hidden"></div><div class="roster"></div></div>
    </div></div>`;
  window.REPLAY && window.REPLAY.stop();
  window.REPLAY = new Replay(el, rv, r);
}
const fmtClock = (t) => { const left = Math.max(0, 100 - t); return `${Math.floor(left / 60)}:${String(Math.floor(left % 60)).padStart(2, "0")}`; };

/* ---------- walkable-path movement between real GRID positions ---------- */
const MASKS = {};
async function loadMask(name) {
  if (MASKS[name] !== undefined) return MASKS[name];
  const img = await new Promise(res => { const im = new Image(); im.onload = () => res(im); im.onerror = () => res(null); im.src = `/api/mapmask/${name}`; });
  if (!img) return (MASKS[name] = null);
  const N = img.width, c = document.createElement("canvas"); c.width = c.height = N; const g = c.getContext("2d"); g.drawImage(img, 0, 0);
  const d = g.getImageData(0, 0, N, N).data, walk = new Uint8Array(N * N);
  for (let i = 0; i < N * N; i++) walk[i] = d[i * 4] > 127 ? 1 : 0;
  return (MASKS[name] = { N, walk });
}
function astar(mask, s, t) {
  const { N, walk } = mask, INF = 1e9;
  const g = new Float32Array(N * N).fill(INF), from = new Int32Array(N * N).fill(-1), closed = new Uint8Array(N * N);
  const heap = [], push = (f, i) => { heap.push([f, i]); let k = heap.length - 1; while (k > 0) { const p = (k - 1) >> 1; if (heap[p][0] <= heap[k][0]) break; [heap[p], heap[k]] = [heap[k], heap[p]]; k = p; } };
  const pop = () => { const top = heap[0], last = heap.pop(); if (heap.length) { heap[0] = last; let k = 0; for (;;) { const l = 2 * k + 1, r = l + 1; let m = k; if (l < heap.length && heap[l][0] < heap[m][0]) m = l; if (r < heap.length && heap[r][0] < heap[m][0]) m = r; if (m === k) break; [heap[m], heap[k]] = [heap[k], heap[m]]; k = m; } } return top; };
  const tx = t % N, ty = (t / N) | 0, h = (i) => Math.hypot(i % N - tx, ((i / N) | 0) - ty);
  g[s] = 0; push(h(s), s); let it = 0;
  while (heap.length && it++ < 20000) {
    const [, i] = pop(); if (i === t) break; if (closed[i]) continue; closed[i] = 1;
    const x = i % N, y = (i / N) | 0;
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
      if (!dx && !dy) continue; const nx = x + dx, ny = y + dy; if (nx < 0 || ny < 0 || nx >= N || ny >= N) continue;
      const j = ny * N + nx; if (!walk[j] || closed[j]) continue; const ng = g[i] + (dx && dy ? 1.414 : 1);
      if (ng < g[j]) { g[j] = ng; from[j] = i; push(ng + h(j), j); }
    }
  }
  if (from[t] < 0 && s !== t) return null;
  const path = []; for (let i = t; i !== -1 && i !== s; i = from[i]) path.push(i); path.push(s); return path.reverse();
}
function expandTracks(tracks, info, mask) {
  if (!mask || !info) return tracks;
  const N = mask.N;
  const toCell = (x, y) => { let cx = Math.floor((y * info.xMultiplier + info.xScalarToAdd) * N), cy = Math.floor((x * info.yMultiplier + info.yScalarToAdd) * N);
    cx = Math.max(0, Math.min(N - 1, cx)); cy = Math.max(0, Math.min(N - 1, cy)); let i = cy * N + cx; if (mask.walk[i]) return i;
    for (let r = 1; r <= 3; r++) for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) { const nx = cx + dx, ny = cy + dy; if (nx >= 0 && ny >= 0 && nx < N && ny < N && mask.walk[ny * N + nx]) return ny * N + nx; } return -1; };
  const toWorld = (i) => { const u = (i % N + 0.5) / N, v = (((i / N) | 0) + 0.5) / N; return [(v - info.yScalarToAdd) / info.yMultiplier, (u - info.xScalarToAdd) / info.xMultiplier]; };
  const out = {};
  for (const [pid, tr] of Object.entries(tracks)) {
    const res = [tr[0]];
    for (let k = 1; k < tr.length; k++) {
      const a = tr[k - 1], b = tr[k], d = Math.hypot(b[1] - a[1], b[2] - a[2]);
      if (d > 350) {
        const s = toCell(a[1], a[2]), t = toCell(b[1], b[2]); const path = s >= 0 && t >= 0 ? astar(mask, s, t) : null;
        if (path && path.length > 2) {
          const pts = [[a[1], a[2]], ...path.slice(1, -1).filter((_, q) => q % 2 === 0).map(toWorld), [b[1], b[2]]];
          const seg = pts.slice(1).map((p, q) => Math.hypot(p[0] - pts[q][0], p[1] - pts[q][1])), tot = seg.reduce((x, y) => x + y, 0) || 1;
          let acc = 0; for (let q = 1; q < pts.length - 1; q++) { acc += seg[q - 1]; res.push([a[0] + (b[0] - a[0]) * acc / tot, pts[q][0], pts[q][1], 1]); }
        }
      }
      res.push(b);
    }
    out[pid] = res;
  }
  return out;
}

const AGENT_ROLE = { jett: "D", raze: "D", reyna: "D", phoenix: "D", neon: "D", yoru: "D", iso: "D", waylay: "D",
  sova: "I", breach: "I", skye: "I", kayo: "I", fade: "I", gekko: "I", tejo: "I",
  omen: "C", brimstone: "C", viper: "C", astra: "C", harbor: "C", clove: "C",
  sage: "S", cypher: "S", killjoy: "S", chamber: "S", deadlock: "S", vyse: "S", veto: "S" };   // same table as clutchiq/v2/roles.py
const agentAbbr = (a) => (a || "?").replace(/[^a-z]/gi, "").slice(0, 2).toUpperCase();

class Replay {
  constructor(el, rv, r) {
    Object.assign(this, { el, rv, r, F: rv.focus, speed: 2, playing: false, moment: null, cam: { x: 0.5, y: 0.5, z: 1 }, camT: { x: 0.5, y: 0.5, z: 1 } });
    this.c = $("canvas", el); this.slider = $("input[type=range]", el); this.btn = $(".playbtn", el);
    this.dur = r.duration || (r.review.events.at(-1)?.t || 90) + 2;
    this.slider.max = this.dur; this.T = this.dur; this.slider.value = this.dur;
    this.deaths = {}; r.review.events.forEach(e => { if (e.type === "kill" && this.deaths[e.victim] == null) this.deaths[e.victim] = e.t; });
    this.slider.oninput = () => { this.exitMoment(); this.T = +this.slider.value; this.draw(); };
    this.btn.onclick = () => this.moment ? this.exitMoment() : (this.playing ? this.pause() : this.play());
    $$(".speed a", el).forEach(a => a.onclick = () => { this.speed = +a.dataset.s; $$(".speed a", el).forEach(x => x.classList.toggle("on", x === a)); });
    $$(".ev", el).forEach(row => row.onclick = () => this.enterMoment(+row.dataset.j));
    this.key = (e) => { if (e.target.closest("input,textarea")) return; if (e.code === "Space") { e.preventDefault(); this.btn.click(); }
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") { const evs = this.r.review.events; let j = this.moment ? this.moment.j : evs.findIndex(x => x.t > this.T) - 1; j = Math.max(0, Math.min(evs.length - 1, j + (e.key === "ArrowRight" ? 1 : -1))); this.enterMoment(j); } };
    document.addEventListener("keydown", this.key);
    this.tracks = r.tracks || {};
    Promise.all([loadMap(rv.map), loadMask(rv.map)]).then(([m, mask]) => { this.base = baseLayer(rv.map, this.c.width); this.tracks = expandTracks(r.tracks || {}, m.info, mask); this.draw(); });
    this.loop = this.loop.bind(this);
  }
  play() { if (this.T >= this.dur - 0.1) this.T = 0; this.playing = true; this.btn.textContent = "❚❚ Pause"; this.kick(); }
  pause() { this.playing = false; this.btn.textContent = this.moment ? "← Back to full round" : "▶ Play round"; }
  stop() { this.playing = false; this.dead = true; clearTimeout(this.hold); document.removeEventListener("keydown", this.key); }
  loop(now) {
    if (this.dead) return;
    const dt = Math.min(0.1, (now - this.last) / 1000); this.last = now;
    // smooth camera
    for (const k of ["x", "y", "z"]) this.cam[k] += (this.camT[k] - this.cam[k]) * Math.min(1, dt * 5);
    if (this.playing) {
      this.T += dt * (this.moment ? 0.6 : this.speed);
      if (this.moment && this.T >= this.moment.to) {
        this.T = this.moment.to; this.playing = false; clearTimeout(this.hold);
        this.hold = setTimeout(() => { if (this.moment && !this.dead) { this.T = this.moment.from; this.playing = true; } }, 1600);
      } else if (!this.moment && this.T >= this.dur) { this.T = this.dur; this.pause(); }
      this.slider.value = this.T;
    }
    this.draw();
    if (this.playing || this.moment || Math.abs(this.camT.z - this.cam.z) > 0.01) requestAnimationFrame(this.loop);
    else this.looping = false;
  }
  kick() { if (!this.looping) { this.looping = true; this.last = performance.now(); requestAnimationFrame(this.loop); } }
  enterMoment(j) {
    const e = this.r.review.events[j]; clearTimeout(this.hold);
    const at = e.vpos || e.pos || e.kpos;
    this.moment = { j, e, from: Math.max(0, e.t - 5), to: e.t + 1.8 };
    if (at) { const m = MAPCACHE[this.rv.map], P = xf(m.info, { width: 1, height: 1 }), [u, v] = P(at[0], at[1]);
      const k = e.kpos && e.vpos ? Math.hypot(...[0, 1].map(i => P(...e.kpos)[i] - P(...e.vpos)[i])) : 0;
      this.camT = { x: e.kpos && e.vpos ? (P(...e.kpos)[0] + u) / 2 : u, y: e.kpos && e.vpos ? (P(...e.kpos)[1] + v) / 2 : v, z: Math.max(1.6, Math.min(2.6, 0.55 / Math.max(k, 0.12))) }; }
    $$(".ev", this.el).forEach(x => x.classList.toggle("cur", +x.dataset.j === j));
    $$(".ev", this.el)[j]?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    const box = $(".momentbox", this.el); box.classList.remove("hidden");
    const P = this.r.players, sw = (this.r.attacker !== this.F ? -1 : 1) * (e.wp_att_after - e.wp_att_before);
    box.innerHTML = `<div class="mhead"><b>Moment · ${fmtClock(e.t)}</b><span class="sw ${sw >= 0 ? "up" : "down"}">${sw >= 0 ? "+" : ""}${(sw * 100).toFixed(0)}% for ${esc(this.rv.teams[this.F])}</span></div>
      <p style="margin:8px 0;font-size:15px">${eventSentence(e, P, this.F)}</p>${e.explain ? `<p style="margin:6px 0">${esc(e.explain)}</p>` : ""}
      ${e.tip && e.type === "kill" ? `<div class="tip"><b>Coaching note for ${esc(P[e.victim]?.name)}:</b> ${esc(e.tip)}</div>` : ""}
      <div class="sub">Slow-motion loop: 5 s before → 2 s after. ←/→ = previous/next moment, Space = back to the full round.</div>`;
    this.T = this.moment.from; this.playing = true; this.btn.textContent = "← Back to full round"; this.kick();
  }
  exitMoment() {
    if (!this.moment) return; clearTimeout(this.hold);
    this.moment = null; this.playing = false; this.camT = { x: 0.5, y: 0.5, z: 1 }; $(".momentbox", this.el).classList.add("hidden");
    $$(".ev", this.el).forEach(x => x.classList.remove("cur")); this.btn.textContent = "▶ Play round"; this.kick();
  }
  positions(T) {
    const out = {};
    for (const [pid, tr] of Object.entries(this.tracks)) {
      if (this.deaths[pid] != null && this.deaths[pid] <= T) continue;
      let lo = 0, hi = tr.length - 1;
      if (T <= tr[0][0]) { out[pid] = { x: tr[0][1], y: tr[0][2], age: 0 }; continue; }
      if (T >= tr[hi][0]) { out[pid] = { x: tr[hi][1], y: tr[hi][2], age: T - tr[hi][0] }; continue; }
      while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (tr[mid][0] <= T) lo = mid; else hi = mid; }
      const a = tr[lo], b = tr[hi], k = (T - a[0]) / Math.max(1e-6, b[0] - a[0]);
      const e = k * k * (3 - 2 * k) * 0.35 + k * 0.65;   // gentle ease so motion is not robotic
      let ra = lo; while (ra > 0 && tr[ra][3]) ra--;      // last real GRID sample
      out[pid] = { x: a[1] + (b[1] - a[1]) * e, y: a[2] + (b[2] - a[2]) * e, age: T - tr[ra][0] };
    }
    return out;
  }
  spikeState(T) {
    let st = null; for (const s of this.r.spike || []) { if (s[0] <= T) st = s; else break; }
    const planted = this.r.review.events.find(e => e.type === "plant" && e.t <= T);
    const defusing = (this.r.spike || []).filter(s => s[0] <= T && s[2].startsWith("defuse")).at(-1);
    return { carrier: st && st[2] === "up" && !planted ? st[1] : null, ground: st && st[2] === "drop" && !planted ? [st[3], st[4]] : null, planted, defusing: defusing && defusing[2] === "defuse_start" ? defusing : null };
  }
  draw() {
    const c = this.c, g = c.getContext("2d"), m = MAPCACHE[this.rv.map]; if (!m || !this.base) return;
    const T = this.T, r = this.r, F = this.F, W = c.width, s = W / 760, cam = this.cam;
    const P0 = xf(m.info, c);
    const P = (x, y) => { const [px, py] = P0(x, y); return [(px - cam.x * W) * cam.z + W / 2, (py - cam.y * W) * cam.z + W / 2]; };
    g.fillStyle = "#0a0f16"; g.fillRect(0, 0, W, W);
    const sw = W / cam.z; g.drawImage(this.base, cam.x * W - sw / 2, cam.y * W - sw / 2, sw, sw, 0, 0, W, W);
    const col = (pid) => r.players[pid]?.team === F ? "#2fb5ff" : "#ff5a6a";
    const z = Math.min(1.5, Math.sqrt(cam.z)), S = s * z;
    const pos = this.positions(T), screenPos = {}, labelSets = { names: [], weapons: [], abilities: [], dead: [] };
    for (const [pid, p] of Object.entries(pos)) screenPos[pid] = P(p.x, p.y);
    const R = 13 * S, crowdRadius = 3 * R, crowded = new Set();
    for (const [pid, [x, y]] of Object.entries(screenPos)) {
      let nearby = 0;
      for (const [other, [ox, oy]] of Object.entries(screenPos)) if (other !== pid && Math.hypot(x - ox, y - oy) <= crowdRadius) nearby++;
      if (nearby >= 2) crowded.add(pid);
    }
    // utility casts (last 2.5 s)
    for (const u of r.util || []) {
      if (u.t > T || T - u.t > 2.5 || !u.pos) continue;
      const [x, y] = P(...u.pos), k = (T - u.t) / 2.5;
      g.globalAlpha = 1 - k; g.strokeStyle = col(u.player); g.lineWidth = 2 * S; g.beginPath(); g.arc(x, y, (12 + 26 * k) * S, 0, 7); g.stroke();
      const nearby = Object.values(screenPos).filter(([px, py]) => Math.hypot(x - px, y - py) <= crowdRadius).length;
      if (!crowded.has(u.player) && nearby <= 2) labelSets.abilities.push({ text: (u.ability || "ability").replace(/-/g, " "), x, y: y + (30 + 20 * k) * S, h: 11 * S, dir: 1, font: `600 ${11 * S}px Inter`, color: "#e8eef6", alpha: 1 - k });
      g.globalAlpha = 1;
    }
    // trails (last 4 s)
    for (const [pid, tr] of Object.entries(this.tracks)) {
      if (this.deaths[pid] != null && this.deaths[pid] <= T) continue;
      const pts = tr.filter(p => p[0] <= T && T - p[0] < 3); if (pts.length < 2) continue;
      g.strokeStyle = col(pid); g.globalAlpha = 0.35; g.lineWidth = 2 * S; g.beginPath(); pts.forEach((p, i) => { const [x, y] = P(p[1], p[2]); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke(); g.globalAlpha = 1;
    }
    // deaths and kill lines
    let lastEv = null;
    for (const e of r.review.events) {
      if (e.t > T) break; lastEv = e;
      if (e.type === "kill" && e.vpos) {
        const [vx, vy] = P(...e.vpos), age = T - e.t;
        if (e.kpos && age < 2.5) { const [kx, ky] = P(...e.kpos); g.strokeStyle = col(e.killer); g.globalAlpha = 1 - age / 2.5; g.lineWidth = 3.5 * S; g.setLineDash([10 * S, 6 * S]); g.beginPath(); g.moveTo(kx, ky); g.lineTo(vx, vy); g.stroke(); g.setLineDash([]); g.globalAlpha = 1; }
        if (age < 0.6) { g.strokeStyle = "#fff"; g.globalAlpha = 1 - age / 0.6; g.lineWidth = 3; g.beginPath(); g.arc(vx, vy, (10 + 40 * age) * S, 0, 7); g.stroke(); g.globalAlpha = 1; }
        cross(g, vx, vy, col(e.victim), 9 * S, age < 1.5 ? 1 : 0.55);
        labelSets.dead.push({ text: r.players[e.victim]?.name || "", x: vx, y: vy + 22 * S, h: 11 * S, dir: 1, font: `${11 * S}px Inter`, color: "#cfd9e6", alpha: age < 1.5 ? 0.9 : 0.45 });
      }
    }
    // spike
    const sp = this.spikeState(T);
    if (sp.planted && sp.planted.pos) {
      const [x, y] = P(...sp.planted.pos), left = Math.max(0, 45 - (T - sp.planted.t));
      g.strokeStyle = "rgba(255,201,77,.9)"; g.lineWidth = 4 * S; g.beginPath(); g.arc(x, y, 24 * S, -Math.PI / 2, -Math.PI / 2 + 2 * Math.PI * left / 45); g.stroke();
      const pulse = 1 + 0.15 * Math.sin(T * 8); spike(g, x, y, S * pulse);
      if (sp.defusing) { g.strokeStyle = "#2fb5ff"; g.lineWidth = 4 * S; const k = Math.min(1, (T - sp.defusing[0]) / 7); g.beginPath(); g.arc(x, y, 32 * S, -Math.PI / 2, -Math.PI / 2 + 2 * Math.PI * k); g.stroke(); }
    } else if (sp.ground && sp.ground[0] != null) { const [x, y] = P(...sp.ground); spike(g, x, y, S * 0.8); g.fillStyle = "#ffc94d"; g.font = `700 ${10 * S}px Inter`; g.textAlign = "center"; g.fillText("dropped", x, y + 20 * S); }
    // players
    if (this.moment && this.moment.e.type === "kill" && T >= this.moment.e.t - 0.05 && this.moment.e.vpos) {
      const [vx, vy] = P(...this.moment.e.vpos); g.strokeStyle = "#ffc94d"; g.lineWidth = 3 * S; g.beginPath(); g.arc(vx, vy, 26 * S, 0, 7); g.stroke();
    }
    if (this.moment && this.moment.e.type === "kill") {
      const e = this.moment.e, v = pos[e.victim] || (e.vpos && { x: e.vpos[0], y: e.vpos[1] });
      if (v) { const vt = r.players[e.victim]?.team; let best = null;
        for (const [pid, p] of Object.entries(pos)) if (pid !== e.victim && p.age < 6 && r.players[pid]?.team === vt) { const d = Math.hypot(p.x - v.x, p.y - v.y); if (!best || d < best.d) best = { d, p }; }
        if (best && best.d > 250) { const [ax, ay] = P(v.x, v.y), [bx, by] = P(best.p.x, best.p.y); g.setLineDash([6, 6]); g.strokeStyle = "rgba(255,255,255,.8)"; g.lineWidth = 2; g.beginPath(); g.moveTo(ax, ay); g.lineTo(bx, by); g.stroke(); g.setLineDash([]);
          const lx = (ax + bx) / 2, ly = (ay + by) / 2; g.font = `700 ${13 * s}px Inter`; const txt = `${(best.d / 100).toFixed(0)} m to nearest teammate`, w = g.measureText(txt).width + 14;
          g.fillStyle = "rgba(10,15,22,.85)"; g.fillRect(lx - w / 2, ly - 12 * s, w, 22 * s); g.fillStyle = "#fff"; g.textAlign = "center"; g.fillText(txt, lx, ly + 4 * s); } }
    }
    for (const [pid, p] of Object.entries(pos)) {
      const [x, y] = screenPos[pid], pl = r.players[pid];
      g.globalAlpha = p.age > 8 ? 0.6 : 1;
      g.fillStyle = "#0a0f16"; g.beginPath(); g.arc(x, y, R + 3 * S, 0, 7); g.fill();
      g.fillStyle = col(pid); g.beginPath(); g.arc(x, y, R, 0, 7); g.fill();
      g.fillStyle = "#04121d"; g.font = `800 ${11 * S}px Inter`; g.textAlign = "center"; g.fillText(agentAbbr(pl?.agent), x, y + 4 * S);
      labelSets.names.push({ text: pl?.name || "", x, y: y - R - 6 * S, h: 12 * S, dir: -1, font: `700 ${12 * S}px Inter`, color: "#fff", alpha: p.age > 8 ? 0.6 : 1 });
      if (!crowded.has(pid)) labelSets.weapons.push({ text: pl?.weapon || "", x, y: y + R + 12 * S, h: 10 * S, dir: 1, font: `${10 * S}px Inter`, color: "#9fb3c8", alpha: p.age > 8 ? 0.6 : 1 });
      if (sp.carrier === pid) spike(g, x + R + 4 * S, y - R + 2 * S, S * 0.6);
      g.globalAlpha = 1;
    }
    const labels = declutterLabels([...labelSets.names, ...labelSets.weapons, ...labelSets.abilities, ...labelSets.dead], (text, font) => { g.font = font; return g.measureText(text).width; });
    g.textAlign = "center";
    for (const label of labels) { g.globalAlpha = label.alpha; g.fillStyle = label.color; g.font = label.font; g.fillText(label.text, label.x, label.y); }
    g.globalAlpha = 1;
    // HUD, kill feed, roster
    const alive = (t) => Object.keys(r.players).filter(pid => r.players[pid].team === t && !(this.deaths[pid] != null && this.deaths[pid] <= T)).length;
    $(".clock", this.el).innerHTML = sp.planted ? `<span style="color:var(--warn)">▲ ${Math.max(0, 45 - (T - sp.planted.t)).toFixed(0)}s</span>` : fmtClock(T);
    $(".alive", this.el).innerHTML = `<span style="color:var(--c9)">${alive(F)}</span> v <span style="color:var(--opp)">${alive(this.rv.opponent)}</span>`;
    const feed = r.review.events.filter(e => e.t <= T && T - e.t < 6).slice(-4);
    $(".killfeed", this.el).innerHTML = feed.map(e => `<div class="kf" style="opacity:${1 - (T - e.t) / 7}">${e.type === "kill" ? `<b style="color:${col(e.killer)}">${esc(r.players[e.killer]?.name || "")}</b><span class="w">${esc(e.weapon || "")}</span><b style="color:${col(e.victim)}">${esc(r.players[e.victim]?.name)}</b>` : e.type === "plant" ? `<b style="color:var(--warn)">▲ planted ${esc(e.site || "")}</b>` : e.type === "defuse" ? `<b style="color:var(--c9)">defused</b>` : `<b style="color:var(--warn)">detonated</b>`}</div>`).join("");
    const cap = $(".caption", this.el);
    if (lastEv && T - lastEv.t < 2.5) { cap.style.opacity = 1; cap.innerHTML = eventSentence(lastEv, r.players, F); } else cap.style.opacity = 0;
    const roster = (t) => Object.entries(r.players).filter(([, p]) => p.team === t).map(([pid, p]) => { const dead = this.deaths[pid] != null && this.deaths[pid] <= T;
      return `<div class="rp ${dead ? "dead" : ""}"><span class="ag" style="background:${t === F ? "#2fb5ff" : "#ff5a6a"}">${agentAbbr(p.agent)}</span><b>${esc(p.name)}</b><span class="sub">${esc(p.weapon || "")}</span>${sp.carrier === pid ? '<span style="color:var(--warn)">▲</span>' : ""}</div>`; }).join("");
    $(".roster", this.el).innerHTML = `<div>${roster(F)}</div><div>${roster(this.rv.opponent)}</div>`;
    qa && $$(".ev", this.el).forEach(x => x.classList.toggle("past", r.review.events[+x.dataset.j].t <= T && !this.moment));
  }
}

/* ---------- map drawing ---------- */
const MAPCACHE = {};
async function loadMap(name) {
  if (MAPCACHE[name]) return MAPCACHE[name];
  const info = await api(`/api/map/${name}`).catch(() => null);
  const img = await new Promise(res => { const im = new Image(); im.onload = () => res(im); im.onerror = () => res(null); im.src = `/api/mapimg/${name}`; });
  return (MAPCACHE[name] = { info, img });
}
function xf(info, c) { return (x, y) => [(y * info.xMultiplier + info.xScalarToAdd) * c.width, (x * info.yMultiplier + info.yScalarToAdd) * c.height]; }
function baseLayer(name, size, opt = {}) {
  const c = document.createElement("canvas"); c.width = c.height = size; drawBase(c, name, opt); return c;
}
function drawBase(c, name, opt = {}) {
  const m = MAPCACHE[name], g = c.getContext("2d");
  g.fillStyle = "#0a0f16"; g.fillRect(0, 0, c.width, c.height);
  if (!m || !m.info) return null;
  if (m.img) g.drawImage(m.img, 0, 0, c.width, c.height);
  const P = xf(m.info, c), s = c.width / 760; g.textAlign = "center";
  for (const co of m.info.callouts) {
    const [x, y] = P(co.x, co.y);
    if (co.region === "Site") { g.fillStyle = "rgba(255,201,77,.10)"; g.beginPath(); g.arc(x, y, 30 * s, 0, 7); g.fill(); g.fillStyle = "rgba(255,201,77,.9)"; g.font = `800 ${Math.max(14, 26 * s)}px Inter`; g.fillText(co.super, x, y + 9 * s); }
    else if (!opt.noLabels) { g.fillStyle = "rgba(205,220,240,.5)"; g.font = `${Math.max(9, 11 * s)}px Inter`; g.fillText(co.region === "Spawn" ? (co.super.startsWith("Att") ? "ATK spawn" : "DEF spawn") : co.region, x, y); }
  }
  return P;
}
function dot(g, x, y, col, label, s = 1, faded) {
  g.globalAlpha = faded ? 0.45 : 1; g.fillStyle = col; g.beginPath(); g.arc(x, y, 8 * s, 0, 7); g.fill(); g.strokeStyle = "#0a0f16"; g.lineWidth = 2.5 * s; g.stroke();
  if (label) { g.fillStyle = "#fff"; g.font = `600 ${12 * s}px Inter`; g.fillText(label, x, y - 14 * s); } g.globalAlpha = 1;
}
function cross(g, x, y, col, sz = 7, a = 1) { g.globalAlpha = a; g.strokeStyle = col; g.lineWidth = 3; g.beginPath(); g.moveTo(x - sz, y - sz); g.lineTo(x + sz, y + sz); g.moveTo(x + sz, y - sz); g.lineTo(x - sz, y + sz); g.stroke(); g.globalAlpha = 1; }
function spike(g, x, y, s = 1) { g.fillStyle = "#ffc94d"; g.beginPath(); g.moveTo(x, y - 12 * s); g.lineTo(x + 11 * s, y + 8 * s); g.lineTo(x - 11 * s, y + 8 * s); g.fill(); }
function declutterLabels(labels, measure) {
  const placed = [];
  for (const label of labels) {
    const width = measure(label.text, label.font), h = label.h;
    const overlaps = (y) => placed.some(p => label.x - width / 2 < p.x + p.width / 2 && label.x + width / 2 > p.x - p.width / 2 && y > p.y - p.h && y - h < p.y);
    let attempts = 0;
    while (attempts < 8 && overlaps(label.y)) { label.y += label.dir * h; attempts++; }
    placed.push({ x: label.x, y: label.y, width, h });
  }
  return labels;
}
function drawSnapshot(c, map, snap, F) {
  const P = drawBase(c, map, { noLabels: true }); if (!P) return;
  const g = c.getContext("2d"), v = snap.find(s => s.role === "victim");
  const pts = snap.map(s => ({ ...s, xy: P(s.x, s.y) }));
  if (v) {
    const [cx, cy] = P(v.x, v.y), tmp = document.createElement("canvas"); tmp.width = c.width; tmp.height = c.height; tmp.getContext("2d").drawImage(c, 0, 0);
    const z = 1.8, ox = cx - c.width / z / 2, oy = cy - c.height / z / 2; g.fillStyle = "#0a0f16"; g.fillRect(0, 0, c.width, c.height);
    g.drawImage(tmp, ox, oy, c.width / z, c.height / z, 0, 0, c.width, c.height); pts.forEach(p => p.xy = [(p.xy[0] - ox) * z, (p.xy[1] - oy) * z]);
  }
  const V0 = pts.find(p => p.role === "victim");
  if (V0) {
    const mates = pts.filter(p => p.team === V0.team && p !== V0);
    if (mates.length) { const near = mates.reduce((a, b) => Math.hypot(a.xy[0] - V0.xy[0], a.xy[1] - V0.xy[1]) < Math.hypot(b.xy[0] - V0.xy[0], b.xy[1] - V0.xy[1]) ? a : b);
      g.setLineDash([5, 5]); g.strokeStyle = "rgba(255,255,255,.65)"; g.lineWidth = 1.5; g.beginPath(); g.moveTo(...V0.xy); g.lineTo(...near.xy); g.stroke(); g.setLineDash([]); }
    const K = pts.find(p => p.role === "killer"); if (K) { g.strokeStyle = "#ff5a6a"; g.lineWidth = 2.5; g.beginPath(); g.moveTo(...K.xy); g.lineTo(...V0.xy); g.stroke(); }
  }
  g.textAlign = "center";
  pts.forEach(p => { if (p.role === "victim") { cross(g, p.xy[0], p.xy[1], "#fff", 10); g.fillStyle = "#fff"; g.font = "700 13px Inter"; g.fillText(p.name + " (died)", p.xy[0], p.xy[1] - 16); } else dot(g, p.xy[0], p.xy[1], p.team === F ? "#2fb5ff" : "#ff5a6a", p.name); });
}

/* ================= Player (one map) ================= */
async function viewPlayer(sid, gid, pid) {
  const pr = await api(`/api/player/${sid}/${gid}/${pid}`);
  const opp = Object.entries(pr.teams).find(([k]) => k !== pr.team);
  setCrumbs([["Matches", "#/"], [`${pr.teams[pr.team]} vs ${opp[1]}`, `#/review/${sid}/${gid}?focus=${pr.team}`], [cap(pr.map), `#/review/${sid}/${gid}?focus=${pr.team}`], [pr.name, "#"]]);
  setCtx({ series_id: sid, game_id: gid, team_id: pr.team, opponent_id: opp[0], player_id: pid, player: pr.name, map: pr.map, team: pr.teams[pr.team], opponent: opp[1] });
  await loadMap(pr.map);
  const r = pr.row;
  V.innerHTML = `
  <div class="row" style="justify-content:space-between;margin-bottom:16px">
    <div class="row" style="gap:16px">${avatar(pr.name, "#1f7fbf", 64)}<div><h1 style="margin:0">${esc(pr.name)} ${badge(pr.rating)}</h1>
      <div class="sub">${esc(r.agents.join(", "))} · ${esc(pr.teams[pr.team])} vs ${esc(opp[1])} · ${cap(pr.map)} · ${pr.won ? '<span class="up">WIN</span>' : '<span class="down">LOSS</span>'}</div></div></div>
    <div class="row"><button class="ghost" onclick="location.hash='#/profile/${pid}'">Career profile →</button><button id="askme">Ask about my game</button></div></div>
  <div class="grid g3">
    <div class="card stat"><div class="big ${r.impact >= 0 ? "up" : "down"}">${r.impact > 0 ? "+" : ""}${r.impact.toFixed(1)}</div><div class="sub">win chance you added per round (pp). 0 = average.</div></div>
    <div class="card stat"><div class="big">${r.kills} / ${r.deaths}</div><div class="sub">kills / deaths · ${r.opening_kills} first kills, ${r.opening_deaths} first deaths</div></div>
    <div class="card stat"><div class="big">${pr.mistakes.filter(m => m.swing <= -0.2).length}</div><div class="sub">deaths that cost your team 20%+ of a round</div></div></div>
  <div class="card" style="margin-top:16px"><h2>What to work on</h2>${pr.patterns.map(p => `<div class="insight high">${esc(p)}</div>`).join("")}</div>
  <h2 style="margin:24px 0 10px">Your costliest moments</h2><div class="moments">${pr.mistakes.map((m, i) => momentCard(m, i, pr, sid, gid, false)).join("") || "<div class='sub'>No costly deaths. Nice.</div>"}</div>
  <h2 style="margin:24px 0 10px">Your best plays</h2><div class="moments">${pr.best.map((m, i) => momentCard(m, i, pr, sid, gid, true)).join("") || "<div class='sub'>–</div>"}</div>`;
  qa("canvas[data-snap]").forEach(c => { const [k, i] = c.dataset.snap.split(":"); drawSnapshot(c, pr.map, (k === "b" ? pr.best : pr.mistakes)[+i].snapshot, pr.team); });
  q1("#askme").onclick = () => openChat("Where did I make mistakes and what should I change?");
}
function momentCard(m, i, pr, sid, gid, good) {
  return `<div class="card moment ${good ? "goodm" : ""}"><canvas width="640" height="640" data-snap="${good ? "b" : "m"}:${i}"></canvas>
    <div><div class="mhead"><b>Round ${m.round}</b> · ${fmtClock(m.t)} · ${esc(m.zone || "")}<span class="sw ${m.swing >= 0 ? "up" : "down"}">${m.swing >= 0 ? "+" : ""}${(m.swing * 100).toFixed(0)}% win chance</span></div>
      <p>${esc(m.facts)}</p><div class="tip"><b>${good ? "Why it worked" : "Try next time"}:</b> ${esc(m.tip)}</div>
      <a href="#/review/${sid}/${gid}?focus=${pr.team}&tab=replay&round=${m.round}">▶ Watch this round</a></div></div>`;
}

/* ================= Players & career ================= */
async function viewPlayers(q) {
  setCrumbs([["Players", "#/players"]]); setCtx({});
  V.innerHTML = `<h1>Players</h1><div class="sub">Every pro player in the data. Open one for their patterns across recent maps.</div>
    <div class="filters"><input id="pq" placeholder="Filter by player or team" value="${esc(q.q || "")}" style="width:320px"></div><div id="plist" class="plist"></div>`;
  const load = async () => { const ps = await api(`/api/players?q=${encodeURIComponent(q1("#pq").value)}&limit=60`);
    q1("#plist").innerHTML = ps.map(p => `<div class="pcard" data-href="#/profile/${p.id}">${avatar(p.name, `hsl(${hue(p.team_name)},55%,40%)`)}<div><b>${esc(p.name)}</b><div class="sub">${esc(p.team_name)} · ${esc(p.agents.join(", "))}</div></div><span class="arrow">›</span></div>`).join("");
    bindLinks(); };
  let t; q1("#pq").oninput = () => { clearTimeout(t); t = setTimeout(load, 200); };
  await load();
}
async function viewProfile(pid) {
  const p = await api(`/api/profile/${pid}`);
  setCrumbs([["Players", "#/players"], [p.name, "#"]]); setCtx({ player_id: pid, player: p.name, team_id: p.team, team: p.team_name });
  const maxI = Math.max(1, ...p.by_map.map(m => Math.abs(m.impact)));
  V.innerHTML = `
  <div class="row" style="gap:16px;margin-bottom:16px">${avatar(p.name, `hsl(${hue(p.team_name)},55%,40%)`, 64)}<div><h1 style="margin:0">${esc(p.name)} ${badge(ratingOf(p.avg_impact))}</h1>
    <div class="sub">${esc(p.team_name)} · ${esc(p.agents.join(", "))} · ${p.games_total} maps in the data (last ${p.games.length} analysed)</div></div></div>
  <div class="grid g3">
    <div class="card"><h2>Form, map by map</h2>${p.games.map(g => `<div class="kv2" style="grid-template-columns:1fr auto 54px;cursor:pointer" data-href="#/player/${g.series_id}/${g.game_id}/${pid}">
      <span><b style="text-transform:capitalize">${esc(g.map)}</b> <span class="sub">vs ${esc(g.opp)} · ${g.date}</span></span><span class="${g.won ? "up" : "down"}">${g.won ? "W" : "L"}</span>${badge(g.rating)}</div>`).join("")}</div>
    <div class="card"><h2>Best and worst maps</h2>${p.by_map.map(m => `<div class="kv2" style="grid-template-columns:90px 1fr 60px"><span style="text-transform:capitalize">${esc(m.map)}</span>
      <div class="bar"><i style="width:${Math.abs(m.impact) / maxI * 100}%;background:${m.impact >= 0 ? "var(--good)" : "var(--opp)"}"></i></div><b class="${m.impact >= 0 ? "up" : "down"}">${m.impact > 0 ? "+" : ""}${m.impact}</b></div>`).join("")}</div>
    <div class="card"><h2>How they usually die</h2>${p.mistake_types.map(t => `<div class="kv"><span>${esc(t.label)}</span><b>${t.n}</b></div>`).join("") || "<span class='sub'>–</span>"}
      <h2 style="margin-top:16px">Where</h2>${p.death_zones.map(z => `<div class="kv"><span>${esc(z.zone)}</span><b>${z.n}</b></div>`).join("")}</div></div>`;
  bindLinks();
}

/* ---------- team compositions: only the agents each player played in the data (names, no agent art) ---------- */
const agentName = (a) => String(a || "").split(/([/ -])/).map(cap).join("");
const smallTag = (x) => x.small_sample ? `<span class="pill small" title="Seen in fewer than 3 games: a hint, not a habit">small sample</span>` : "";
const compPills = (agents) => `<div class="comp">${agents.map(a => `<span class="pill ag">${esc(agentName(a))}</span>`).join("")}</div>`;
const compRow = (c) => `<div class="comprow">${compPills(c.agents)}<div class="sub">${c.games} map${c.games === 1 ? "" : "s"} · won ${c.won} (${pct(c.win_rate)}) · last ${esc(c.last)}${smallTag(c)}</div></div>`;
function agentPools(players) {
  if (!players.length) return "<span class='sub'>–</span>";
  return `<table class="pools"><tr><th>Player</th><th>Agents played · maps · win rate</th></tr>${players.map(p => `<tr class="clk" data-href="#/profile/${p.id}"><td><b>${esc(p.name)}</b><div class="sub">${p.games} map${p.games === 1 ? "" : "s"}</div></td>
    <td>${p.agents.map(a => `<span class="pill ${a.small_sample ? "faint" : "ag"}" title="${a.maps} map(s), won ${a.won}${a.small_sample ? " · small sample" : ""}">${esc(agentName(a.agent))} · ${a.maps} · ${pct(a.win_rate)}</span>`).join("")}</td></tr>`).join("")}</table>
    <div class="sub" style="margin-top:6px;font-size:12px">Faded = fewer than 3 maps (small sample).</div>`;
}
function expectedCompCard(E) {
  const th = E.them, us = E.us, m = cap(E.map);
  return `<div class="card"><h2>Expected comp</h2>
    ${th.comp ? `<div class="sub" style="margin-bottom:4px">${esc(th.name)}'s most played comp on ${m}: ${th.comp.games} of their ${th.games} maps (${pct(th.comp.share)})</div>${compRow(th.comp)}
      ${th.alternatives.length ? `<h3 style="margin-top:12px">Also seen</h3>${th.alternatives.map(compRow).join("")}` : ""}`
      : `<div class="sub">No full comp of ${esc(th.name)} on ${m} in the data.</div>`}
    <h3 style="margin-top:14px">Your comps on ${m}</h3>${us.comps.map(compRow).join("") || `<div class="sub">No full comp of ${esc(us.name)} on ${m} in the data.</div>`}</div>`;
}

/* ================= Strategy Lab ================= */
async function viewLab(q) {
  const team = q.team || STATE.team || "", them = q.them || "", map = q.map || "lotus", tab = q.tab || "plan";
  setCrumbs([["Strategy Lab", "#/lab"]]); setCtx({ team_id: team, opponent_id: them, map });
  const [o1, o2] = await Promise.all([teamOptions(team, "Choose your team"), teamOptions(them, "Choose the opponent")]);
  V.innerHTML = `<h1>Strategy Lab</h1><div class="sub">Your next match, planned from real rounds: what works for you, what fails for them, and the call for every phase.</div>
    <div class="filters labelled"><label><span>Your team</span><select id="lus">${o1}</select></label><span class="vsx">vs</span><label><span>Opponent</span><select id="lthem">${o2}</select></label><label><span>Map</span><select id="lmap">${mapOptions(map)}</select></label><button id="go">Build the plan</button></div><div id="lres"></div>`;
  q1("#go").onclick = () => location.hash = `#/lab?team=${q1("#lus").value}&them=${q1("#lthem").value}&map=${q1("#lmap").value}`;
  if (!team || !them) { q1("#lres").innerHTML = `<div class="card"><h3>Pick your team and the opponent</h3><div class="sub">Tip: open any match and press “Plan the rematch”.</div></div>`; return; }
  q1("#lres").innerHTML = `<div class="loading">Counting rounds and building the plan…</div>`;
  const P = await api(`/api/plan?us=${team}&them=${them}&map=${map}`);
  if (P.error) {
    q1("#lres").innerHTML = `<div class="card"><h3>Not enough data on ${cap(map)}</h3>
      <p class="sub">${esc(P.us.name)} has ${P.us.games} map(s) on ${cap(map)} in the data and ${esc(P.them.name)} has ${P.them.games}. A plan needs rounds from both teams.</p>
      ${P.common_maps.length ? `<h3 style="margin-top:14px">Maps where both teams have data</h3><div class="mpick">${P.common_maps.slice(0, 8).map(m => `<a href="#/lab?team=${team}&them=${them}&map=${m.map}"><span class="mn">${esc(m.map)}</span><span class="sub">${m.us} vs ${m.them} maps</span></a>`).join("")}</div>` : `<p>These two teams have no map in common in the data. Try another opponent.</p>`}</div>`;
    return;
  }
  setCtx({ team_id: team, opponent_id: them, map, team: P.us.name, opponent: P.them.name });
  const base = `#/lab?team=${team}&them=${them}&map=${map}`;
  q1("#lres").innerHTML = `
  <div class="scoreboard" style="margin-top:4px">
    <div class="sb-team">${teamBadge(P.us.name, 56)}<div><div class="nm">${esc(P.us.name)}</div><div class="sub">${P.us.games} maps on ${cap(map)}</div></div></div>
    <div class="sb-mid"><div class="sb-map" style="font-size:15px">${cap(map)}</div><div class="sb-ev">Game plan</div></div>
    <div class="sb-team right">${teamBadge(P.them.name, 56)}<div><div class="nm">${esc(P.them.name)}</div><div class="sub">${P.them.games} maps · ${P.them.record.won}-${P.them.record.lost}</div></div></div></div>
  <div class="bigtabs">${[["plan", "🧭", "Game plan", "The call for every phase"], ["map", "🗺", "On the map", "Where to hit, where they hit"], ["works", "✅", "What works", "Your habits that win and lose"], ["players", "🎯", "Their players", "Who to watch"]].map(([k, i, l, d]) => `<a href="${base}&tab=${k}" class="${tab === k ? "on" : ""}"><span class="bi">${i}</span><span><b>${l}</b><small>${d}</small></span></a>`).join("")}</div>
  <div id="labtab"></div>`;
  const el = q1("#labtab");
  if (tab === "plan") {
    el.innerHTML = `<div class="grid g32"><div class="card">${P.phases.map(p => `<div class="phase"><div><div class="ph">${esc(p.phase)}</div><span class="sidetag ${p.side}">${p.side === "both" ? "general" : p.side}</span></div>
      <div><div class="call">${esc(p.call)}</div><div class="why">Why: ${esc(p.why)}<span class="conf ${p.confidence}">● ${p.confidence} confidence</span></div></div></div>`).join("")}</div>
      <div>${P.expected_comp ? expectedCompCard(P.expected_comp) : ""}<div class="card" style="margin-top:${P.expected_comp ? 16 : 0}px"><h2>AI coach notes</h2><div id="pbrief" class="brief"><div class="sub" style="margin-bottom:10px">Turns the plan into the briefing you read to the team.</div><button id="pbtn">Write the briefing</button></div></div>
      <div class="card" style="margin-top:16px"><h2>Ask about this matchup</h2>${[`What should we do on pistol vs ${P.them.name}?`, `How do we beat ${P.them.name} on ${cap(map)}?`, `What works for us on ${cap(map)}?`].map(t => `<div class="chip" style="margin-bottom:8px;display:inline-block" data-ask="${esc(t)}">${esc(t)}</div>`).join(" ")}</div></div></div>`;
    q1("#pbtn").onclick = async () => { q1("#pbrief").innerHTML = `<div class="typing"><span></span><span></span><span></span></div>`; const b = await api(`/api/plan/brief?us=${team}&them=${them}&map=${map}`); q1("#pbrief").innerHTML = md(b.text) + `<div class="sub" style="margin-top:8px">source: ${b.source === "llm" ? "AI model" : "ClutchIQ rules engine"}</div>`; };
    qa("[data-ask]").forEach(c => c.onclick = () => openChat(c.dataset.ask));
  } else if (tab === "map") {
    el.innerHTML = `<div class="grid g2"><div class="card"><h2>When you attack: expected round win by site</h2><canvas id="mA" width="900" height="900" style="width:100%;border-radius:12px"></canvas></div>
      <div class="card"><h2>When you defend: where ${esc(P.them.name)} plant</h2><canvas id="mD" width="900" height="900" style="width:100%;border-radius:12px"></canvas></div></div>`;
    await loadMap(map);
    siteMap(q1("#mA"), map, Object.fromEntries(P.attack_plan.map(a => [a.site, { v: a.expected, label: `≈${pct(a.expected)} win`, sub: `you ${pct(a.our_postplant)} · their retake ${pct(a.their_retake)}` }])));
    siteMap(q1("#mD"), map, Object.fromEntries(P.defense_plan.map(a => [a.site, { v: 1 - (a.their_share || 0), size: a.their_share, label: `${pct(a.their_share)} of plants`, sub: a.our_retake != null ? `your retake ${pct(a.our_retake)}` : "" }])), true);
  } else if (tab === "works") {
    el.innerHTML = `<div class="grid g2"><div class="card"><h2 class="up">What works for ${esc(P.us.name)}</h2>${(P.works.length ? P.works : ["Not enough clear signals yet."]).map(w => `<div class="insight good">${esc(w)}</div>`).join("")}</div>
      <div class="card"><h2 class="down">What doesn't</h2>${(P.fails.length ? P.fails : ["Nothing is clearly failing."]).map(w => `<div class="insight high">${esc(w)}</div>`).join("")}</div></div>`;
  } else {
    el.innerHTML = `<div class="card"><table><tr><th>Player</th><th class="n">Rating</th><th class="n">First duels</th><th class="n">Op kills</th><th class="n">Clutches</th><th>Favourite spots</th></tr>
      ${P.their_players.map(p => `<tr class="clk" data-href="#/profile/${p.id}"><td>${avatar(p.name, "#b03a4a", 28)} <b>${esc(p.name)}</b> <span class="sub">${esc(p.agents.join(", "))}</span></td><td class="n">${badge(ratingOf(p.impact))}</td>
      <td class="n">${p.opening_kills}W · ${p.opening_deaths}L</td><td class="n">${p.op_kills}</td><td class="n">${p.clutches}</td><td>${esc(p.fav_zones.join(", "))}</td></tr>`).join("")}</table></div>`;
    bindLinks();
  }
}
function siteMap(c, map, data, defend) {
  const P = drawBase(c, map); if (!P) return; const g = c.getContext("2d"), s = c.width / 760;
  const sites = Object.fromEntries(MAPCACHE[map].info.callouts.filter(x => x.region === "Site").map(x => [x.super, x]));
  for (const [k, d] of Object.entries(data)) { const co = sites[k]; if (!co) continue; const [x, y] = P(co.x, co.y);
    const good = d.v >= 0.6, bad = d.v <= 0.45, col = defend ? "rgba(255,90,106,.4)" : good ? "rgba(61,220,151,.4)" : bad ? "rgba(255,90,106,.4)" : "rgba(255,201,77,.4)";
    const rad = (defend ? 30 + 90 * (d.size || 0) : 60) * s;
    g.fillStyle = col; g.beginPath(); g.arc(x, y, rad, 0, 7); g.fill();
    g.textAlign = "center"; g.fillStyle = "#fff"; g.font = `800 ${18 * s}px Inter`; g.fillText(d.label, x, y + rad + 22 * s);
    if (d.sub) { g.font = `${12 * s}px Inter`; g.fillStyle = "#cfe0f0"; g.fillText(d.sub, x, y + rad + 40 * s); } }
}

/* ================= Scouting ================= */
async function viewScout(q) {
  const team = q.team || "", map = q.map || "";
  setCrumbs([["Scouting", "#/scout"]]); setCtx({ opponent_id: team, map });
  V.innerHTML = `<h1>Scouting</h1><div class="sub">How a team plays, from their most recent maps.</div>
    <div class="filters labelled"><label><span>Team to scout</span><select id="st">${await teamOptions(team, "Choose a team")}</select></label><label><span>Map</span><select id="sm">${mapOptions(map, "All maps")}</select></label><button id="go">Scout</button></div><div id="sres"></div>`;
  q1("#go").onclick = () => location.hash = `#/scout?team=${q1("#st").value}&map=${q1("#sm").value}`;
  if (!team) return;
  q1("#sres").innerHTML = `<div class="loading">Scouting…</div>`;
  const [rep, C] = await Promise.all([api(`/api/scout/${team}?map=${map}`), api(`/api/comps/${team}?map=${map}`)]);
  setCtx({ opponent_id: team, opponent: rep.name, map });
  if (!rep.games) { q1("#sres").innerHTML = `<div class="card">No games for this team${map ? " on " + map : ""}.</div>`; return; }
  const A = rep.attack, D = rep.defense, E = rep.economy;
  const zl = (zs) => zs.map(z => `<div class="kv"><span>${esc(z.zone)}</span><b>${z.count} (${pct(z.share)})</b></div>`).join("") || "<span class='sub'>–</span>";
  q1("#sres").innerHTML = `
  <div class="row" style="gap:14px;margin:6px 0 16px">${teamBadge(rep.name, 56)}<div><h1 style="margin:0">${esc(rep.name)}</h1><div class="sub">${rep.games} recent maps${map ? " on " + cap(map) : ""} · record ${rep.record.won}-${rep.record.lost}</div></div></div>
  ${rep.small_sample ? `<div class="insight high" style="margin-bottom:16px">Small sample: only ${rep.games} map${rep.games === 1 ? "" : "s"}${map ? " on " + cap(map) : ""}. Treat these numbers as hints, not habits.</div>` : ""}
  <div class="card"><h2>How to beat them</h2>${rep.game_plan.map(p => `<div class="phase" style="grid-template-columns:110px 1fr"><span class="sidetag ${p.side}" style="height:fit-content">${p.side === "both" ? "general" : p.side === "attack" ? "you attack" : "you defend"}</span><div class="call" style="font-weight:500">${esc(p.text)}</div></div>`).join("")}</div>
  <div class="grid g3" style="margin-top:16px">
    <div class="card"><h2>Overview</h2><div class="kv"><span>Attack rounds won</span><b>${pct(A.round_win)}</b><span>Defense rounds won</span><b>${pct(D.round_win)}</b><span>Force after losing pistol</span><b>${pct(E.force_after_pistol_loss)}</b></div></div>
    <div class="card"><h2>When they attack</h2>${A.sites.map(s => `<div style="margin-bottom:9px"><div class="kv"><span>Plant <b>${esc(s.site)}</b> (${s.plants})</span><b>${pct(s.share)}</b></div><div class="bar"><i style="width:${(s.share || 0) * 100}%"></i></div><div class="sub">win ${pct(s.post_plant_win)} after planting</div></div>`).join("")}<h3 style="margin-top:10px">They win first fights at</h3>${zl(A.first_kill_zones)}</div>
    <div class="card"><h2>When they defend</h2>${D.retakes.map(s => `<div class="kv"><span>Retake <b>${esc(s.site)}</b> (${s.rounds})</span><b>${pct(s.retake_win)}</b></div>`).join("")}<h3 style="margin-top:10px">Their picks come from</h3>${zl(D.first_kill_zones)}<h3 style="margin-top:10px">They die first at</h3>${zl(D.first_death_zones)}</div></div>
  <div class="card" style="margin-top:16px"><h2>Compositions</h2><div class="grid g2">
    <div>${map ? `<h3>Most played comps on ${cap(map)} <span class="sub">(${C.games} maps)</span></h3>${C.comps.slice(0, 5).map(compRow).join("") || "<span class='sub'>No full comp in the data.</span>"}`
      : `<h3>Most played comps per map <span class="sub">(last ${C.games} maps)</span></h3>${C.by_map.map(m => `<div style="margin-top:10px"><b>${cap(m.map)}</b> <span class="sub">${m.games} map${m.games === 1 ? "" : "s"}</span>${m.comps.slice(0, 2).map(compRow).join("")}</div>`).join("") || "<span class='sub'>No full comp in the data.</span>"}`}</div>
    <div><h3>Player agent pools${map ? " on " + cap(map) : ""}</h3>${agentPools(C.players.slice(0, 7))}</div></div></div>
  <div class="card" style="margin-top:16px"><h2>Players</h2><table><tr><th>Player</th><th class="n">Rating</th><th class="n">First duels</th><th class="n">Op kills</th><th class="n">Clutches</th></tr>
    ${rep.players.map(p => `<tr class="clk" data-href="#/profile/${p.id}"><td><b>${esc(p.name)}</b> <span class="sub">${esc(p.agents.join(", "))}</span></td><td class="n">${badge(ratingOf(p.impact))}</td><td class="n">${p.opening_kills}W · ${p.opening_deaths}L</td><td class="n">${p.op_kills}</td><td class="n">${p.clutches}</td></tr>`).join("")}</table></div>`;
  bindLinks();
}

/* ================= About ================= */
async function viewAbout() {
  setCrumbs([["How it works", "#/about"]]); setCtx({});
  const st = await api("/api/status"), m = st.model;
  V.innerHTML = `<div class="card"><h1>How ClutchIQ works</h1>
  <p>Chess players review games with an engine that scores every position and shows the move that lost the advantage. ClutchIQ does the same for VALORANT, using official GRID match data from ${st.series} professional series.</p>
  <ol><li><b>Replay.</b> Every round becomes a sequence of moments: who is alive, where they stand, the spike, time left and equipment.</li>
  <li><b>Evaluate.</b> A model trained on ${m.train_states.toLocaleString()} moments estimates each team's chance to win the round (AUC ${m.auc}).</li>
  <li><b>Explain.</b> For every death: distance to the nearest teammate, trade or not, numbers, spike. That becomes one sentence and one tip.</li>
  <li><b>Plan.</b> Rounds are counted by plant site, retake, first-kill spot and buy, then turned into a phase-by-phase game plan against a specific opponent.</li>
  <li><b>Comps.</b> A composition is the five agents a team's players actually played on a map in the data, nothing else. Anything seen in fewer than 3 games is marked as a small sample.</li>
  <li><b>Ask.</b> The assistant answers using those same numbers. When ClutchIQ knows the answer (plans, rounds, players, picks, comps, “who is their duelist?”, and follow-ups like “why?”, “are you sure?” or “and on Haven?”) it shows its own text, word for word, with no AI model. Common concepts (trades, economy, roles, retakes…) come from a short built-in glossary, marked as general VALORANT knowledge. Only other questions go to an AI model (Claude or Ollama), which must use ClutchIQ's tools; a check throws away any reply with a number that is not in the data, and if Ollama needs more than 60 s the offline engine answers. It remembers the last 10 messages, and each answer shows who wrote it.</li></ol>
  <p class="sub">Map floor plans are drawn from where players actually stood. Team badges are generated monograms. No game art or third-party logos are used.</p>
  <h2>Is the model honest? Checked on matches it never saw</h2><table><tr><th>Predicted</th><th class="n">Average prediction</th><th class="n">What actually happened</th><th class="n">Moments</th></tr>
  ${m.calibration.map(c => `<tr><td>${(c[0] * 100).toFixed(0)}–${(c[0] * 100 + 10).toFixed(0)}%</td><td class="n">${pct(c[1], 1)}</td><td class="n">${pct(c[2], 1)}</td><td class="n">${c[3]}</td></tr>`).join("")}</table></div>`;
}

/* ================= Assistant (draggable orb) ================= */
const CHAT_MIN = { w: 320, h: 360 }, CHAT_NARROW = 600;   // at or below CHAT_NARROW px the chat is always full width
const CHAT_DEF = { w: 440, h: 600 }, CHAT_GAP = 14, CHAT_PAD = 8;   // gap to the robot, margin to the window edges
const ORB_W = 70, ORB_H = 78;
const RZ_CURSOR = { n: "ns-resize", s: "ns-resize", e: "ew-resize", w: "ew-resize", nw: "nwse-resize", se: "nwse-resize", ne: "nesw-resize", sw: "nesw-resize" };
function loadChatSize() {
  try { const s = JSON.parse(localStorage.getItem("ciq_chat") || "null"); return { w: +s?.w || CHAT_DEF.w, h: +s?.h || CHAT_DEF.h }; }
  catch { return { ...CHAT_DEF }; }
}
function saveChatSize(s) { try { localStorage.setItem("ciq_chat", JSON.stringify({ w: s.w, h: s.h })); } catch { /* storage full or blocked: size just isn't remembered */ } }
let HIST = [];
const HIST_MAX = 10;   // messages of memory sent with each question, so "why?" or "and on Haven?" work
function engineLabel(res) {
  const name = res.engine || { claude: "Claude", "local-llm": "Local model", offline: "Offline" }[res.source] || res.source;
  if (res.mode === "facts") {
    if (res.intent === "glossary") return "Answered by ClutchIQ's glossary (general VALORANT knowledge, no AI model)";
    if (["greeting", "thanks", "joke", "capabilities"].includes(res.intent)) return "Answered by ClutchIQ";
    return "Answered by ClutchIQ from the match data (no AI model needed)";
  }
  if (res.source === "offline") {
    const by = res.rejected_engine, why = {
      guard: `${by}'s reply had a number that is not in the data (${(res.unverified || []).join(", ")}), so it was discarded`,
      timeout: `${by} took too long`, error: `${by} failed` }[res.fallback];
    return why ? `Answered by the offline engine · ${why}` : "Answered by the offline engine (no AI model running)";
  }
  const how = { general: " · general knowledge", tools: " · using ClutchIQ tools" }[res.mode] || "";
  return `Answered by ${name}${res.model ? ` · ${res.model}` : ""}${how}`;
}
function initChat() {
  const face = (cls) => `<div class="bot ${cls}"><i class="ant"></i><div class="head"><div class="visor"><div class="eyes"><i></i><i></i></div><div class="mouth"></div></div></div></div>`;
  document.body.insertAdjacentHTML("beforeend", `<div id="orb" title="Ask ClutchIQ">${face("")}</div>
  <div id="chat" class="hidden">${["n", "s", "e", "w"].map(d => `<div class="rz edge ${d}" data-d="${d}"></div>`).join("")}<div class="rz grip" title="Drag to resize"></div>
  <div class="chead">${face("mini")}<div><b>Clutch</b><div class="cstat"><i></i><span id="cctx">ready</span></div></div><button class="x" id="cclose" title="Close">×</button></div>
  <div id="cmsgs"><div class="msg ai">Hey, I'm <b>Clutch</b> 👋 I read every round of 857 pro matches. Ask me about a round, a player's mistakes, picks & bans, or how to beat a team — in English or Română.</div></div>
  <div id="cchips"></div><form id="cform"><input id="cin" placeholder="Ask Clutch anything…" autocomplete="off"><button title="Send">➤</button></form></div>`);
  const orb = $("#orb"), chat = $("#chat");
  const saved = JSON.parse(localStorage.getItem("ciq_orb") || "null");
  let x = saved?.x ?? innerWidth - 90, y = saved?.y ?? innerHeight - 100;
  const place = () => { x = Math.min(Math.max(10, x), innerWidth - 72); y = Math.min(Math.max(10, y), innerHeight - 72); orb.style.left = x + "px"; orb.style.top = y + "px"; placeTip(); };
  place();
  let drag = null;
  orb.addEventListener("pointerdown", (e) => { drag = { dx: e.clientX - x, dy: e.clientY - y, moved: 0 }; orb.setPointerCapture(e.pointerId); orb.classList.add("dragging"); });
  orb.addEventListener("pointermove", (e) => { if (!drag) return; const nx = e.clientX - drag.dx, ny = e.clientY - drag.dy; drag.moved += Math.abs(nx - x) + Math.abs(ny - y); x = nx; y = ny; place(); if (!chat.classList.contains("hidden")) posChat(); });
  orb.addEventListener("pointerup", () => { if (!drag) return; orb.classList.remove("dragging");
    if (drag.moved < 6) toggleChat(); else { x = x + 31 < innerWidth / 2 ? 14 : innerWidth - 76; place(); localStorage.setItem("ciq_orb", JSON.stringify({ x, y })); if (!chat.classList.contains("hidden")) setTimeout(posChat, 360); }
    drag = null; });
  window.addEventListener("resize", () => { place(); if (!chat.classList.contains("hidden")) posChat(); });
  // size: the user drags the edges away from the robot (plus one grip in the far corner); remembered in localStorage.
  // The chat sits beside the robot, CHAT_GAP px away, aligned with its bottom (or its top when the robot is in the upper half).
  const size = loadChatSize(), grip = $(".rz.grip", chat);
  const narrow = () => innerWidth <= CHAT_NARROW;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(v, hi));
  const setRect = (l, t, w, h) => Object.assign(chat.style, { left: l + "px", top: t + "px", width: w + "px", height: h + "px" });
  const posChat = () => {
    const P = CHAT_PAD, G = CHAT_GAP, orbRight = x + ORB_W / 2 >= innerWidth / 2, orbLow = y + ORB_H / 2 >= innerHeight / 2;
    let l, t, w, h, fv, fh = "";
    if (narrow()) {   // full width, above the robot (below it when there is more room there)
      const above = y - G - P, below = innerHeight - (y + ORB_H + G) - P, up = above >= below;
      l = P; w = innerWidth - 2 * P;
      h = Math.min(Math.max(CHAT_MIN.h, size.h), Math.max(0, up ? above : below));
      t = up ? y - G - h : y + ORB_H + G; fv = up ? "n" : "s";
    } else {
      const room = orbRight ? x - G - P : innerWidth - (x + ORB_W + G) - P;
      w = Math.min(Math.max(CHAT_MIN.w, size.w), Math.max(0, room));
      l = orbRight ? x - G - w : x + ORB_W + G; fh = orbRight ? "w" : "e";
      const b = Math.min(y + ORB_H, innerHeight - P), tt = Math.max(y, P);
      h = Math.min(Math.max(CHAT_MIN.h, size.h), orbLow ? b - P : innerHeight - P - tt);
      t = orbLow ? b - h : tt; fv = orbLow ? "n" : "s";
    }
    const free = fv + fh;   // e.g. "nw": top edge, left edge and the top-left grip
    $$(".rz.edge", chat).forEach(el => el.hidden = !free.includes(el.dataset.d));
    grip.hidden = !fh; grip.dataset.d = free; chat.dataset.grip = fh ? free : "";
    chat.classList.toggle("narrow", narrow());
    chat.style.transformOrigin = `${orbLow ? "bottom" : "top"} ${orbRight ? "right" : "left"}`;
    setRect(l, t, w, h); };
  $$(".rz", chat).forEach(hd => hd.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault(); e.stopPropagation();
    try { hd.setPointerCapture(e.pointerId); } catch { /* window listeners below still track the pointer */ }
    const d = hd.dataset.d, sx = e.clientX, sy = e.clientY, P = CHAT_PAD, wide = !narrow();
    const l0 = parseFloat(chat.style.left), t0 = parseFloat(chat.style.top);
    const r0 = l0 + parseFloat(chat.style.width), b0 = t0 + parseFloat(chat.style.height);
    const root = document.documentElement; root.style.setProperty("--rzc", RZ_CURSOR[d]); root.classList.add("chat-resizing");
    const move = (ev) => {
      if (ev.pointerId !== e.pointerId) return;
      const dx = ev.clientX - sx, dy = ev.clientY - sy; let l = l0, t = t0, r = r0, b = b0;
      if (d.includes("w")) l = clamp(l0 + dx, P, r0 - CHAT_MIN.w);
      if (d.includes("e")) r = clamp(r0 + dx, l0 + CHAT_MIN.w, innerWidth - P);
      if (d.includes("n")) t = clamp(t0 + dy, P, b0 - CHAT_MIN.h);
      if (d.includes("s")) b = clamp(b0 + dy, t0 + CHAT_MIN.h, innerHeight - P);
      setRect(l, t, r - l, b - t); };
    const end = (ev) => {
      if (ev.pointerId !== e.pointerId) return;
      removeEventListener("pointermove", move); removeEventListener("pointerup", end); removeEventListener("pointercancel", end);
      root.classList.remove("chat-resizing");
      if (wide) size.w = Math.round(parseFloat(chat.style.width));
      size.h = Math.round(parseFloat(chat.style.height)); saveChatSize(size); posChat(); };
    addEventListener("pointermove", move); addEventListener("pointerup", end); addEventListener("pointercancel", end);
  }));
  window.toggleChat = () => { chat.classList.toggle("hidden"); if (!chat.classList.contains("hidden")) { posChat(); $("#cin").focus(); $("#orbtip")?.remove(); } };
  window.openChat = (qq) => { if (chat.classList.contains("hidden")) toggleChat(); if (qq) send(qq); };
  $("#cclose").onclick = () => chat.classList.add("hidden");
  $("#cform").onsubmit = (e) => { e.preventDefault(); const v = $("#cin").value.trim(); if (v) send(v); };
  if (!localStorage.getItem("ciq_tip")) setTimeout(() => {
    document.body.insertAdjacentHTML("beforeend", `<div id="orbtip">Need help reading a match? Drag me anywhere, click to ask. 👋</div>`);
    const t = $("#orbtip"); t.style.maxWidth = "260px"; placeTip(); localStorage.setItem("ciq_tip", 1); setTimeout(() => t.remove(), 6000);
  }, 1500);
  renderChips();
}
function renderChips() {
  const c = STATE.ctx, el = $("#cchips"); if (!el) return;
  const chips = [];
  if (c.player) chips.push(`Where did ${c.player} make mistakes?`);
  if (c.series_id) chips.push("Why did we lose this map?", "Explain the most important round");
  if (c.opponent && c.map && c.team_id) chips.push(`How do we beat ${c.opponent} on ${cap(c.map)}?`);
  if (c.team_id && c.map) chips.push(`What works for us on ${cap(c.map)}?`);
  if (!chips.length) chips.push("What can you do?");
  el.innerHTML = chips.slice(0, 4).map(t => `<span class="chip">${esc(t)}</span>`).join("");
  $$(".chip", el).forEach(ch => ch.onclick = () => send(ch.textContent));
  $("#cctx").textContent = [c.team, c.opponent && "vs " + c.opponent, c.map && cap(c.map)].filter(Boolean).join(" · ") || "general";
}
const THINK = ["Reading the match data…", "Running the win-probability engine…", "Checking trades and distances…", "Comparing with their recent maps…", "Writing it in plain words…"];
async function send(text) {
  const box = $("#cmsgs");
  box.insertAdjacentHTML("beforeend", `<div class="msg me">${esc(text)}</div><div class="msg ai thinking"><div class="typing"><span></span><span></span><span></span></div><div class="tstat">Thinking…</div></div>`);
  box.scrollTop = box.scrollHeight; $("#cin").value = ""; $("#orb").classList.add("busy");
  // with a model running: "Thinking with Ollama… 12 s" (the server falls back to the offline engine after its time budget)
  let k = 0, eng = null; const t0 = Date.now();
  api("/api/chat/engine").then(e => { eng = e.engine !== "Offline" ? e : null; thinkText(); }).catch(() => {});
  const thinkText = () => { const t = $(".thinking .tstat", box); if (!t) return;
    if (!eng) { t.textContent = THINK[k++ % THINK.length]; return; }
    const s = Math.round((Date.now() - t0) / 1000);
    t.textContent = eng.timeout && s >= eng.timeout ? `${eng.engine} is taking too long, switching to the offline engine…` : `Thinking with ${eng.engine}… ${s} s`; };
  const tick = setInterval(thinkText, 1000);
  let q = text;
  try {
    if (/most important round/i.test(text) && STATE.ctx.series_id) {
      const rv = await api(`/api/review/${STATE.ctx.series_id}/${STATE.ctx.game_id}?focus=${STATE.ctx.team_id}`);
      const r = rv.rounds.find(r => r.tag === "thrown") || rv.rounds.reduce((a, b) => (b.best_wp - b.worst_wp) > (a.best_wp - a.worst_wp) ? b : a);
      q = `Explain round ${r.n}`;
    }
    const [res] = await Promise.all([
      api("/api/chat", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ message: q, context: STATE.ctx, history: HIST }) }),
      new Promise(r => setTimeout(r, 700))]);
    clearInterval(tick); $(".thinking", box)?.remove();
    const el = document.createElement("div"); el.className = "msg ai"; box.appendChild(el);
    $("#orb").classList.add("talk"); $("#chat .bot.mini")?.classList.add("talk");
    await typewrite(el, res.answer, box);
    $("#orb").classList.remove("talk"); $("#chat .bot.mini")?.classList.remove("talk");
    el.insertAdjacentHTML("beforeend", `<div class="src">${esc(engineLabel(res))}</div>`);
    HIST.push({ role: "user", content: q }, { role: "assistant", content: res.answer }); HIST = HIST.slice(-HIST_MAX);
  } catch (e) { clearInterval(tick); const t = $(".thinking", box); if (t) t.innerHTML = "Something went wrong: " + esc(e.message); }
  $("#orb").classList.remove("busy");
  box.scrollTop = box.scrollHeight;
}
async function typewrite(el, text, box) {
  const words = text.split(/(\s+)/); let acc = "";
  for (let i = 0; i < words.length; i++) {
    acc += words[i]; if (i % 3 === 0 || i === words.length - 1) { el.innerHTML = md(acc); box.scrollTop = box.scrollHeight; await new Promise(r => setTimeout(r, 14)); }
  }
}

function placeTip() {
  const t = $("#orbtip"), orb = $("#orb"); if (!t || !orb) return;
  const x = parseFloat(orb.style.left), y = parseFloat(orb.style.top);
  t.style.top = Math.max(8, y + 4) + "px"; t.style.left = t.style.right = "";
  if (x > innerWidth / 2) t.style.right = (innerWidth - x + 12) + "px"; else t.style.left = (x + 74) + "px";
}

/* ---- the orb's personality: eyes follow the cursor, contextual nudges, little jokes ---- */
const NUDGES = {
  review: (c) => [`This map has a story. Want me to explain the most important round?`, "Explain the most important round"],
  player: (c) => [`Want ${c.player}'s 3 biggest mistakes in plain words?`, `Where did ${c.player} make mistakes?`],
  lab: (c) => c.opponent ? [`Ask me what to do on pistol vs ${c.opponent}.`, `What should we do on pistol vs ${c.opponent}?`] : null,
  scout: (c) => c.opponent ? [`Want the 3 things that beat ${c.opponent}?`, `How do we beat ${c.opponent}?`] : null,
  home: () => [["Tip: click any match card, I'll ask which map you want.", null], ["Fun fact: a death that gets traded within 5 s only costs half in my book. 😉", null], ["Bored? Ask me for a VALORANT joke.", "Tell me a joke"]][Math.floor(Math.random() * 3)],
};
let lastNudge = 0, nudgeTimer = null;
function nudge(kind) {
  clearTimeout(nudgeTimer); $("#orbtip")?.remove();
  const now = Date.now(); if (now - lastNudge < 45000 || !$("#chat").classList.contains("hidden")) return;
  nudgeTimer = setTimeout(() => {
    const f = NUDGES[kind]; const n = f && f(STATE.ctx); if (!n || !$("#chat").classList.contains("hidden")) return;
    lastNudge = Date.now(); $("#orbtip")?.remove();
    const orb = $("#orb"), x = parseFloat(orb.style.left), y = parseFloat(orb.style.top);
    document.body.insertAdjacentHTML("beforeend", `<div id="orbtip" class="${n[1] ? "clickable" : ""}">${esc(n[0])}${n[1] ? '<span class="go">Ask →</span>' : ""}</div>`);
    const t = $("#orbtip"); t.style.maxWidth = "280px"; placeTip();
    orb.classList.add("wave"); setTimeout(() => orb.classList.remove("wave"), 1200);
    if (n[1]) t.onclick = () => { t.remove(); openChat(n[1]); };
    setTimeout(() => t.remove(), 9000);
  }, 2500);
}
document.addEventListener("pointermove", (e) => {
  const orb = $("#orb"); if (!orb) return; const r = orb.getBoundingClientRect();
  const dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2), d = Math.hypot(dx, dy) || 1;
  const k = Math.min(4, d / 40); $(".eyes", orb).style.transform = `translate(${dx / d * k}px, ${dy / d * k}px)`;
});
setInterval(() => { const o = $("#orb"); if (o && !o.classList.contains("dragging")) { o.classList.add("idle"); setTimeout(() => o.classList.remove("idle"), 900); } }, 22000);

boot();
