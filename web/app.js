"use strict";
const $=id=>document.getElementById(id);
const SIDE_COL={blue:"#426983",red:"#a2615c"};
const TERRAIN={plain:"#d0c8aa",forest:"#9ba685",hill:"#bdb19b",town:"#b9b39e",river:"#87a4ad",ford:"#9db5b2"};
const S=28, SQ=Math.sqrt(3);
let state=null,selected=null,plotting=false,busy=false,fog=true,coords=false;
let tiles=new Map(),visible=new Set(),camera={x:0,y:0,z:1},drag=null,hover=null,firstFit=true;
const canvas=$("map"), ctx=canvas.getContext("2d");
const key=(q,r)=>q+","+r;
const title=s=>s?String(s).replace(/(^|\s)\S/g,c=>c.toUpperCase()):"";
function node(tag,text,cls){
  const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;
}
function locate(q,r){return {x:S*SQ*(q+r/2),y:S*1.5*r}}
function setStatus(text,error=false){$("status").textContent=text;$("status").classList.toggle("error",error)}
async function json(url,body){
  const res=await fetch(url,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const data=await res.json();
  if(!res.ok)throw Error(data.error||"Request failed.");
  return data;
}
let replay = null;
let playback = null;
let preview = null;
let waypoint = null;
const help = {
  Supply: "Stocks fall 4 per hour cut off and recover 8 per hour linked. At zero, combat power falls to 65% and recovery to 25%. Enemy formations block their hex and adjacent ground unless screened.",
  Fatigue: "Each 10 fatigue costs 3% power. Per half-hour, travel adds 1 and combat adds 3. Hold removes 2 and Defend removes 0.5 outside contact.",
  Strength: "Combat power scales with strength. Below 8 after losses, the formation is removed.",
  Cohesion: "Low cohesion reduces power. Below 25 forces retreat, below 15 causes rout. Flanked balanced units try to withdraw below 29. Hold outside combat to recover.",
  Morale: "Low morale reduces power. Below 24 after combat losses triggers a rout.",
  balanced: "Standard power and losses. Attempts to withdraw below 29 cohesion when flanked.",
  aggressive: "+12% power, +15% casualty and cohesion loss rates.",
  cautious: "−13% power, −15% casualty and cohesion loss rates. Attempts to disengage below 48 cohesion.",
};
function guidance() {
  if (waypoint && canEdit()) return "Via " + waypoint.join(",") + " · Right-click the destination · Escape clears the waypoint";
  if (replay) {
    const items = journalEntries(replay.frames, state.tick).filter(item => item.highlight);
    return items.length ? turnTime(state.tick) + " · " + items[0].summary +
      (items.length > 1 ? " · +" + (items.length - 1) + " in journal" : "") :
      "Replay · Select a counter or open Journal to inspect reports. Escape returns to live play.";
  }
  if (!canEdit()) return state.phase === "ended" ? "Scenario complete." : "Revise committed orders to edit this side’s plan.";
  const units = formations();
  const hqs = units.filter(u => ["army", "corps"].includes(u.kind));
  if (hqs.length) return hqs.map(u => u.name).join(", ") + " · HQs cannot attack, probe or prepare defences. Ctrl-click roster entries to change the group.";
  const broken = units.find(u => u.condition);
  if (broken) return broken.name + " · " + title(broken.condition) + ". " + rallyHint(broken);
  const engaged = units.filter(u => u.engaged);
  if ($("supply").getAttribute("aria-pressed") === "true" && state.scenario.supply) {
    const reach = state.rules.supply_range_km;
    const range = reach == null ? "" : "   /   " + +reach.toFixed(1) + " km by road, less over rough ground.";
    return (state.depot ? "D · base  /  W · wagons  /  F · field depot" + (state.road_traffic?.length ? "  /  Bars · friendly traffic" : "") : "D · depot") + "   /   Teal · estimated route   /   Red · cut off" +
      (state.scenario.logistics ? "   /   Amber · limited capacity" : "") + range;
  }
  if (engaged.length) return engaged.map(u => u.name).join(", ") + " · In contact. Timed attacks require disengagement first.";
  if (units.length === 1 && units[0].order.type === "reserve") {
    const u = units[0];
    return u.name + " · Reserve for " + u.order.target.join(",") + (u.reserve_alert
      ? " · Alert now · " + u.reserve_alert : " · Waiting for reports. Hold cancels the order.");
  }
  if (units.some(u => u.cohesion < 25)) return "Attack allowed. Cohesion below 25 after losses forces retreat. Hold to recover outside combat.";
  if (units.length > 1) return units.length + " selected · A shared attack time works from one hex. Flanking needs different approaches.";
  return "Ctrl-click to group · Shift-click a waypoint · Right-click the destination";
}
let group = new Set();
function formations() {
  return state.units.filter(unit => group.has(unit.id) && unit.strength > 0);
}
function localTime(stamp) {
  // Read scenario time directly, independent of the browser's time zone.
  const months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  return +stamp.slice(8,10) + " " + months[+stamp.slice(5,7)-1] + " " + stamp.slice(11,16);
}
function turnTime(tick) {
  const minutes = tick * state.scenario.tick_minutes;
  return "+" + Math.floor(minutes / 60) + "h" + String(minutes % 60).padStart(2, "0");
}
function issueGroup(orders) {
  const packet = {side: state.side, turn: state.turn, orders};
  return mutate("/api/import", {packet}, "Orders issued to " + orders.length + " formation(s).");
}
const meanings = {
  reserve: "Wait here. When alerted, march to the chosen post and defend. The march continues if the enemy withdraws.",
  exit: "Leave the map permanently after clearing the exit road. Only surviving strength scores. Choose March to stay on the road.",
  march: "Follow the route. Fight if intercepted.",
  attack: "Gain 12% combat power. Choose a shared arrival time or attack as soon as ready.",
  probe: "Refine adjacent enemy estimates. Fight at 80% power and try to leave after two combat intervals.",
  withdraw: "Try to break contact before following the route.",
  defend: "Prepare this hex for +5% defensive power per quiet hour, up to +20%. Resolving another order clears preparation.",
  hold: "Cancel movement and recover outside combat. Existing orders otherwise persist."
};
function selectedUnit(){return state?.units.find(u=>u.id===selected&&u.strength>0)}
function canEdit(){return state&&state.phase==="planning"&&!state.committed[state.side]&&!busy}
function refresh(){
  if(!state)return;
  if(!selectedUnit()){selected=state.units.find(u=>u.strength>0&&u.kind==="infantry")?.id||null;plotting=false;}
  if (!canEdit()) waypoint = null;
  if (!group.has(selected)) group.clear();
  if (selected) group.add(selected);
  group = new Set(formations().map(unit => unit.id));
  $("scenario-name").textContent=state.scenario.name;
  $("turn-label").textContent=state.phase==="ended"?"Scenario complete":`Turn ${state.turn} / ${state.scenario.max_turns} · ${state.scenario.turn_hours}h planning interval`;
  $("scale-label").textContent=`${state.scenario.hex_km} km / hex`;
  $("side").value=state.side;
  for(const o of $("side").options)o.textContent=state.scenario.sides[o.value].name;
  $("brief").textContent=state.scenario.sides[state.side].brief;
  $("supply").hidden = !state.scenario.supply;
  fieldDepot.refresh();
  $("army-count").textContent=`${state.units.filter(u=>u.strength>0).length} counters`;
  tiles=new Map(state.scenario.tiles.map(t=>[key(t.q,t.r),t]));
  visible=new Set(state.visible_hexes.map(p=>key(...p)));
  renderUnits();renderDetail();renderOperations();
  $("replay").disabled = busy || !state.replay_turn;
  $("replay").textContent = replay ? (replay.auto ? "Skip" : "Exit replay") : state.replay_turn ? "Replay T" + state.replay_turn : "Replay";
  $("replay").title = state.replay_turn ? "Review the last resolved turn from your side" : "Available after the first resolution";
  $("side").disabled=busy || !!replay;
  $("export").disabled=busy;$("import").disabled=!canEdit();$("save").disabled=busy;$("load").disabled=busy;$("reset").disabled=busy;
  if (replay) {
    for (const id of ["save","load","reset","export"]) $(id).disabled = true;
    $("turn-label").textContent = "Replay · Turn " + state.turn + " · " + turnTime(state.tick);
  }
  $("turn-label").classList.toggle("night", !!state.clock?.night);
  if (state.clock) {
    const light = state.clock.night ? "Night · ½ pace" : "Day";
    const stage = replay ? "Replay " : state.phase === "ended" ? "End " : "";
    $("turn-label").textContent = stage + "T" + state.turn + "/" + state.scenario.max_turns +
      " · " + localTime(state.clock.local) + " · " + light;
  }
  if(firstFit){fitMap();firstFit=false}else draw();
}
function renderUnits(){
  const entries = $("entry-list");
  entries.replaceChildren();
  $("arrivals").hidden = !state.arrivals?.length;
  if (state.arrivals?.length) {
    $("arrivals").querySelector("summary").textContent = "Reinforcements · " + state.arrivals.length;
    for (const u of state.arrivals) {
      const when = u.arrival_turn <= state.turn ? "Delayed" : "T" + u.arrival_turn;
      const button = node("button", when + " · " + u.name + " · " + key(u.q, u.r));
      button.onclick = () => {
        const p = locate(u.q, u.r);
        camera.x = canvas.clientWidth/2 - p.x*camera.z;
        camera.y = canvas.clientHeight/2 - p.y*camera.z;
        draw();
      };
      entries.append(button);
    }
  }
  const list=$("unit-list");list.replaceChildren();
  function add(u,level){
    const row=node("button",undefined,"unit-row"+(level===2?" division":"")+(group.has(u.id)?" selected":""));
    const symbol=node("span",u.kind==="army"?"A":u.kind==="corps"?"HQ":u.kind==="cavalry"?"C":"×","unit-symbol "+u.side);
    row.append(symbol,node("span",u.name,"unit-name"),node("span",u.condition==="surrendered"?"surrender":u.strength<=0?"lost":u.engaged?"contact":u.condition || u.order.type,"info"));
    if (u.strength > 0 && !u.condition && u.in_supply === false) {
      row.lastChild.textContent = "cut " + Math.round(u.supply) + "%";
      row.lastChild.classList.add("delay");
      row.title = "Supply interrupted · " + title(u.order.type) + (u.engaged ? " · in contact" : "");
    }
    if (u.strength > 0 && !u.condition && u.in_supply && u.freight_estimate?.limit &&
        u.freight_estimate.received < u.freight_estimate.used) {
      row.lastChild.textContent = "short " + Math.round(u.supply) + "%";
      row.lastChild.classList.add("delay");
      row.title = "Expected demand exceeds delivery · " + title(u.order.type);
    }
    row.disabled=u.strength<=0;row.addEventListener("click",event=>selectUnit(u.id,true,event.ctrlKey || event.metaKey));list.append(row);
  }
  const us=state.units,roots=us.filter(u=>!u.parent||!us.some(v=>v.id===u.parent));
  const added=new Set();
  function tree(u,level){if(added.has(u.id))return;added.add(u.id);add(u,level);us.filter(v=>v.parent===u.id).forEach(v=>tree(v,level+1))}
  roots.forEach(u=>tree(u,0));us.filter(u=>!added.has(u.id)).forEach(u=>add(u,0));
}
function selectUnit(id,center=false,extend=false){
  fieldDepot.close();
  waypoint = null;
  if (!extend) group.clear();
  if (group.has(id) && group.size > 1) group.delete(id);
  else group.add(id);
  selected = [...group].at(-1);plotting=false;const u=selectedUnit();
  if(u){
    $("order-type").value=["hold","exit","demolish","repair","pursue"].includes(u.order.type)?"march":u.order.type;
    if (group.size > 1) $("order-type").value = "attack";
    $("stance").value=u.order.stance;
    if(center){
      const p=locate(u.q,u.r),w=canvas.clientWidth,h=canvas.clientHeight;
      const x=p.x*camera.z+camera.x,y=p.y*camera.z+camera.y;
      if(x<60||y<60||x>w-60||y>h-60){camera.x=w/2-p.x*camera.z;camera.y=h/2-p.y*camera.z}
    }
  }
  renderUnits();renderDetail();draw();
}
function metric(parent,name,amount,max=100){
  const wrap=node("div",undefined,"metric"),lab=node("div",undefined,"metric-label");
  wrap.title = name === "Supply" && state.scenario.logistics
    ? "Carried stock. Even a connected division draws on reserves if it uses more than it receives. At zero, power falls to 65% and recovery to 25%."
    : help[name];
  wrap.tabIndex = 0;
  wrap.onmouseenter = wrap.onfocus = () => $("guidance").textContent = wrap.title;
  wrap.onmouseleave = wrap.onblur = () => $("guidance").textContent = guidance();
  lab.append(node("span",name),node("span",amount+"/"+max));
  const track=node("div",undefined,"track"),bar=node("span");bar.style.width=Math.max(0,Math.min(100,amount/max*100))+"%";if(name === "Fatigue" ? amount >= 60 : amount/max < .4)bar.className="warn";
  track.append(bar);wrap.append(lab,track);parent.append(wrap);
}
function bridgeStatus(site) {
  if (site.remaining == null) return "Unobserved";
  const report = site.current ? "" : "Last T" + site.turn + " " + turnTime(site.tick) + " · ";
  if (!site.remaining) return report + "Open";
  return report + "Damaged · " + site.remaining * state.scenario.tick_minutes / 60 + " h work";
}

function bridgeActions(panel, unit) {
  const config = state.scenario.bridges;
  if (!config || !state.crossings) return;
  const order = unit.order;
  const task = ["demolish", "repair"].includes(order.type);
  const next = task ? order.target : order.type === "reserve" ? null : order.path[0];
  const site = next && state.crossings.find(b => key(b.q,b.r) === next.join(","));
  if (site && (site.remaining || task)) {
    let status = bridgeStatus(site);
    if (order.type === "demolish") status = "Demolition " + Math.floor(100 * order.progress / config.cut_ticks) + "%";
    else if (["army","corps"].includes(unit.kind)) status = "HQ waits for a combat formation to repair";
    else if (!task) status = "Repair before crossing · " + status;
    panel.append(node("div", site.name + " · " + status, "delay"));
  }
  if (unit.kind !== "infantry" || group.size !== 1 || replay) return;
  for (const b of state.crossings) {
    const dq = unit.q - b.q, dr = unit.r - b.r;
    if (Math.max(Math.abs(dq), Math.abs(dr), Math.abs(dq+dr)) !== 1 || !b.current) continue;
    const type = b.remaining ? "repair" : "demolish";
    const hours = (b.remaining || config.cut_ticks) * state.scenario.tick_minutes / 60;
    const button = node("button", title(type) + " · " + b.name + " bridge", "bridge-action");
    button.disabled = !canEdit() || unit.engaged || (task && order.type === type && site === b);
    button.onclick = () => issueGroup([{unit_id:unit.id, type, target:[b.q,b.r]}]);
    const effect = b.remaining ? "Repair from this bank and stay here. A march across also repairs." :
      "Cut traffic and supply. An occupied span cancels demolition.";
    panel.append(button, node("div", hours + " h work · Half pace at night. " + effect, "muted"));
  }
}

function rallyHint(u) {
  if (u.flight) return "Falling back. Fresh neighbours can cover the withdrawal.";
  if (u.condition === "shattered" && !u.rally_support) return "Bring an HQ or organised division within one hex to rally.";
  const choices = u.condition === "disordered" ? "Hold to rally or withdraw." : "Must hold to rally.";
  return choices + " Needs 35 cohesion and morale, and recovery complete.";
}
function freightLimit(limit) {
  if (!limit) return "";
  const [kind, a, b] = limit;
  return (kind === "track" ? "Off road" : title(kind)) + " " + a.join(",") + (b ? " – " + b.join(",") : "");
}

function supplyOutlook(units, routes, forced) {
  const rows = routes.map((r,i) => ({...r.sustainment, unit: units[i], end: r.end}))
    .filter(row => row.battle);
  if (!rows.length) return;
  const pace = forced ? "forced" : "march";
  const deficit = key => rows.filter(row => row[key].received + 0.001 < row[key].used).length;
  const net = flow => {
    const rate = +(flow.received - flow.used).toFixed(1);
    return (rate > 0 ? "+" : "") + rate + "/h";
  };
  const box = node("details", "", "freight-forecast");
  box.append(node("summary", "Supply at turn end · " + deficit(pace) + "/" + rows.length +
    " short on " + pace + (forced ? " march" : "") + " · " + deficit("battle") + "/" + rows.length +
    " in battle", deficit(pace) ? "delay" : "muted"));
  for (const row of rows) {
    const move = row[pace];
    const limit = !move.linked ? "Main line cut" : freightLimit(move.limit || row.battle.limit);
    const field = move.field || row.battle.field ? " · Includes field issue" : "";
    box.append(node("div", row.unit.name + " at " + row.end.join(",") + " · " +
      title(pace) + " " + net(move) + " · Battle " + net(row.battle) + field + (limit ? " · " + limit : "")));
  }
  box.append(node("p", "Change in carried stock per hour if these formations all march or all fight at their projected stops. Others keep current positions and orders. Uses current reports and capacity. Excludes new queues, future repairs and enemy moves.", "muted"));
  $("estimate").append(box);
}

function freightDetail(panel, u, impact) {
  const number = value => +value.toFixed(1);
  const change = flow => (flow.received > flow.used ? "+" : "") + number(flow.received - flow.used);
  const last = u.freight;
  const estimate = u.freight_estimate;
  const heading = u.in_supply ? "Supply linked" : "Cut off";
  panel.append(node("div", heading + impact, u.in_supply ? "muted" : "delay"));
  if (last) {
    panel.append(node("div", "Last interval · " + title(last.activity) + " · " +
      number(last.received) + " in / " + number(last.used) + " used per hour", "muted"));
  }
  if (last?.field) panel.append(node("div", "From field depot · " + number(last.field) + "/h last interval", "muted"));
  if (u.local_stores != null) {
    panel.append(node("div", "Local stores · " + number(u.local_stores) + " loads shared here" +
      (last?.local ? " · supplied " + number(last.local) + "/h last interval" : "") +
      ". Covers shortages only. Trains still need an open route.", "muted"));
  }
  if (!estimate) return;
  const block = node("div", undefined, "freight");
  const rate = estimate.received - estimate.used;
  block.append(node("div", "Estimate here · " + title(estimate.activity) + " · " +
    change(estimate) + "/h", rate < 0 ? "delay" : "muted"));
  if (estimate.field) block.append(node("div", "Includes " + number(estimate.field) + "/h from field depot"));
  if (estimate.local) block.append(node("div", "Includes " + number(estimate.local) + "/h from local stores"));
  if (estimate.limit) {
    block.append(node("div", freightLimit(estimate.limit) +
      (rate < 0 ? " limits deliveries" : " slows refill"), "delay"));
  }
  if (rate < 0 && u.supply > 0) {
    block.append(node("div", "About " + number(u.supply / -rate) + " h left at this rate", "muted"));
  }
  block.title = "Hourly stock points at this position under current orders. Routes use reported contacts. Movement, fighting and other columns can change deliveries.";
  panel.append(block);
}

function renderDetail(){
  const panel=$("unit-detail"),u=selectedUnit();panel.replaceChildren();
  $("guidance").textContent = guidance();
  $("order-form").hidden=!u || !!replay;
  if(!u){panel.append(node("p","Select a counter or formation.","muted"));return}
  if (group.size > 1) panel.append(node("strong", group.size + " selected · " + formations().map(v=>v.name).join(", ")));
  panel.append(node("h3",u.name),node("div",`${title(u.kind)} · Hex ${u.q},${u.r}${u.engaged?" · IN CONTACT":""}`,"sub"));
  if (u.cut_off_defeat) panel.append(node("div","Defeated while cut off. Restore supply or cover the next retreat to prevent surrender.", "delay"));
  if (u.condition) {
    panel.append(node("div",title(u.condition) + " · " + rallyHint(u), "delay"));
    if (u.rally_support) panel.append(node("div","Rally support present","muted"));
  } else if (u.kind === "cavalry" && state.scenario.rally && group.size === 1 && !replay) {
    const button = node("button","Reserve for pursuit","bridge-action");
    button.id = "pursue";
    button.disabled = !canEdit() || u.engaged || u.cooldown || u.cohesion < 50 || u.fatigue > 60;
    button.onclick = () => issueGroup([{unit_id:u.id,type:"pursue"}]);
    panel.append(button,node("p","Wait beside an enemy division. Pursue its retreat into open ground unless screened. Needs 50 cohesion, at most 60 fatigue and no contact or cooldown.","muted"));
  }
  if (u.guard) {
    const cfg = state.scenario.crossing_guard;
    const name = ([q,r]) => state.crossings?.find(b => b.q === q && b.r === r)?.name || [q,r].join(",");
    const guard = node("div", "Crossing guard · " + u.guard.sites.map(name).join(" / ") +
      " · " + u.guard.status, u.guard.status === "Ready" ? "estimate" : "muted");
    guard.id = "guard-info";
    guard.tabIndex = 0;
    guard.title = "Defend for " + cfg.minutes/60 + " h with at least " + cfg.cohesion +
      " cohesion and at most " + cfg.fatigue + " fatigue. Contest one vacant crossing from the bank. A direct attack pins the guard.";
    guard.onfocus = guard.onmouseenter = () => $("guidance").textContent = guard.title;
    guard.onblur = guard.onmouseleave = () => $("guidance").textContent = guidance();
    panel.append(guard);
  }
  if (!u.condition) bridgeActions(panel, u);
  const names = new Map(state.units.map(unit => [unit.id, unit.name]));
  for (const link of u.command_links || []) {
    const label = link.to ? names.get(link.to) + " · " + link.distance + "/" + link.range + " hexes" : "HQ unavailable";
    panel.append(node("div", label + (link.connected ? "" : " · out of contact"), link.connected ? "muted" : "delay"));
  }
  const subordinates = state.units.filter(unit => unit.strength > 0 && unit.parent === u.id);
  if (subordinates.length) {
    const linked = subordinates.filter(unit => unit.command_links?.[0]?.connected).length;
    panel.append(node("div", linked + "/" + subordinates.length + " direct subordinates linked"));
  }
  if (state.scenario.ruleset || (u.kind === "cavalry" && state.scenario.cavalry_road_ticks)) {
    const ticks = u.kind === "cavalry" ? state.rules.mounted_ticks : state.rules.road_ticks;
    const minutes = +(ticks * state.scenario.tick_minutes).toFixed(1);
    panel.append(node("div", "Day road pace · " + minutes + " min per " + state.scenario.hex_km + " km before fatigue or queues.", "muted"));
  }
  if (u.command_delay) panel.append(node("div", "New movement orders +" + u.command_delay * state.scenario.tick_minutes + " min", "delay"));
  if (state.scenario.endurance && !["army","corps"].includes(u.kind)) {
    const missing = u.straggling || 0;
    panel.append(node("div", (u.order.forced ? "Forced march · " : "") + missing +
      "% straggling" + (missing ? " · Hold with supply to regroup before combat or exit." :
      u.fatigue >= 60 ? " · Fatigue slows the next step." : ""), missing || u.fatigue >= 60 ? "delay" : "muted"));
  }
  if (u.order.command_wait) panel.append(node("div", "Awaiting orders · " + u.order.command_wait * state.scenario.tick_minutes + " min"));
  if (u.courier) {
    const next = u.courier.order;
    panel.append(node("div", "Courier · " + title(next.type) + " to " + next.target.join(",") +
      " in " + next.command_wait * state.scenario.tick_minutes + " min · " +
      title(u.order.type) + " continues until receipt.", "delay"));
  }
  metric(panel,"Strength",u.strength,u.max_strength);metric(panel,"Cohesion",u.cohesion);metric(panel,"Morale",u.morale);
  metric(panel, "Fatigue", u.fatigue ?? 0);
  if (u.supply != null) {
    metric(panel, "Supply", u.supply);
    const deficit = 100 - u.supply;
    const impact = deficit ? " · power −" + +(deficit * .35).toFixed(1) + "% · recovery −" + +(deficit * .75).toFixed(1) + "%" : "";
    if (state.scenario.logistics) freightDetail(panel, u, impact);
    else {
      const status = u.in_supply ? (deficit ? "Resupplying +8/h" : "Supply linked") : "Cut off −4/h";
      panel.append(node("div", status + impact, u.in_supply ? "muted" : "delay"));
    }
  }
  const o=u.order;
  if (o.type === "reserve") {
    const text = u.engaged ? "Pinned" : u.reserve_alert ? "Alert · " + u.reserve_alert : "Standing by";
    const minutes = (state.scenario.reserve_ticks + u.command_delay) * state.scenario.tick_minutes;
    panel.append(node("div", text + " · " + (o.watch === "approach" ? "within one hex" : "at post") +
      " · " + minutes + " min to move out at current HQ range", u.reserve_alert ? "delay" : "muted"));
  }
  if (o.relieving) panel.append(node("div", "Reserve released · defend on arrival", "estimate"));
  if (o.type === "defend") {
    panel.append(node("div", "Prepared defence +" + o.prepared_minutes / 12 + "% of 20%"));
  }
  panel.append(node("div",`Experience ${Math.round(u.experience)} · ${title(o.stance)}`,"muted"),
    node("div",`Order: ${title(o.type)}${o.target?" → "+o.target.join(", "):""}`,"order-current"));
  if (u.step_ticks && !u.engaged) {
    const step = o.path[0].join(",");
    const progress = o.progress * state.scenario.tick_minutes;
    const total = u.step_ticks * state.scenario.tick_minutes;
    const waiting = o.attack_tick > state.tick && o.path.length === 1 && progress >= total;
    const status = state.clock ? Math.floor(progress * 100 / total) + "% of step" : progress + "/" + total + " min";
    panel.append(node("div", waiting ? "Waiting for attack time" : "To " + step + " · " + status));
  }
  if (o.column_wait && !u.engaged) panel.append(node("div", "Column ahead · " + o.column_wait * state.scenario.tick_minutes + " min lost", "delay"));
  if (o.type === "exit" && !o.path.length && state.scenario.breakout?.passage_ticks) {
    const hours = state.scenario.tick_minutes / 60;
    const status = u.engaged ? "Exit interrupted" : o.passage ? "Passing exit" : "Awaiting passage";
    panel.append(node("div", status + " · " + (o.passage || 0) * hours + "/" + state.scenario.breakout.passage_ticks * hours + " h"));
  }
  if (o.attack_tick) panel.append(node("div", "Attack at " + turnTime(o.attack_tick)));
  const includesHQ = formations().some(v => v.kind === "army" || v.kind === "corps");
  const broken = formations().filter(v => v.condition);
  for (const el of $("order-type").options) {
    if (el.value === "reserve") {
      el.hidden = !state.scenario.reserve_ticks;
      el.disabled = el.hidden || includesHQ || !!broken.length || formations().some(v => v.engaged || v.cooldown);
      continue;
    }
    el.disabled = (includesHQ && ["attack","probe","defend"].includes(el.value)) ||
      broken.some(v => el.value !== "hold" && !(el.value === "withdraw" && v.condition === "disordered"));
  }
  if ($("order-type").selectedOptions[0]?.disabled) $("order-type").value=broken.length?"hold":"march";
  $("staff").hidden = u.kind !== "corps" || group.size !== 1;
  $("staff").disabled = !canEdit() || !state.objectives.length;
  $("defend").disabled = !canEdit() || includesHQ || !!broken.length;
  $("plot").disabled=!canEdit();$("hold").disabled=!canEdit();$("order-type").disabled=!canEdit();$("stance").disabled=!canEdit();
  $("plot").textContent=plotting?"Cancel plotting":stationary()?"Issue " + $("order-type").value + " order":"Plot destination";
  canvas.classList.toggle("plotting",plotting);
  $("order-hint").textContent=plotting?"Click the destination hex. The engine finds a route.":meanings[$("order-type").value];
  $("map-tip").textContent=fieldDepot.plotting() ? "Field depot · click a site or Shift-click a waypoint" : replay ? "T" + state.turn + " · " + turnTime(state.tick) + " · " + state.events.length + " reports" : plotting?`Plotting ${title($("order-type").value)} for ${u.name}`:"Ctrl-click to group · right-click for orders";
}
function renderOperations(){
  $("intel").textContent = "Enemy contacts · " + state.contacts.filter(c => c.current).length;
  $("intel").title = "Current contacts, recent sightings and archived reports";
  $("journal").disabled = busy || !state.replay_turn;
  $("battle").hidden = !!replay;
  $("open-report").hidden = !!replay;
  $("phase-label").closest("section").hidden = !!replay;
  $("phase-label").textContent=state.phase==="ended"?"SCENARIO COMPLETE":"PLANNING PHASE";
  $("concede").disabled = !canEdit();
  for (const id of ["commit-status","commit","auto","concede"]) $(id).hidden = !!state.result;
  const cs=$("commit-status");cs.replaceChildren();
  for(const side of ["blue","red"]){
    const r=node("div",undefined,"commit-status-row"),name=node("span");name.append(node("i",undefined,"dot "+side),document.createTextNode(state.scenario.sides[side].name));r.append(name,node("b",state.committed[side]?"Committed":"Planning"));cs.append(r);
  }
  $("commit").disabled=busy||state.phase!=="planning";
  $("commit").textContent=state.committed[state.side]?"Revise orders":"Commit orders";
  $("auto").disabled=busy||state.phase!=="planning";
  const obj=$("objectives-list");
  const logOpen = obj.querySelector(".breakout details")?.open && obj.dataset.side === state.side;
  obj.dataset.side = state.side;
  obj.replaceChildren();
  for(const o of state.objectives){
    const row=node("button",undefined,"objective-row unit-row");
    const owner = o.observed_owner;
    const own = owner === "unknown" ? (o.last_owner ? "Last held by " + state.scenario.sides[o.last_owner].name : "Unobserved")
      : owner === null ? "Neutral" : state.scenario.sides[owner].name + (o.garrisoned === false ? " · ungarrisoned" : "");
    const name=node("span",undefined,"name");name.append(node("span",o.name),node("div",own,"owner"));row.append(node("i",undefined,"dot "+(owner==="blue"||owner==="red"?owner:"")),name,node("span",o.points+" VP","pts"));
    row.addEventListener("click",()=>{const p=locate(o.q,o.r);camera.x=canvas.clientWidth/2-p.x*camera.z;camera.y=canvas.clientHeight/2-p.y*camera.z;draw()});obj.append(row);
  }
  const mission = state.scenario.breakout;
  if (mission) {
    const panel = node("section", undefined, "delivery breakout");
    const own = mission.side === state.side;
    panel.append(node("strong", (own ? "Breakout" : "Containment") + " · " + mission.points + " VP"),
      node("p", own ? "Select combat troops, then choose a road to plot an exit. March keeps them on the map."
                     : "Block these roads. Every share of enemy strength that fails to escape scores for you."));
    if (mission.passage_ticks) {
      const hours = mission.passage_ticks * state.scenario.tick_minutes / 60;
      panel.append(node("p", "Each road passes one division at a time. Allow " + hours + " h per division after arrival. Contact pauses passage."));
    }
    for (const road of mission.exits) {
      const button = node("button", (own && canEdit() ? "Plot exit · " : "Locate · ") + road.name + " " + key(road.q,road.r));
      button.onclick = () => {
        const p = locate(road.q,road.r);
        camera.x = canvas.clientWidth/2 - p.x*camera.z;
        camera.y = canvas.clientHeight/2 - p.y*camera.z;
        draw();
        if (own && canEdit()) plan(road, true);
      };
      panel.append(button);
    }
    if (state.evacuation) {
      const {saved, maximum, points, departures} = state.evacuation;
      const log = node("details");
      log.open = !!logOpen;
      log.append(node("summary", "Saved " + saved + "/" + maximum + " · " + points + " VP"));
      for (const u of departures) {
        log.append(node("p", "T" + u.exit_turn + " " + turnTime(u.exit_tick) + " · " + u.name + " · " + u.strength));
      }
      panel.append(log);
    }
    obj.prepend(panel);
  }
  if (state.crossings?.length) {
    const table = node("section", undefined, "delivery crossings");
    table.append(node("strong", "Bridges"),
      node("p", "Select infantry on a bank for bridge work. Damaged spans block supply. Marching troops repair before crossing."));
    for (const site of state.crossings) {
      const row = node("button", undefined, "unit-row");
      row.append(node("b", site.name), node("span", bridgeStatus(site), site.remaining ? "delay" : "muted"));
      row.onclick = () => {
        const p = locate(site.q,site.r);
        camera.x = canvas.clientWidth/2 - p.x*camera.z;
        camera.y = canvas.clientHeight/2 - p.y*camera.z;
        draw();
      };
      table.append(row);
    }
    obj.append(table);
  }
  const relief = state.scenario.relief;
  if (relief) {
    const destination = i => state.objectives.find(o => key(o.q,o.r) ===
      (relief.posts?.[i] || relief.target).join(","));
    const town = destination(Math.max(0, relief.turns.findIndex(t => t >= state.turn)));
    const name = state.scenario.sides[relief.side].name;
    const panel = node("div", undefined, "delivery");
    const train = relief.kind === "train";
    panel.append(node("strong", town.name + " · " + relief.points + (train ? " VP per wagon train" : " VP per delivery")),
      node("p", name + " needs a supplied combat formation " + (relief.posts ? "at each listed depot when due. " : "here at each deadline. ") + (train
        ? "An empty town or a cut supply line gives the points to the enemy."
        : "The other army scores for a failed delivery.")));
    const schedule = node("div");
    const completed = replay ? state.tick * state.scenario.tick_minutes >= state.scenario.turn_hours * 60 : state.phase === "ended" && state.outcome?.reason !== "concession";
    for (const [i, turn] of relief.turns.entries()) {
      const status = state.deliveries?.[i];
      const past = turn < state.turn || (turn === state.turn && completed);
      const label = status === true ? (train ? "Sent" : "Delivered") : status === false ? "Missed" : state.result ? "Unplayed" : past ? "Unknown" : turn === state.turn ? "Due" : "Pending";
      if (relief.posts) {
        const post = destination(i);
        if (!i || post.name !== destination(i - 1).name) {
          const line = node("div", undefined, "depot-line");
          const locateDepot = node("button", post.name);
          locateDepot.title = "Locate " + post.name + " · " + post.q + "," + post.r;
          locateDepot.onclick = () => {
            const p = locate(post.q,post.r);
            camera.x = canvas.clientWidth / 2 - p.x * camera.z;
            camera.y = canvas.clientHeight / 2 - p.y * camera.z;
            draw();
          };
          line.append(locateDepot);
          schedule.append(line);
        }
      }
      const line = relief.posts ? schedule.lastChild : schedule;
      line.append(node("span", "T" + turn + " " + label, label === "Due" ? "delay" : ""));
    }
    panel.append(schedule);
    if (train) obj.prepend(panel);
    else obj.append(panel);
  }
  const res=$("results");res.replaceChildren();
  if (state.result) {
    const outcome = state.outcome;
    const reasons = {
      concession:"The opposing army accepted the concession. Scores show points at the time.",
      field_clear:"One army has no combat formations left on the map or due to arrive.",
      secured:"The last column is gone and all objectives are secured.",
      decisive:"Even the best remaining score for the trailing army cannot change the winner.",
      deadline:"The operation has reached its deadline."
    };
    const heading = !outcome ? "Final score" : outcome.winner ? state.scenario.sides[outcome.winner].name + " wins" : "Draw";
    res.append(node("h3",heading));
    if (outcome) res.append(node("p", reasons[outcome.reason], "muted"));
    for (const [s,v] of Object.entries(state.result)) {
      const row=node("div",undefined,"score");
      row.append(node("span",state.scenario.sides[s].name),node("b",v.total.toFixed(1)));
      const parts = ["Objectives " + v.objectives, "Preservation " + v.preservation];
      if (v.relief != null) parts.push((relief?.kind === "train" ? "Wagons " : "Relief ") + v.relief);
      if (v.breakout != null) parts.push((s === mission.side ? "Breakout " : "Containment ") + v.breakout);
      res.append(row,node("div",parts.join(" · "),"muted"));
    }
  }
  $("open-report").disabled = !state.battles.some(entry => entry.engagement);
  const battle = $("battle");
  const previous = replay ? "" : battle.value;
  battle.replaceChildren(new Option("All reports", ""));
  const locations = new Set();
  for (const entry of [...state.battles].reverse()) {
    if (!entry.hex || entry.kind !== "battle") continue;
    const id = entry.hex.join(",");
    if (locations.has(id)) continue;
    locations.add(id);
    const objective = state.objectives.find(o => key(o.q, o.r) === id);
    battle.add(new Option(objective?.name || "Hex " + id, id));
  }
  if (locations.has(previous)) battle.value = previous;
  renderReports();
}
function appendEnemyReport(row, entry) {
  if (entry.enemy_strength) {
    row.append(node("div", "Enemy strength · " + entry.enemy_strength.join("–") + " pts", "estimate"));
  }
  if (entry.enemy_losses) {
    row.append(node("div", "Estimated enemy losses · " + entry.enemy_losses, "estimate"));
  }
}
function renderReports() {
  const location = $("battle").value;
  const reports = location ? state.battles.filter(e => e.hex?.join(",") === location) : replay ? state.events : [...state.events].reverse();
  const events=$("events");events.replaceChildren();$("report-count").textContent=reports.length;
  if(!reports.length)events.append(node("p",replay ? "No new reports this interval." : "No reports yet. Submit orders to resolve the first turn.","muted"));
  for(const e of reports){
    const row=node("div",undefined,"event "+e.kind);
    const clock=`${Math.floor(e.tick*state.scenario.tick_minutes/60).toString().padStart(2,"0")}:${(e.tick*state.scenario.tick_minutes%60).toString().padStart(2,"0")}`;
    row.append(node("time", "Turn " + e.turn + " · +" + clock));
    appendEnemyReport(row, e);
    row.append(node("span", e.message));
    events.append(row);
  }
}
async function mutate(path,payload,message){
  if(busy || replay)return;
  busy=true;refresh();setStatus("Working…");
  const oldTurn = state.turn;
  try {
    state = await json(path, {side:state.side, ...payload});
    if (path === "/api/reset") {
      selected = hover = null;
      group.clear();
      firstFit = true;
      $("hex-tip").style.display = "none";
      $("battle").value = "";
    }
    plotting = false;
    if (["/api/commit", "/api/local-opponent"].includes(path) && state.replay_turn === oldTurn) {
      await loadReplay(true);
    } else {
      setStatus(message || "Orders updated.");
    }
  }
  catch(e){setStatus(e.message,true)}
  finally {
    busy = false;
    if (replay) {
      showFrame(0);
      playReplay();
    } else refresh();
  }
}
async function switchSide(){
  if(busy)return;const next=$("side").value;
  fieldDepot.close();
  busy=true;plotting=false;selected=null;
  hover = null;
  $("hex-tip").style.display = "none";
  try{state=await json("/api/view?side="+encodeURIComponent(next));setStatus("Commander viewpoint changed.");}
  catch(e){setStatus(e.message,true)}
  finally{busy=false;refresh()}
}
function hexPath(x,y,size=S){
  ctx.beginPath();for(let i=0;i<6;i++){const a=(i*60-30)*Math.PI/180,px=x+Math.cos(a)*size,py=y+Math.sin(a)*size;i?ctx.lineTo(px,py):ctx.moveTo(px,py)}ctx.closePath();
}
function fitMap(){
  if(!state)return;
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h)return;
  const a=locate(0,0),b=locate(state.scenario.width-1,state.scenario.height-1);
  camera.z=Math.min((w-32)/(b.x-a.x+2*S),(h-32)/(b.y-a.y+2*S));
  camera.x=w/2-(a.x+b.x)/2*camera.z;camera.y=h/2-(a.y+b.y)/2*camera.z;draw();
}
function drawSupply() {
  const config = state.scenario.supply;
  if (!config || !fieldDepot.overlay()) return;
  ctx.save();
  for (const unit of state.units) {
    if (unit.strength <= 0 || unit.supply == null) continue;
    const p = locate(unit.q, unit.r);
    if (!unit.in_supply) {
      hexPath(p.x, p.y, S - 6);
      ctx.strokeStyle = "#922e31";
      ctx.lineWidth = 3;
      ctx.stroke();
    } else if (!fieldDepot.plotting() && group.has(unit.id) && unit.supply_route) {
      ctx.beginPath();
      ctx.moveTo(p.x, p.y);
      for (const step of unit.supply_route) {
        const q = locate(...step);
        ctx.lineTo(q.x, q.y);
      }
      const limit = unit.freight_estimate?.limit;
      ctx.strokeStyle = limit ? "#a65d18" : "#105758";
      ctx.lineWidth = 4;
      ctx.stroke();
      if (limit) {
        const [,a,b] = limit;
        const start = locate(...a);
        const end = b ? locate(...b) : start;
        ctx.strokeStyle = "#6c3b11";
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc((start.x+end.x)/2, (start.y+end.y)/2, b ? 9 : S - 3, 0, 2*Math.PI);
        ctx.stroke();
      }
    }
  }
  for (const side of ["blue", "red"]) {
    for (const depot of config[side]) {
      const p = locate(...depot);
      ctx.fillStyle = SIDE_COL[side];
      ctx.fillRect(p.x - 8, p.y - 27, 16, 15);
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.font = "bold 12px monospace";
      ctx.fillStyle = "#eceff4";
      ctx.fillText("D", p.x, p.y - 19);
    }
  }
  ctx.restore();
}
// At theatre scale keep names in screen pixels and reserve space for
// counters. Label the exits and objectives before secondary towns.
function theatreLabels() {
  const z = camera.z;
  const places = new Map();
  const taken = [];
  const screen = tile => {
    const p = locate(tile.q,tile.r);
    return [p.x*z, p.y*z];
  };
  for (const unit of [...state.units.filter(u=>u.strength>0), ...state.contacts.filter(plottedContact)]) {
    const [x,y] = screen(unit);
    taken.push([x-20*z,y-13*z,x+27*z,y+17*z]);
  }
  for (const site of state.crossings || []) {
    const [x,y] = screen(site);
    taken.push([x-9*z,y-12*z,x+9*z,y+12*z]);
  }
  for (const road of state.scenario.breakout?.exits || []) {
    places.set(key(road.q,road.r), {...road, exit:true});
  }
  for (const goal of state.objectives) {
    const id = key(goal.q,goal.r);
    if (!places.has(id)) places.set(id, goal);
  }
  for (const tile of state.scenario.tiles) {
    const id = key(tile.q,tile.r);
    if (tile.name && !places.has(id)) places.set(id,tile);
  }
  ctx.save();
  ctx.scale(1/z,1/z);
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (const place of places.values()) {
    const [x,y] = screen(place);
    const primary = place.exit || place.points != null;
    if (!primary && (z < .45 || coords)) continue;
    const name = place.exit ? "EXIT · " + place.name : place.name;
    ctx.font = primary ? "bold 11px system-ui" : "10px system-ui";
    const half = Math.ceil(ctx.measureText(name).width/2)+3;
    const offset = Math.max(16, z*21);
    const positions = place.exit ? [[0,-offset-5]] :
      [[0,offset], [0,-offset], [half+22*z,0], [-half-22*z,0]];
    if (primary && !place.exit) {
      for (const distance of [44,65,86,107,128]) {
        for (const dy of [17,-17,0]) {
          positions.push([half+distance,dy],[-half-distance,dy]);
        }
      }
    }
    if (!primary) positions.length = 1;
    for (const [dx,dy] of positions) {
      const cx=x+dx, cy=y+dy;
      if (!place.exit && taken.some(([l,t,r,b])=>cx+half>l && cx-half<r && cy+7>t && cy-7<b)) continue;
      taken.push([cx-half-1,cy-7,cx+half+1,cy+7]);
      if (Math.abs(dx) >= half + 44) {
        ctx.lineWidth = 1;
        ctx.strokeStyle = "#2e3440";
        ctx.beginPath();
        ctx.moveTo(x,y);
        ctx.lineTo(cx-Math.sign(dx)*half,cy);
        ctx.stroke();
      }
      if (primary) {
        ctx.fillStyle = place.exit ? "#2e3440" : "#eee5cd";
        ctx.fillRect(cx-half,cy-7,half*2,14);
      } else {
        ctx.strokeStyle = "#ded8c0"; ctx.lineWidth = 2.5;
        ctx.strokeText(name,cx,cy);
      }
      ctx.fillStyle = place.exit ? "#eceff4" : "#292e32";
      ctx.fillText(name,cx,cy);
      break;
    }
  }
  ctx.restore();
}

function draw(){
  const w=canvas.clientWidth,h=canvas.clientHeight,ratio=window.devicePixelRatio||1;
  if(!w||!h)return;
  if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio)}
  ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,w,h);ctx.fillStyle="#a8a993";ctx.fillRect(0,0,w,h);
  if(!state)return;
  ctx.translate(camera.x,camera.y);ctx.scale(camera.z,camera.z);
  for(const t of state.scenario.tiles){
    const p=locate(t.q,t.r);
    hexPath(p.x,p.y);ctx.fillStyle=TERRAIN[t.terrain]||TERRAIN.plain;ctx.fill();ctx.strokeStyle="#808676";ctx.lineWidth=.65;ctx.stroke();
    // Restrained cartographic hatching, purely illustrative and generated.
    ctx.save();hexPath(p.x,p.y,S-1);ctx.clip();
    if(t.terrain==="forest"){
      ctx.fillStyle="#738568";for(let j=0;j<5;j++){const x=p.x+((t.q*17+t.r*13+j*23)%37)-18,y=p.y+((t.r*19+j*11)%37)-18;ctx.beginPath();ctx.moveTo(x,y-4);ctx.lineTo(x-3,y+3);ctx.lineTo(x+3,y+3);ctx.closePath();ctx.fill()}
    }else if(t.terrain==="hill"){
      ctx.strokeStyle="#94866e";ctx.lineWidth=.8;for(let j=0;j<3;j++){ctx.beginPath();ctx.ellipse(p.x,p.y+2,7+j*5,3+j*3,0,3.1,6.15);ctx.stroke()}
    }else if(t.terrain==="town"){
      ctx.fillStyle="#827965";for(let j=0;j<4;j++)ctx.fillRect(p.x-9+(j%2)*11,p.y-8+Math.floor(j/2)*10,7,6);
    }else if(t.terrain==="river"||t.terrain==="ford"){
      ctx.strokeStyle="#6e919a";ctx.lineWidth=.9;for(let j=-1;j<2;j++){ctx.beginPath();ctx.moveTo(p.x-15,p.y+j*10);ctx.quadraticCurveTo(p.x,p.y+j*10-4,p.x+15,p.y+j*10);ctx.stroke()}
    }
    ctx.restore();
  }
  ctx.lineCap="round";
  for(const [a,b] of state.scenario.roads){const p=locate(...a),q=locate(...b);ctx.beginPath();ctx.moveTo(p.x,p.y);ctx.lineTo(q.x,q.y);ctx.strokeStyle="#8d8067";ctx.lineWidth=5;ctx.stroke();ctx.strokeStyle="#e6d9a8";ctx.lineWidth=2.9;ctx.stroke()}
  if(fog){ctx.fillStyle="rgba(49,61,60,.21)";for(const t of state.scenario.tiles)if(!visible.has(key(t.q,t.r))){const p=locate(t.q,t.r);hexPath(p.x,p.y);ctx.fill()}}
  for(const t of state.scenario.tiles){
    const p=locate(t.q,t.r);
    if(coords){ctx.font="9px monospace";ctx.fillStyle="#4c554c";ctx.textAlign="center";ctx.fillText(key(t.q,t.r),p.x,p.y-15)}
    if(t.name && camera.z >= 1){ctx.font="bold 10px system-ui";ctx.textAlign="center";ctx.strokeStyle="#ded8c0";ctx.lineWidth=2.4;ctx.strokeText(t.name,p.x,p.y+20);ctx.fillStyle="#41453a";ctx.fillText(t.name,p.x,p.y+20)}
  }
  for(const o of state.objectives){
    const p=locate(o.q,o.r);ctx.beginPath();ctx.arc(p.x,p.y,19,0,2*Math.PI);ctx.lineWidth=2;ctx.strokeStyle=o.observed_owner in SIDE_COL?SIDE_COL[o.observed_owner]:"#735b35";ctx.setLineDash([4,3]);ctx.stroke();ctx.setLineDash([]);
    if (camera.z < 1) continue;
    ctx.font="bold 10px system-ui";ctx.textAlign="center";ctx.fillStyle="#4f421e";ctx.fillText(o.points+" VP",p.x,p.y-20);
  }
  for (const site of state.crossings || []) {
    const p = locate(site.q,site.r);
    ctx.save();
    ctx.translate(p.x,p.y);
    ctx.lineWidth = 3;
    ctx.strokeStyle = site.remaining ? "#802f37" : "#2e3440";
    if (!site.current) ctx.setLineDash([3,3]);
    ctx.beginPath();
    for (const x of [-6,6]) { ctx.moveTo(x,-14); ctx.lineTo(x,14); }
    ctx.stroke();
    ctx.setLineDash([]);
    if (site.remaining) {
      ctx.beginPath();
      ctx.moveTo(-11,-8);ctx.lineTo(11,8);ctx.moveTo(-11,8);ctx.lineTo(11,-8);
      ctx.stroke();
    }
    ctx.restore();
  }
  if (camera.z < 1) theatreLabels();
  else for (const road of state.scenario.breakout?.exits || []) {
    const p = locate(road.q,road.r);
    ctx.save();
    ctx.fillStyle = "#2e3440";
    ctx.fillRect(p.x-18,p.y-26,36,13);
    ctx.fillStyle = "#eceff4";
    ctx.font = "bold 11px monospace";
    ctx.textAlign = "center";
    ctx.fillText("EXIT",p.x,p.y-16);
    ctx.restore();
  }
  if (replay) {
    const previous = replay.frames[state.tick - 1];
    for (const unit of state.units) {
      const prior = previous?.units.find(v => v.id === unit.id);
      if (prior && (prior.q !== unit.q || prior.r !== unit.r)) {
        const start = locate(prior.q, prior.r), end = locate(unit.q, unit.r);
        ctx.beginPath();
        ctx.moveTo(start.x, start.y);
        ctx.lineTo(end.x, end.y);
        ctx.strokeStyle = SIDE_COL[state.side];
        ctx.lineWidth = 5;
        ctx.stroke();
      }
    }
    for (const contact of state.contacts) {
      const prior = previous?.contacts.find(c => c.contact_id === contact.contact_id);
      if (!contact.current || !prior?.current || (contact.q === prior.q && contact.r === prior.r)) continue;
      const start = locate(prior.q, prior.r), end = locate(contact.q, contact.r);
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(start.x, start.y);
      ctx.lineTo(end.x, end.y);
      ctx.strokeStyle = SIDE_COL[state.side === "blue" ? "red" : "blue"];
      ctx.setLineDash([4, 3]);
      ctx.lineWidth = 3;
      ctx.stroke();
      ctx.restore();
    }
    for (const entry of state.events) {
      if (entry.kind !== "battle" || !entry.hex) continue;
      const point = locate(...entry.hex);
      hexPath(point.x, point.y, S - 3);
      ctx.strokeStyle = "#953d2b";
      ctx.lineWidth = 4;
      ctx.stroke();
    }
  }
  drawSupply();
  fieldDepot.drawRoute();
  if (fieldDepot.overlay()) fieldDepot.drawTraffic();
  if (waypoint) {
    const p = locate(...waypoint);
    hexPath(p.x,p.y,S-5);
    ctx.strokeStyle = "#364e70";
    ctx.lineWidth = 3;
    ctx.stroke();
  }
  const plotUnits = fieldDepot.plotting() ? [] : draftRoutes ? state.units.filter(u => draftRoutes.has(u.id)) : formations();
  for (const u of plotUnits) {const p=locate(u.q,u.r);hexPath(p.x,p.y,S-2);ctx.strokeStyle="#2d4f66";ctx.lineWidth=2.5;ctx.stroke();
    if (u.guard && u.order.type === "defend" && !draftRoutes && !preview) {
      ctx.save();
      ctx.strokeStyle = "#2e5465";
      ctx.lineWidth = 3;
      if (u.guard.status !== "Ready") ctx.setLineDash([5,4]);
      for (const site of u.guard.sites) {
        const dest = locate(...site);
        hexPath(dest.x, dest.y, S-7);
        ctx.stroke();
      }
      ctx.restore();
    }
    const watch = preview?.get(u.id)?.watch || (!preview && !draftRoutes && u.order.watch);
    if (watch) {
      const [q,r] = preview?.get(u.id)?.post || u.order.target;
      const zone = watch === "approach" ? [[0,0],[1,0],[1,-1],[0,-1],[-1,0],[-1,1],[0,1]] : [[0,0]];
      ctx.save();
      ctx.strokeStyle = "#344e68";
      for (const [a,b] of zone) {
        if (!tiles.has(key(q+a,r+b))) continue;
        const point = locate(q+a,r+b);
        hexPath(point.x,point.y,S-3);
        ctx.lineWidth = a || b ? 1.5 : 3;
        ctx.setLineDash(a || b ? [4,3] : []);
        ctx.stroke();
      }
      ctx.restore();
    }
    const path=draftRoutes?.get(u.id)?.path ?? preview?.get(u.id)?.movement ?? preview?.get(u.id)?.path ?? u.order.path;if(path.length){
      ctx.beginPath();ctx.moveTo(p.x,p.y);for(const step of path){const q=locate(...step);ctx.lineTo(q.x,q.y)}ctx.strokeStyle=SIDE_COL[u.side];ctx.lineWidth=3;ctx.setLineDash(watch ? [2,5] : [7,4]);ctx.stroke();ctx.setLineDash([]);
      const target=locate(...path[path.length-1]);ctx.beginPath();ctx.arc(target.x,target.y,9,0,2*Math.PI);ctx.strokeStyle=SIDE_COL[u.side];ctx.lineWidth=2;ctx.stroke();
    }
  }
  if (draftRoutes) {
    ctx.save();
    ctx.font = "bold 11px monospace";
    ctx.textAlign = "center";
    for (const row of draftRoutes.values()) {
      if (!row.approach) continue;
      const p = locate(...row.approach);
      ctx.fillStyle = "#2e3440";
      ctx.fillRect(p.x-13,p.y-20,26,14);
      ctx.fillStyle = "#eceff4";
      ctx.fillText(row.order.unit_id.split("-").at(-1),p.x,p.y-9);
    }
    ctx.restore();
  }
  if ($("links").getAttribute("aria-pressed") === "true") {
    ctx.save();
    for (const unit of state.units) {
      const link = unit.command_links?.[0];
      const parent = state.units.find(v => v.id === link?.to);
      if (!parent || !unit.strength || !parent.strength) continue;
      const from = locate(unit.q, unit.r), to = locate(parent.q, parent.r);
      ctx.beginPath();
      ctx.moveTo(from.x, from.y);
      ctx.lineTo(to.x, to.y);
      ctx.lineWidth = group.has(unit.id) || group.has(parent.id) ? 3 : 1.6;
      ctx.strokeStyle = link.connected ? "#285859" : "#963e35";
      ctx.setLineDash(link.connected ? [] : [6, 4]);
      ctx.stroke();
    }
    ctx.restore();
  }
  const groups=new Map();
  for(const c of state.contacts.filter(plottedContact)){const k=key(c.q,c.r);if(!groups.has(k))groups.set(k,[]);groups.get(k).push({...c,opponent:true,side:state.side==="blue"?"red":"blue"})}
  for (const unit of state.units.filter(u => u.strength > 0)) {
    let q = unit.q, r = unit.r;
    const next = replay?.destinations?.get(unit.id);
    if (next) {
      q += (next.q - q) * replay.fraction;
      r += (next.r - r) * replay.fraction;
    }
    const k = key(q, r);
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(unit);
  }
  for(const [k,g] of groups){
    const [q,r]=k.split(",").map(Number),p=locate(q,r);
    // Selected friendly unit is drawn on top of a stack.
    g.sort((a,b)=>(group.has(a.id)?1:0)-(group.has(b.id)?1:0)||Number(!a.opponent)-Number(!b.opponent)||Number(!!a.current)-Number(!!b.current));
    const top=g[g.length-1],n=g.length;
    for(let i=0;i<Math.min(n-1,3);i++){ctx.fillStyle="#52605c";ctx.fillRect(p.x-19+i*3,p.y-12+i*3,39,23);ctx.strokeStyle="#d9d4c0";ctx.lineWidth=.7;ctx.strokeRect(p.x-19+i*3,p.y-12+i*3,39,23)}
    const x=p.x-19+(n>1?4:0),y=p.y-12+(n>1?3:0);
    ctx.save();if(top.opponent&&!top.current)ctx.globalAlpha=.61;
    ctx.fillStyle=SIDE_COL[top.side];ctx.fillRect(x,y,38,23);ctx.lineWidth=group.has(top.id)?2:1;ctx.strokeStyle=group.has(top.id)?"#f3e6b7":"#263b3e";if(top.opponent&&!top.current)ctx.setLineDash([3,2]);ctx.strokeRect(x,y,38,23);ctx.setLineDash([]);
    ctx.strokeStyle="#e8eee4";ctx.lineWidth=1.3;
    if(top.opponent){ctx.fillStyle="#f3e5d4";ctx.font="bold 14px system-ui";ctx.textAlign="center";ctx.fillText("?",x+19,y+17)}
    else if(top.kind==="army"||top.kind==="corps"){ctx.fillStyle="#f1f0e4";ctx.font="bold 10px system-ui";ctx.textAlign="center";ctx.fillText(top.kind==="army"?"ARMY":"HQ",x+19,y+15)}
    else {
      ctx.beginPath();
      ctx.moveTo(x+34,y+4);ctx.lineTo(x+4,y+19);
      if (top.kind!=="cavalry") {ctx.moveTo(x+4,y+4);ctx.lineTo(x+34,y+19)}
      ctx.stroke();
      if (camera.z >= .85) {
        ctx.fillStyle="#2e3440";ctx.font="bold 10px monospace";ctx.textAlign="center";
        const label = top.id.split("-").at(-1);
        ctx.strokeStyle="#e5dfce";ctx.lineWidth=2;ctx.strokeText(label,x+19,y-4);ctx.fillText(label,x+19,y-4);
      }
    }
    if(n>1){ctx.fillStyle="#263a3d";ctx.fillRect(x+29,y+13,13,12);ctx.fillStyle="#fff";ctx.font="bold 9px system-ui";ctx.textAlign="center";ctx.fillText(n,x+35,y+22)}
    if(top.engaged){ctx.fillStyle="#e9a77b";ctx.beginPath();ctx.arc(x+1,y+1,4,0,2*Math.PI);ctx.fill()}
    ctx.restore();
  }
  fieldDepot.drawSites();
  if(hover){const p=locate(hover.q,hover.r);hexPath(p.x,p.y,S-1);ctx.strokeStyle=plotting?"#f2df9c":"#f0e6c3";ctx.lineWidth=1.7;ctx.stroke()}
}
function hexAt(clientX,clientY){
  const r=canvas.getBoundingClientRect(),x=(clientX-r.left-camera.x)/camera.z,y=(clientY-r.top-camera.y)/camera.z;
  const fq=(SQ/3*x-y/3)/S,fr=(2/3*y)/S,fs=-fq-fr;
  let q=Math.round(fq),rr=Math.round(fr),s=Math.round(fs);
  const dq=Math.abs(q-fq),dr=Math.abs(rr-fr),ds=Math.abs(s-fs);
  if(dq>dr&&dq>ds)q=-rr-s;else if(dr>ds)rr=-q-s;
  return tiles.get(key(q,rr))||null;
}
function plottedContact(c) {
  return c.confidence !== "archived";
}
function contactStatus(c) {
  if (c.current && c.report_minutes) return "Report · seen " + c.age_minutes + " min ago · " +
    c.confidence + " confidence" + (c.retreating ? " · retreating" : "");
  if (c.current && c.retreating) return "Current · retreating";
  if (c.current) return c.confidence ? "Current · " + c.confidence + " confidence" : "Current";
  if (c.age_minutes == null) return "Stale";
  const hours = Math.floor(c.age_minutes / 60);
  const age = (hours ? hours + "h " : "") + c.age_minutes % 60 + "m ago";
  if (!plottedContact(c)) return "Archived · " + age + (c.position_checked ? " · Position rechecked" : "");
  return "Low confidence · " + age;
}
function contactStrength(contact) {
  if (contact.strength_range) return contact.strength_range.join("–") + " pts";
  const legacy = {high:"70–100%", reduced:"30–70%", low:"under 30%"};
  return legacy[contact.strength_estimate] || "unknown";
}
function showContacts(tile) {
  if (replay) pauseReplay();
  const list = $("sightings");
  list.replaceChildren();
  const reports = state.contacts.filter(c => !tile || (c.q === tile.q && c.r === tile.r));
  if (!reports.length) list.append(node("p", "No sightings recorded."));
  for (const c of reports.sort((a,b) => Number(b.current) - Number(a.current) ||
      Number(plottedContact(b)) - Number(plottedContact(a)) || a.age_minutes - b.age_minutes)) {
    const row = node("button", undefined, "sighting");
    row.append(node("strong", c.contact_id + " · " + title(c.kind) + " · " + contactStrength(c)),
      node("span", "Hex " + key(c.q,c.r) + " · " + contactStatus(c) +
        " · T" + c.last_seen_turn + " " + turnTime(c.last_seen_tick) + " · " + (c.observation || "sighting")));
    row.onclick = () => {
      const p = locate(c.q, c.r);
      camera.x = canvas.clientWidth / 2 - p.x * camera.z;
      camera.y = canvas.clientHeight / 2 - p.y * camera.z;
      $("contacts").close();
      draw();
    };
    list.append(row);
  }
  $("contacts").showModal();
}
$("intel").onclick = () => showContacts(null);
function transportAt(tile) {
  const cfg = state.scenario.supply;
  const model = state.scenario.logistics;
  if (!model || !cfg || !fieldDepot.overlay()) return [];
  const here = p => p && p[0] === tile.q && p[1] === tile.r;
  const limits = cfg.limits || [];
  const rows = [];
  function add(kind) {
    const value = limits.find(item => item.kind === kind && here(item.at))?.capacity ?? model.capacity[kind];
    rows.push(title(kind) + " " + value + " loads/h");
  }
  if (cfg.blue.some(here) || cfg.red.some(here)) add("depot");
  if (tile.terrain === "ford") add("crossing");
  for (const row of state.road_traffic || []) {
    if (!here(row.start) && !here(row.end)) continue;
    const share = Math.round(state.scenario.road_use[row.kind]*100);
    const span = tiles.get(row.end.join(","))?.terrain === "ford";
    rows.push(title(row.kind) + " " + row.start + " → " + row.end + " · " + share +
      "% of link" + (span ? " and crossing" : "") + " for " + row.ticks*state.scenario.tick_minutes + " min");
  }
  for (const item of limits) {
    if (!item.to || !(here(item.at) || here(item.to))) continue;
    const other = here(item.at) ? item.to : item.at;
    rows.push(title(item.kind) + " to " + other.join(",") + " " + item.capacity + " loads/h");
  }
  return rows;
}
function showHover(t){
  hover=t;const tip=$("hex-tip");if(!t){tip.style.display="none";draw();return}
  const own=state.units.filter(u=>u.q===t.q&&u.r===t.r&&u.strength>0),cs=state.contacts.filter(c=>plottedContact(c)&&c.q===t.q&&c.r===t.r);
  const bridge = state.crossings?.find(site => site.q === t.q && site.r === t.r);
  const terrain = bridge ? bridge.name + " bridge · " + bridgeStatus(bridge) : (t.name ? t.name + " · " : "") + title(t.terrain);
  const text=[`Hex ${t.q},${t.r} · ${terrain}`,...own.map(u=>u.name),...cs.map(c=>`${c.kind} · ${contactStrength(c)} · ${contactStatus(c)}`)];
  const count = own.filter(u => !["army","corps"].includes(u.kind)).length;
  if (own.length) text.splice(1, 0, "Stack " + count + "/" + state.rules.stack_limit_divisions + (count >= state.rules.stack_limit_divisions ? " · full" : ""));
  text.push(...transportAt(t), ...fieldDepot.hint(t));
  tip.textContent=text.join(" | ");tip.style.display="block";draw();
}
async function hexClick(t, extend, via=false){
  if (fieldDepot.plotting()) return fieldDepot.choose(t,via);
  if (via && t && canEdit() && selectedUnit()) {
    if (!(t.terrain in state.rules.terrain_travel_ticks)) return setStatus("Choose a passable waypoint.",true);
    waypoint = [t.q,t.r];
    $("guidance").textContent = guidance();
    setStatus(guidance());
    draw();
    return;
  }
  if(!t||!state)return;
  if(!extend&&plotting&&canEdit()&&selectedUnit()){
    await plan(t);return;
  }
  const own=state.units.filter(u=>u.q===t.q&&u.r===t.r&&u.strength>0);
  if(own.length){const i=own.findIndex(u=>u.id===selected);const next = extend ? own.find(v => !group.has(v.id)) || own[Math.max(i,0)] : own[(i+1)%own.length];
    selectUnit(next.id, false, extend)}
  else if (state.contacts.some(c => plottedContact(c) && c.q === t.q && c.r === t.r)) showContacts(t);
  else showHover(t);
}
function zoom(f,x=canvas.clientWidth/2,y=canvas.clientHeight/2){
  const old=camera.z;camera.z=Math.max(.22,Math.min(2.8,old*f));camera.x=x-(x-camera.x)*camera.z/old;camera.y=y-(y-camera.y)*camera.z/old;draw();
}
canvas.addEventListener("pointerdown",e=>{if(e.button!==0)return;drag={x:e.clientX,y:e.clientY,cx:camera.x,cy:camera.y,moved:false};canvas.setPointerCapture(e.pointerId)});
canvas.addEventListener("pointermove",e=>{
  if(drag){const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.hypot(dx,dy)>4)drag.moved=true;if(drag.moved){camera.x=drag.cx+dx;camera.y=drag.cy+dy;canvas.classList.add("dragging");draw()}}
  else if(state)showHover(hexAt(e.clientX,e.clientY));
});
canvas.addEventListener("pointerup",e=>{if(e.button!==0||!drag)return;const moved=drag.moved;drag=null;canvas.classList.remove("dragging");if(!moved)hexClick(hexAt(e.clientX,e.clientY), e.ctrlKey || e.metaKey, e.shiftKey)});
canvas.addEventListener("pointercancel",()=>{drag=null;canvas.classList.remove("dragging")});
canvas.addEventListener("pointerleave",()=>{if(!drag)showHover(null)});
canvas.addEventListener("wheel",e=>{e.preventDefault();const r=canvas.getBoundingClientRect();zoom(Math.exp(-e.deltaY*.0015),e.clientX-r.left,e.clientY-r.top)},{passive:false});
new ResizeObserver(()=>{if(firstFit||!state)draw();else fitMap()}).observe($("map-wrap"));
$("fit").onclick=fitMap;$("zoom-in").onclick=()=>zoom(1.2);$("zoom-out").onclick=()=>zoom(1/1.2);
$("supply").onclick = () => {
  const enabled = $("supply").getAttribute("aria-pressed") !== "true";
  $("supply").setAttribute("aria-pressed", enabled);
  $("guidance").textContent = guidance();
  setStatus(enabled ? "Select formations to trace estimated supply routes from current sightings." : "Supply overlay hidden.");
  draw();
};
$("links").onclick = () => {
  const enabled = $("links").getAttribute("aria-pressed") !== "true";
  $("links").setAttribute("aria-pressed", enabled);
  if (enabled) setStatus("HQ links · Solid within range · Dashed outside range");
  else setStatus("Command overlay hidden.");
  draw();
};
$("toggle-fog").onclick=()=>{fog=!fog;$("toggle-fog").textContent=fog?"Fog on":"Fog off";$("toggle-fog").setAttribute("aria-pressed",fog);draw()};
$("toggle-grid").onclick=()=>{coords=!coords;$("toggle-grid").textContent=coords?"Coords on":"Coords off";$("toggle-grid").setAttribute("aria-pressed",coords);draw()};
$("battle").onchange = renderReports;
const menu = $("orders");
$("cancel").onclick = () => menu.close();
menu.onclose = () => {
  preview = null;
  waypoint = null;
  plotting = false;
  renderDetail();
  draw();
};
function columnWarning(routes) {
  const gap = state.scenario.column_ticks;
  if (!gap) return "";
  const roads = new Set(state.scenario.roads.map(edge => edge.map(String).sort().join("–")));
  const used = new Map();
  function mark(from,next,who) {
    const crossing = state.scenario.road_use && tiles.get(String(next))?.terrain === "ford";
    if (!crossing && !roads.has([String(from), String(next)].sort().join("–"))) return;
    const direction = crossing ? "crossing " + next : from + " → " + next;
    if (!used.has(direction)) used.set(direction,new Set());
    used.get(direction).add(who);
  }
  const d = state.depot;
  if (d && state.scenario.road_use) {
    const route = d.pending || d;
    const wagons = {name:"Field wagons"};
    let from = route.source || d.at;
    for (const next of route.path) {
      mark(from,next,wagons);
      from = next;
    }
  }
  for (const u of state.units) {
    if (!u.strength || ["army","corps"].includes(u.kind)) continue;
    if (!routes.has(u.id) && u.order.type === "reserve") continue;
    const path = routes.get(u.id)?.path || u.order.path;
    let last = [u.q, u.r];
    for (const next of path) {
      mark(last,next,u);
      last = next;
    }
  }
  for (const [edge, units] of used) {
    if (units.size > 1 && [...units].some(u => routes.has(u.id))) {
      return (edge.startsWith("crossing") ? "Shared " : "Shared road ") + edge + " · " + [...units].map(u => u.name).join(", ") +
        ". Columns pass at least " + gap * state.scenario.tick_minutes / 60 +
        " h apart. Final assault steps are exempt. Times exclude queues. Shift-click a waypoint to split the column.";
    }
  }
  return "";
}

async function plan(tile, plotExit = false) {
  const unit = selectedUnit();
  if (!canEdit() || !unit || !tile || menu.open) return;
  const target = [tile.q, tile.r];
  const units = formations();
  const current = state, via = waypoint;
  const selection = [...group].join();
  try {
    const alreadyThere = units.filter(u => u.q === tile.q && u.r === tile.r);
    const mission = state.scenario.breakout;
    const exitRoad = mission?.side === state.side && mission.exits.find(r => r.q === tile.q && r.r === tile.r);
    if (units.some(u => ["routed","shattered"].includes(u.condition))) throw Error("Rally broken formations before moving.");
    const canExit = exitRoad && units.every(u => !u.condition && !u.engaged && !["army","corps"].includes(u.kind));
    if (plotExit && !canExit) throw Error("Select combat formations out of contact to plot an exit.");
    if (alreadyThere.length && !canExit) {
      throw Error(alreadyThere.map(u => u.name).join(", ") + " already at destination. Remove from group or choose another hex.");
    }
    const canReserve = !alreadyThere.length && state.scenario.reserve_ticks &&
      units.every(u => !u.condition && !u.engaged && !u.cooldown && !["army","corps"].includes(u.kind));
    const request = reserve => json("/api/preview-group", {
      side: state.side, orders: units.map(u => ({
        unit_id: u.id, type: reserve ? "reserve" : alreadyThere.includes(u) ? "exit" : u.condition ? "withdraw" : "march",
        target, via: alreadyThere.includes(u) ? undefined : via || undefined
      }))
    });
    const [movement, response] = await Promise.all([request(false),canReserve ? request(true) : null]);
    if (state !== current || waypoint !== via || !canEdit() || selection !== [...group].join() || menu.open) return;
    const pace = $("march-pace");
    $("pace-choice").hidden = !movement.some(r => r.forced_estimate) || units.some(u => ["army","corps"].includes(u.kind));
    pace.value = "ordinary";
    const intent = $("intent");
    intent.replaceChildren();
    for (const option of $("order-type").options) {
      if (!alreadyThere.length && !option.disabled && !["hold","defend"].includes(option.value)) intent.add(new Option(option.text, option.value));
    }
    if (canExit) intent.add(new Option("Exit map", "exit"));
    intent.value = plotExit || alreadyThere.length ? "exit" : units.some(u=>u.condition) ? "withdraw" : stationary() ? "march" : $("order-type").value;
    const watch = $("watch");
    watch.value = unit.order.watch || "contact";
    function renderPlan() {
      const reserve = intent.value === "reserve";
      const normal = reserve ? response : movement;
      $("timing").hidden = intent.value !== "attack";
      $("reserve-choice").hidden = !reserve;
      $("meaning").textContent = meanings[intent.value];
      const forced = pace.value === "forced";
      const routes = forced ? normal.map(r => ({...r, ...r.forced_estimate})) : normal;
      preview = new Map(units.map((u, i) => [u.id, reserve ? {...routes[i], watch:watch.value, post:target} : routes[i]]));
      $("destination").textContent = units.length + " formation(s) → " + (exitRoad ? exitRoad.name + " " : "") + target.join(",");
      $("estimate").replaceChildren(node("div", reserve ? "If alerted now · clear passage" : "Earliest arrival · clear passage"));
      if (reserve) {
        const alert = normal[0].alerts[watch.value];
        if (!visible.has(key(...target))) {
          $("estimate").append(node("p","Post out of sight. The reserve needs a report to respond. Consider sending a screen.", "delay"));
        }
        const minutes = state.scenario.reserve_ticks * state.scenario.tick_minutes;
        $("estimate").append(node("p", (alert ? "Alert now · " + alert + ". " : "No trigger reported. ") +
          "Friendly combat or enemy at post" + (watch.value === "approach" ? ", including enemy sightings one hex away" : "") +
          ". Includes " + minutes + " min mobilisation and current HQ delays. Later alerts may shift travel into darkness.", alert ? "delay" : "muted"));
      }
      if (state.clock?.night) $("estimate").append(node("p","Night · Half pace and shorter sight. Estimate includes dawn.", "delay"));
      if (!$("pace-choice").hidden) $("estimate").append(node("p", forced
        ? "Double fatigue and 1% straggling per hour. Stragglers miss combat and stay behind on exit."
        : "Pace slows at 60 and 85 fatigue. From 60, 1% straggle each hour. Hold in supply to regroup.", forced ? "delay" : "muted"));
      if (state.rules.control_delay_ticks) {
        const minutes = state.rules.control_delay_ticks * state.scenario.tick_minutes;
        $("estimate").append(node("p", "Moving between two hexes controlled by the same enemy division adds " + minutes + " min. Withdraw is exempt.", "muted"));
      }
      for (const [i,u] of units.entries()) {
        const route = preview.get(u.id);
        const eta = u.engaged ? "in contact" : route.minutes / 60 + " h · turn end " + route.end.join(",");
        const effort = route.fatigue == null || u.engaged ? "" : " · fatigue " + Math.round(route.fatigue) + " · " + route.straggling + "% behind";
        $("estimate").append(node("div", u.name + " · " + eta + effort));
        if (!u.engaged && !$("pace-choice").hidden && normal[i].forced_estimate) {
          const ordinary = normal[i], fast = ordinary.forced_estimate;
          const saved = ordinary.minutes - fast.minutes;
          const comparison = saved > 0 ? saved + " min saved by forcing" : saved < 0
            ? "Forcing costs " + -saved + " min" : "No earlier arrival by forcing";
          const limits = ordinary.pace_limits || [];
          const reasons = [];
          if (limits.includes("minimum")) reasons.push("Already at maximum land speed.");
          if (limits.includes("crossing")) reasons.push("Crossings cannot be hurried.");
          if (limits.includes("rules")) reasons.push("This ruleset gives no speed bonus.");
          const other = forced ? ordinary : fast;
          const cost = (forced ? "Ordinary" : "Forced") + " · fatigue " + Math.round(other.fatigue)
            + " · " + other.straggling + "% behind.";
          $("estimate").append(node("div", [comparison + ".", ...reasons, cost].join(" "), saved > 0 ? "muted" : "delay"));
        }
      }
      supplyOutlook(units, routes, forced);
      const timing = $("attack-time");
      timing.replaceChildren(new Option("As ready", ""));
      const tick = state.scenario.tick_minutes;
      const first = Math.max(...routes.map(route => route.minutes / tick));
      const last = state.scenario.turn_hours * 60 / tick;
      if (!units.some(u => u.engaged)) {
        for (let i = first; i <= last; i++) timing.add(new Option(turnTime(i), i));
      }
      if (units.length > 1 && timing.options.length > 1) timing.selectedIndex = 1;
      const reasons = [];
      if (state.scenario.crossing_guard && routes.some(r =>
          r.path.some(p => tiles.get(p.join(","))?.terrain === "ford"))) {
        reasons.push("Prepared infantry on a bank can contest an empty crossing. Arrival assumes clear passage.");
      }
      const traffic = columnWarning(preview);
      if (traffic) reasons.push(traffic);
      if (canExit && mission.passage_ticks) reasons.push("Exit requires another " + mission.passage_ticks * tick / 60 + " h on the road per formation, one at a time. Replacing an order resets passage.");
      if (via) reasons.push("Via " + via.join(",") + ".");
      const slots = state.rules.stack_limit_divisions;
      const regular = u => !["army","corps"].includes(u.kind) && u.strength > 0;
      const present = state.units.filter(u => regular(u) && u.q === tile.q && u.r === tile.r).length;
      if (present + units.filter(regular).length > slots) reasons.push("Only " + slots + " formations can occupy the destination. Excess arrivals wait for space.");
      for (const u of units) {
        if (["army","corps"].includes(u.kind)) reasons.push(u.name + " is an HQ. Remove it to attack.");
        else if (u.engaged) reasons.push(u.name + " must break contact before scheduling an attack.");
        else if (!reserve && preview.get(u.id).minutes > last * tick) reasons.push(u.name + " cannot arrive this turn. As ready continues next turn.");
        for (const site of preview.get(u.id).repairs || []) {
          const action = ["army","corps"].includes(u.kind) ? "HQ must wait for troops to repair" : "Estimate includes reported repairs at";
          reasons.push(u.name + " · " + action + " " + site.join(",") + ".");
        }
        for (const step of preview.get(u.id).blocked || []) {
          reasons.push(u.name + " · full stack at " + step.join(",") + ". Arrival assumes it clears. Shift-click a different waypoint to detour.");
        }
        if (u.command_delay) reasons.push(u.name + " · HQ delay " + u.command_delay * tick + " min included.");
        const receipt = preview.get(u.id).receipt;
        if (receipt) reasons.push("Current orders continue to estimated receipt at " + receipt.join(",") + ". Contact cancels the change.");
        if (u.cooldown > 1) reasons.push(u.name + " · recovery adds " + (u.cooldown - 1) * tick + " min.");
      }
      $("constraints").textContent = reasons.join(" ");
      $("stances").replaceChildren();
      for (const stance of state.rules.stances) {
        const button = node("button", title(stance));
        button.title = help[stance];
        button.onclick = () => {
          menu.close();
          issueGroup(units.map(u => {
            const order = {unit_id: u.id, type: intent.value, target, stance, path: preview.get(u.id).path};
            if (reserve) order.watch = watch.value;
            if (forced && order.path.length) order.forced = true;
            if (intent.value === "attack" && timing.value) order.attack_tick = Number(timing.value);
            return order;
          }));
        };
        $("stances").append(button);
      }
      $("approaches").hidden = reserve || forced || !!alreadyThere.length || units.length !== 2 || units.some(u => !regular(u) || u.engaged || u.condition);
      $("approaches").onclick = () => {
        menu.close();
        openDraft({target, units:units.map(u => u.id)});
      };
      const relief = $("relief");
      relief.replaceChildren();
      if (!reserve && !forced && units.length === 1 && regular(unit) && !unit.engaged && !via &&
          routes[0].path.length === 1 && present) {
        const partners = state.units.filter(u => regular(u) && u.q === tile.q && u.r === tile.r &&
          !u.engaged && ["hold","defend"].includes(u.order.type));
        if (partners.length) {
          relief.append(node("strong", "Rotate with a neighbour"),
            node("p", "Issues two opposite marches. Both pay travel time and leave prepared defences. Contact can interrupt relief.", "muted"));
          for (const partner of partners) {
            const button = node("button", partner.name + " · cohesion " + Math.round(partner.cohesion) +
              " · fatigue " + Math.round(partner.fatigue));
            button.onclick = () => {
              menu.close();
              issueGroup([
                {unit_id:unit.id, type:"march", target, path:[target]},
                {unit_id:partner.id, type:"march", target:[unit.q,unit.r], path:[[unit.q,unit.r]]}
              ]);
            };
            relief.append(button);
          }
        }
      }
      draw();
    }
    intent.onchange = watch.onchange = pace.onchange = renderPlan;
    renderPlan();
    menu.showModal();
  } catch (error) {
    setStatus(error.message, true);
  }
}
canvas.addEventListener("contextmenu", event => {
  event.preventDefault();
  const tile = hexAt(event.clientX, event.clientY);
  if (fieldDepot.plotting()) return fieldDepot.choose(tile,event.shiftKey);
  plan(tile);
});
$("side").onchange=switchSide;
$("order-type").onchange=()=>{plotting=false;renderDetail()};
function stationary() {
  return ["hold", "defend"].includes($("order-type").value);
}
function issuePosition(type) {
  if (!canEdit() || !selectedUnit()) return;
  issueGroup(formations().map(u => ({unit_id:u.id, type, stance:$("stance").value})));
}
$("plot").onclick = () => {
  fieldDepot.close();
  if (!canEdit() || !selectedUnit()) return;
  if (stationary()) return issuePosition($("order-type").value);
  plotting = !plotting;
  renderDetail();
};
$("defend").onclick = () => issuePosition("defend");
$("defend").title = meanings.defend;
$("hold").onclick = () => issuePosition("hold");
$("concede").onclick = () => {
  if (!canEdit()) return;
  const current = state;
  const dialog = $("concession");
  dialog.returnValue = "";
  $("concession-summary").textContent = state.scenario.sides[state.side].name + " will lose immediately, regardless of points. This ends the game for both sides.";
  dialog.onclose = () => {
    if (dialog.returnValue === "concede" && state === current) mutate("/api/concede", {turn:state.turn}, "Operation conceded.");
  };
  dialog.showModal();
};
$("commit").onclick=()=>mutate(state.committed[state.side]?"/api/uncommit":"/api/commit",{},state.committed[state.side]?"Orders open for revision.":"Orders committed.");
$("auto").onclick=()=>mutate("/api/local-opponent",{},"Resolved with the local rules opponent.");
$("reset").onclick = async () => {
  if (busy || replay) return;
  try {
    const games = await json("/api/scenarios", {});
    if (busy || replay || $("new-game").open) return;
    const picker = $("game-map"), side = $("game-side");
    picker.replaceChildren(...games.map(game => new Option(game.name, game.id)));
    picker.value = state.scenario.id;
    const configure = () => {
      const game = games.find(g => g.id === picker.value);
      $("game-description").textContent = game.max_turns + " turns · " + game.turn_hours +
        " h each · " + game.description;
      const selectedSide = side.value || state.side;
      side.replaceChildren(...Object.entries(game.sides).map(([key, army]) => new Option(army.name, key)));
      side.value = selectedSide;
      side.onchange = () => $("game-brief").textContent = game.sides[side.value].brief;
      side.onchange();
    };
    picker.onchange = configure;
    side.replaceChildren();
    configure();
    $("new-game").showModal();
  } catch (error) {
    setStatus(error.message, true);
  }
};
$("game-cancel").onclick = () => $("new-game").close();
$("game-start").onclick = () => {
  $("new-game").close();
  return mutate("/api/reset", {scenario:$("game-map").value, side:$("game-side").value}, "New game started.");
};
function download(name,data){const blob=new Blob([JSON.stringify(data,null,2)],{type:"application/json"}),url=URL.createObjectURL(blob),a=node("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}
$("export").onclick=()=>{if(state){download(`observation-${state.side}-turn${state.turn}.json`,state);setStatus("Exported the selected side's intelligence.")}};
$("save").onclick=async()=>{try{download(`wargame-save-turn${state.turn}.json`,await json("/api/save"));setStatus("Full private save exported.")}catch(e){setStatus(e.message,true)}};
$("import").onclick=()=>$("order-file").click();$("load").onclick=()=>$("save-file").click();
$("order-file").onchange=async e=>{const file=e.target.files[0];e.target.value="";if(!file)return;try{await mutate("/api/import",{packet:JSON.parse(await file.text())},"External orders imported.")}catch(err){setStatus(err.message,true)}};
$("save-file").onchange=async e=>{const file=e.target.files[0];e.target.value="";if(!file)return;try{await mutate("/api/load",{save:JSON.parse(await file.text())},"Save loaded.")}catch(err){setStatus(err.message,true)}};
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&plotting){plotting=false;renderDetail()}});
fieldDepot.bind();
(async()=>{try{state=await json("/api/view?side=blue");refresh();setStatus("Ready. Select a division and plot a destination.")}catch(e){setStatus("Unable to connect: "+e.message,true)}})();

function renderDispatch() {
  const entries = state.battles.filter(entry => entry.engagement === $("fight").value);
  const body = $("dispatch-body");
  body.replaceChildren();
  if (!entries.length) return;
  const stamp = entry => "T" + entry.turn + " " + turnTime(entry.tick);
  const last = entries.at(-1);
  body.append(node("h3", last.outcome), node("p", stamp(entries[0]) + " – " + stamp(last)));
  const sightings = entries.filter(entry => entry.enemy_strength);
  body.append(node("h3", "Estimated enemy strength"));
  if (sightings.length) {
    const first = sightings[0], latest = sightings.at(-1);
    for (const entry of new Set([first, latest])) {
      body.append(node("div", stamp(entry) + " · " + entry.enemy_strength.join("–") + " points engaged"));
    }
  } else body.append(node("p", "No strength estimate recorded."));
  body.append(node("p", "Estimated enemy losses · " + (last.enemy_losses || "unknown"), "muted"));
  const totals = new Map();
  const factors = new Map();
  for (const entry of entries) {
    for (const detail of entry.details) {
      if (!totals.has(detail.id)) totals.set(detail.id, {name: detail.name, changes: {}});
      const changes = totals.get(detail.id).changes;
      for (const [field, [start, end]] of Object.entries(detail.changes)) {
        changes[field] = [changes[field]?.[0] ?? start, end];
      }
      for (const [name, value] of Object.entries(detail.factors)) {
        const percent = Math.round((value - 1) * 100);
        const label = detail.name + " · " + name + " " + (percent > 0 ? "+" : "") + percent + "%";
        if (!factors.has(label)) factors.set(label, []);
        factors.get(label).push(stamp(entry));
      }
    }
  }
  if ($("losses").checked) {
    const table = node("table");
    const header = table.insertRow();
    for (const col of ["Formation", "Strength", "Cohesion", "Morale", "Fatigue"]) header.append(node("th", col));
    for (const unit of totals.values()) {
      const row = table.insertRow();
      row.insertCell().textContent = unit.name;
      for (const field of ["strength", "cohesion", "morale", "fatigue"]) {
        row.insertCell().textContent = unit.changes[field]?.join(" → ") ?? "—";
      }
    }
    body.append(table);

  }
  if ($("factors").checked) {
    body.append(node("h3", "Friendly power modifiers"));
    if (!factors.size) body.append(node("p", "No order, stance or terrain bonuses recorded."));
    for (const [label, times] of factors) {
      body.append(node("div", label + " · " + times.length + " intervals from " + times[0]));
    }
  }
  if ($("history").checked) {
    for (const entry of entries) {
      const row = node("div", undefined, "event battle");
      row.append(node("time", stamp(entry)));
      appendEnemyReport(row, entry);
      row.append(node("span", entry.message));
      body.append(row);
    }
  }
}
$("open-report").onclick = () => {
  const fights = new Map();
  for (const entry of state.battles) {
    if (entry.engagement) fights.set(entry.engagement, entry);
  }
  const picker = $("fight");
  picker.replaceChildren();
  let preferred = null;
  for (const [id, entry] of [...fights].reverse()) {
    const hex = entry.hex.join(",");
    const objective = state.objectives.find(o => key(o.q, o.r) === hex);
    picker.add(new Option("T" + entry.turn + " " + turnTime(entry.tick) + " · " + (objective?.name || "Hex " + hex), id));
    if (hex === $("battle").value && !preferred) preferred = id;
  }
  if (preferred) picker.value = preferred;
  renderDispatch();
  $("dispatch").showModal();
};
for (const id of ["fight", "losses", "factors", "history"]) $(id).onchange = renderDispatch;

function pauseReplay() {
  cancelAnimationFrame(playback);
  clearTimeout(replay.finish);
  replay.destinations = null;
  playback = null;
  $("play").textContent = "Play";
  draw();
}
function showFrame(index) {
  const frame = replay.frames[index];
  state = {...replay.live, road_traffic:undefined, depot:undefined, enemy_depot:undefined, deliveries:undefined, evacuation:undefined, crossings:undefined, ...frame, phase:"replay", battles:[], result:null, outcome:null};
  $("timeline").value = index;
  $("clock").textContent = turnTime(index);
  $("back").disabled = index === 0;
  $("forward").disabled = index === replay.frames.length - 1;
  $("next-contact").disabled = $("forward").disabled;
  $("hex-tip").style.display = "none";
  hover = null;
  refresh();
  $("events").scrollTop = 0;
  if ($("forward").disabled) {
    const finish = replay.auto && playback;
    pauseReplay();
    if (finish) replay.finish = setTimeout(exitReplay, 600);
  }
}
function nextContact() {
  pauseReplay();
  for (let index = state.tick + 1; index < replay.frames.length; index++) {
    const frame = replay.frames[index];
    const previous = replay.frames[index - 1];
    const event = frame.events.find(entry => {
      if (entry.kind === "combat" || entry.kind === "intelligence") return true;
      if (entry.kind !== "battle") return false;
      const prior = previous.events.find(row => row.kind === "battle" && row.engagement === entry.engagement);
      return !prior || entry.enemy_losses || prior.enemy_strength?.[0] !== entry.enemy_strength?.[0];
    });
    if (!event) continue;
    showFrame(index);
    if (event.hex) {
      const point = locate(...event.hex);
      camera.x = canvas.clientWidth / 2 - point.x * camera.z;
      camera.y = canvas.clientHeight / 2 - point.y * camera.z;
      draw();
    }
    const report = $("events").children[frame.events.indexOf(event)];
    if (report) $("events").scrollTop = report.offsetTop - $("events").firstElementChild.offsetTop;
    setStatus("Contact · " + turnTime(index) + (event.hex ? " · Hex " + event.hex.join(",") : ""));
    return;
  }
  setStatus("No further contact events this turn.");
}
$("next-contact").onclick = nextContact;
function playReplay() {
  if ($("forward").disabled) showFrame(0);
  $("play").textContent = "Pause";
  clearTimeout(replay.finish);
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  function advance() {
    const next = replay.frames[state.tick + 1];
    const duration = Number($("speed").value);
    const start = performance.now();
    replay.fraction = 0;
    if (!reduced) replay.destinations = new Map(next.units.map(u => [u.id, u]));
    function animate(now) {
      const t = Math.max(0, Math.min(1, (now - start) / duration));
      replay.fraction = t * t * (3 - 2 * t);
      if (t < 1) {
        if (!reduced) draw();
        playback = requestAnimationFrame(animate);
        return;
      }
      replay.destinations = null;
      showFrame(next.tick);
      if (playback) advance();
    }
    playback = requestAnimationFrame(animate);
  }
  advance();
}
function exitReplay() {
  pauseReplay();
  if (replay.auto) $("speed").value = replay.previousSpeed;
  state = replay.live;
  selected = replay.selected;
  group = replay.group;
  camera = replay.camera;
  replay = null;
  $("transport").hidden = true;
  $("hex-tip").style.display = "none";
  hover = null;
  refresh();
  setStatus("Returned to live play.");
}
async function loadReplay(auto) {
  const frames = await json("/api/replay", {side:state.side});
  if (!frames.length || frames[0].turn !== state.replay_turn) throw Error("Replay unavailable. Refresh the game.");
  beginReplay(frames, auto);
}
function beginReplay(frames, auto) {
  fieldDepot.close();
  replay = {live:state, frames, selected, group:new Set(group), camera:{...camera}, auto, previousSpeed:$("speed").value};
  if (auto) $("speed").value = "200";
  $("transport").hidden = false;
  $("timeline").max = frames.length - 1;
  setStatus(auto ? "Resolving turn " + state.replay_turn + " · Escape to skip" : "Replay · Reports by interval");
}
$("replay").onclick = async () => {
  if (replay) return exitReplay();
  if (busy) return;
  busy = true;
  plotting = false;
  refresh();
  try {
    await loadReplay(false);
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    busy = false;
  }
  if (replay) showFrame(0);
  else refresh();
};
$("play").onclick = () => playback ? pauseReplay() : playReplay();
$("back").onclick = () => { pauseReplay(); showFrame(state.tick - 1); };
$("forward").onclick = () => { pauseReplay(); showFrame(state.tick + 1); };
$("timeline").oninput = () => { pauseReplay(); showFrame(Number($("timeline").value)); };
$("speed").onchange = () => {
  if (playback) { pauseReplay(); playReplay(); }
};
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && fieldDepot.escape()) return;
  if (event.key === "Escape" && waypoint && !menu.open) {
    waypoint = null;
    $("guidance").textContent = guidance();
    setStatus("Waypoint cleared.");
    draw();
  }
  if (replay && !$("contacts").open && !$("turn-journal").open && event.key === "Escape") exitReplay();
});
$("attack-time").title = "Elapsed time from turn start. Early units wait outside the target. As ready allows separate arrivals.";
$("stance").title = "Stance affects combat power and losses. Movement speed stays the same.";
$("stance").onchange = () => $("guidance").textContent = help[$("stance").value];
$("hold").title = "Cancel the selected orders. Recover cohesion and morale outside combat.";
$("toggle-fog").title = "Toggle visibility shading. Enemy information always comes from your side’s reports.";
$("auto").title = "Commit your orders and resolve the entire turn against the local opponent.";
$("plot").title = "Click a destination to preview the route and check timing before issuing orders.";

let draftRequest = 0;
let draftRoutes = null;
let pairDraft = null;
async function draftOrders() {
  const request = ++draftRequest;
  const objective = state.objectives[Number($("mission-target").value)];
  const target = pairDraft?.target ?? [objective.q, objective.r];
  const mission = $("mission-type").value;
  $("draft-help").textContent = mission === "stage" ?
    "March to separate approaches and stop. Contact en route can still lead to combat." :
    mission === "envelop" ? "Arrive together from separate approaches. The estimate includes known control delays. Movement and contact can disrupt timing." :
    "Review the proposed routes on the map. Uncheck any division to keep its current orders.";
  draftRoutes = null;
  draw();
  const draft = $("draft");
  draft.textContent = "Planning…";
  $("approve").disabled = true;
  try {
    const plan = pairDraft ? await json("/api/approaches", {
      side:state.side, target, units:pairDraft.units, stage:mission === "stage"
    }) : await json("/api/corps-plan", {
      side:state.side, hq:selected, target, mission
    });
    if (request !== draftRequest || !$("mission").open) return;
    if (plan.turn !== state.turn) throw Error("Turn changed. Refresh the game.");
    draft.replaceChildren();
    const choices = [];
    const checkedOrders = () => choices.filter(item => item.box.checked).map(item => item.order);
    for (const row of plan.proposals) {
      const label = node("label");
      const box = node("input");
      box.type = "checkbox";
      box.checked = true;
      box.onchange = refreshDraft;
      choices.push({box, order:row.order, row});
      const timing = row.order.attack_tick ? " · attack " + turnTime(row.order.attack_tick) : "";
      const approach = row.approach ? " · via " + row.approach.join(",") : "";
      const delay = row.control_minutes ? " · includes " + row.control_minutes + " min control delay" : "";
      const blocked = row.blocked?.length ? " · full stack " + row.blocked[0].join(",") : "";
      label.append(box, node("span", row.name + approach + " · " + row.minutes / 60 + " h" + timing + delay + blocked));
      draft.append(label);
    }
    for (const note of plan.notes) draft.append(node("div", note, "muted"));
    if (!choices.length) draft.append(node("p", "No available divisions for this mission."));
    function refreshDraft() {
      const chosen = choices.filter(item => item.box.checked);
      $("approve").disabled = !chosen.length;
      draftRoutes = new Map(chosen.map(item => [item.order.unit_id, item.row]));
      $("approve").textContent = chosen.length === 1 && mission === "envelop" ?
        "Issue single attack without flank" : "Issue checked orders";
      draw();
    }
    refreshDraft();
    $("approve").onclick = () => {
      const orders = checkedOrders();
      if (!orders.length) return;
      $("mission").close();
      issueGroup(orders);
    };
  } catch (error) {
    if (request === draftRequest) draft.textContent = error.message;
  }
}
function openDraft(pair) {
  pairDraft = pair;
  $("mission-name").textContent = pair ? "Approaches to " + pair.target.join(",") : selectedUnit().name;
  $("mission-target").closest("label").hidden = !!pair;
  $("mission-target").replaceChildren(...state.objectives.map((o, i) =>
    new Option(o.name + " · " + key(o.q, o.r), i)));
  for (const option of $("mission-type").options) {
    option.disabled = !!pair && !["stage","envelop"].includes(option.value);
    option.hidden = option.disabled;
  }
  $("mission-type").value = pair ? "envelop" : "march";
  $("mission").showModal();
  return draftOrders();
}
$("staff").onclick = () => openDraft(null);
$("mission").onclose = () => {
  ++draftRequest;
  pairDraft = draftRoutes = null;
  draw();
};
$("mission-type").onchange = $("mission-target").onchange = draftOrders;

// Derive the journal entirely from the selected side's recorded observations.
function journalEntries(frames, index) {
  const frame = frames[index], previous = frames[index - 1];
  if (!previous) return [];
  const items = [];
  for (const o of frame.objectives) {
    const before = previous.objectives.find(p => p.q === o.q && p.r === o.r);
    const owner = o.observed_owner;
    if (!before || before.observed_owner === owner || owner === "unknown") continue;
    const who = owner ? state.scenario.sides[owner].name : "Neutral";
    items.push({index, hex:[o.q, o.r], kind:"control", highlight:true, summary:o.name + " · " + who});
  }
  for (const event of frame.events) {
    let summary = event.message;
    let highlight = !!event.reserve_release || ["intelligence", "combat", "supply"].includes(event.kind);
    let kind = event.kind;
    if (kind === "battle") {
      const prior = previous.events.find(e => e.kind === "battle" && e.engagement === event.engagement);
      kind = "combat";
      highlight = !prior || !!event.enemy_losses || event.enemy_strength?.[0] !== prior.enemy_strength?.[0];
      summary = (event.details || []).map(d => d.name).join(", ") || "Contact";
      if (event.enemy_strength) summary += " · Enemy strength " + event.enemy_strength.join("–") + " pts";
      if (event.enemy_losses) summary += " · Estimated losses " + event.enemy_losses;
    }
    items.push({index, kind, highlight, hex:event.hex, summary, event});
  }
  return items;
}

function showJournal(frames) {
  const dialog = $("turn-journal"), list = $("journal-entries");
  const entries = frames.flatMap((frame, index) => journalEntries(frames, index));
  $("journal-heading").textContent = "Turn " + frames[0].turn + " journal";
  function render() {
    list.replaceChildren();
    const filter = $("journal-filter").value;
    for (const entry of entries) {
      if (filter !== "all" && !(filter === "highlights" ? entry.highlight : filter === entry.kind)) continue;
      const row = node("button");
      row.dataset.kind = entry.kind;
      const text = node("span");
      const location = entry.hex ? " · Hex " + entry.hex.join(",") : "";
      text.append(node("small", title(entry.kind) + location), document.createTextNode(entry.summary));
      row.append(node("time", turnTime(entry.index)), text);
      row.onclick = () => {
        dialog.close();
        if (!replay) {
          plotting = false;
          beginReplay(frames, false);
        }
        pauseReplay();
        showFrame(entry.index);
        if (entry.hex) {
          const p = locate(...entry.hex);
          camera.x = canvas.clientWidth / 2 - p.x * camera.z;
          camera.y = canvas.clientHeight / 2 - p.y * camera.z;
          draw();
        }
        const report = $("events").children[frames[entry.index].events.indexOf(entry.event)];
        if (report) $("events").scrollTop = report.offsetTop - $("events").firstElementChild.offsetTop;
        setStatus("Journal · " + turnTime(entry.index) + location);
      };
      list.append(row);
    }
    if (!list.childElementCount) list.append(node("p", "No matching reports this turn.", "muted"));
    list.scrollTop = 0;
  }
  $("journal-filter").onchange = render;
  $("journal-filter").value = "highlights";
  render();
  dialog.onclose = () => {
    $("journal-filter").onchange = null;
    list.replaceChildren();
  };
  dialog.showModal();
}

$("journal").onclick = async () => {
  if (busy) return;
  if (replay) {
    pauseReplay();
    showJournal(replay.frames);
    return;
  }
  busy = true;
  refresh();
  try {
    const frames = await json("/api/replay", {side:state.side});
    if (frames[0]?.turn !== state.replay_turn) throw Error("Journal unavailable. Refresh the game.");
    showJournal(frames);
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    busy = false;
    refresh();
  }
};
