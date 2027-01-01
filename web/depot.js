"use strict";

// All distances, reach and opening times come from the commander's engine view.
const fieldDepot = (() => {
  let shown = false, draft = null, via = null, sequence = 0, message = "", error = false;
  const at = p => p.join(",");
  const loads = n => +n.toFixed(1);
  const overlay = () => shown || $("supply").getAttribute("aria-pressed") === "true";
  const editing = () => shown && canEdit() && !!state.depot?.loads;
  const target = d => d.path.at(-1) || d.at;
  const position = d => d.at ? " · " + at(d.at) : "";
  const phase = d => d.phase === "base" ? "At base" : title(d.phase);
  function opening(minutes) {
    const length = state.scenario.turn_hours * 60;
    const start = (replay ? state.tick : 0) * state.scenario.tick_minutes;
    const elapsed = start + minutes;
    const turns = Math.max(0, Math.ceil(elapsed / length) - 1);
    const turn = state.turn + turns;
    if (turn > state.scenario.max_turns) return "after the operation ends";
    return "T" + turn + " " + turnTime((elapsed - turns*length) / state.scenario.tick_minutes);
  }
  function reset() {
    sequence++;
    draft = via = null;
    message = "";
    error = false;
  }
  function close() {
    if (!shown) return;
    reset();
    shown = false;
    refresh();
    renderDetail();
    draw();
  }
  function show() {
    if (shown) return close();
    if (!state.depot) return;
    plotting = false;
    waypoint = null;
    shown = true;
    const sources = $("depot-source");
    sources.replaceChildren(new Option("Fastest base",""));
    for (const p of state.scenario.supply[state.side]) sources.add(new Option("Base " + at(p), at(p)));
    renderDetail();
    refresh();
    draw();
  }
  function refresh() {
    const d = state.depot, button = $("wagons");
    if (busy || !d) { shown = false; reset(); }
    button.hidden = !d;
    button.disabled = busy;
    button.setAttribute("aria-pressed",String(shown));
    $("depot-bar").hidden = !shown;
    canvas.classList.toggle("wagon-plot",editing());
    if (!d) return;
    button.textContent = "Field depot · " + (d.pending ? "ordered" : d.queue ? "queue" : d.delay ? "halted" : d.loads ? loads(d.loads) : d.phase);
    button.classList.toggle("delay",d.delay || !!d.queue || d.phase === "lost");
    button.title = phase(d) + position(d) + " · " + loads(d.used) + " issued · " + loads(d.lost) +
      " lost. " + (canEdit() && d.loads ? "Select to stage or relocate wagons." : "Inspect field reserve.");
    if (!shown) return;
    const cfg = state.scenario.field_depot;
    const plan = draft?.result || d.pending;
    if (editing()) {
      const tile = plan && tiles.get(at(plan.target));
      $("map-tip").textContent = plan ? "Field depot · " + (tile?.name || at(plan.target)) +
        " · " + (plan.minutes / 60) + " h to open if clear" :
        "Field depot · click a site or Shift-click a waypoint";
    }
    $("depot-state").textContent = phase(d) + position(d) + " · " + loads(d.loads) + "/" + cfg.loads + " loads";
    $("depot-source").hidden = !editing() || d.at != null || state.scenario.supply[state.side].length < 2;
    $("depot-clear").hidden = !editing() || !d.pending;
    $("depot-suggest").hidden = !editing() || !!d.pending || (!["open","base"].includes(d.phase) && !d.delay);
    $("depot-locate").hidden = !d.at && !plan;
    $("depot-send").hidden = !editing() || !draft;
    $("depot-send").textContent = d.pending ? "Replace order" : d.at ? "Relocate" : "Send wagons";
    const summary = $("depot-plan");
    summary.classList.toggle("delay", error || d.delay || !!d.queue);
    const line = [];
    if (message) line.push(message);
    if (plan) {
      line.push((draft ? "Preview " : "Ordered ") + at(plan.source) + " → " +
        at(plan.target) + " · opens " + opening(plan.minutes) + " if clear");
    } else if (d.minutes != null) {
      line.push("To " + at(target(d)) + " · opens " + opening(d.minutes) + " if clear");
    }
    if (d.queue) line.push("Waiting behind friendly traffic · " + d.queue*state.scenario.tick_minutes + " min");
    if (d.delay) line.push("Interrupted. Screen the road, repair it or replot.");
    if (!d.loads) line.push(loads(d.used) + " issued · " + loads(d.lost) + " lost");
    if (editing() && !draft && !message) line.push("Click a site" +
      (via ? " via " + at(via) : " · Shift-click a waypoint") + " · Esc to cancel");
    summary.textContent = line.join(" · ");
    const area = draft?.result.coverage || d.coverage;
    const nearby = area && state.units.filter(u => u.strength > 0 &&
      !["army","corps"].includes(u.kind) && area.some(p => p[0] === u.q && p[1] === u.r));
    $("depot-note").textContent = !d.loads ? "The reserve cannot be replaced." :
      (area ? "Shaded reach · " + nearby.length + " formations there now" : "Cover shortages within " + cfg.range_km + " road km")
      + " · Up to " + cfg.dispatch + " loads/h · No train credit · Guard against capture.";
    $("depot-note").title = "Cargo moves at foot pace. Packing and unloading take " +
      cfg.handling_minutes + " min each by day. Work and travel take twice as long at night. " +
      "The field depot covers local shortfalls without refilling carried stock or restoring a link. Replotting costs any partial step.";
  }
  async function choose(tile, waypointOnly=false) {
    if (!editing() || !tile) return;
    const goal = [tile.q,tile.r];
    const token = ++sequence, view = state;
    draft = null;
    message = "";
    error = false;
    if (waypointOnly) {
      via = via && at(via) === at(goal) ? null : goal;
    } else {
      const order = {type:"stage",target:goal};
      const source = $("depot-source").value;
      if (source && !view.depot.at) order.source = source.split(",").map(Number);
      if (via) order.via = via;
      message = "Tracing road…";
      refresh();
      draw();
      try {
        const result = await json("/api/preview-depot", {side:view.side,depot:order});
        if (token !== sequence || view !== state || !editing()) return;
        message = "";
        draft = {order,result};
      } catch (ex) {
        if (token !== sequence || view !== state) return;
        error = true;
        message = ex.message;
      }
    }
    refresh();
    draw();
  }
  async function suggest() {
    if (!editing() || state.depot.pending) return;
    reset();
    const token = sequence, view = state;
    message = "Checking projected shortages…";
    refresh();
    draw();
    try {
      const offer = await json("/api/depot-advice", {side:view.side});
      if (token !== sequence || state !== view || !editing()) return;
      if (!offer) {
        message = "No better site found on reported roads. You can still choose a hex.";
      } else {
        const result = await json("/api/preview-depot", {side:view.side,depot:offer.order});
        if (token !== sequence || state !== view || !editing()) return;
        draft = {order:offer.order,result};
        if (!view.depot.at) $("depot-source").value = at(result.source);
        message = offer.reason === "detour" ? "Alternate road around reported obstruction" :
          "Battle demand at projected positions · " + offer.loads_per_hour +
          " loads/h to " + offer.formations + (offer.formations === 1 ? " formation" : " formations");
      }
    } catch (ex) {
      if (token !== sequence || state !== view) return;
      message = ex.message;
      error = true;
    }
    refresh();
    draw();
  }
  function submit(clear) {
    if (!editing() || (!clear && !draft)) return;
    const packet = {side:state.side,turn:state.turn,orders:[],depot:clear ? null : draft.order};
    const result = clear ? "Depot change cancelled." : "Wagons ordered to " + at(draft.order.target) +
      ". Clear road · opens " + opening(draft.result.minutes) + ".";
    close();
    return mutate("/api/import",{packet},result);
  }
  function hint(tile) {
    const d = state.depot, enemy = state.enemy_depot;
    const here = p => p && p[0] === tile.q && p[1] === tile.r;
    const notes = [];
    if (here(d?.at)) notes.push("Field reserve · " + phase(d) + " · " + loads(d.loads) + " loads");
    if (here(enemy?.at)) notes.push(enemy.open ? "Enemy field depot" : "Enemy wagons");
    if (here((draft?.result || d?.pending)?.target)) notes.push("Proposed field depot");
    return notes;
  }
  function drawTraffic() {
    // Short bars across a road identify lingering column traffic.
    for (const row of state.road_traffic || []) {
      const a = locate(...row.start), b = locate(...row.end);
      ctx.save();
      ctx.translate((a.x+b.x)/2,(a.y+b.y)/2);
      ctx.rotate(Math.atan2(b.y-a.y,b.x-a.x));
      ctx.fillStyle = "#603c21";
      ctx.fillRect(-6,-9,12,18);
      ctx.fillStyle = "#ebcb8b";
      for (const x of [-4,1]) ctx.fillRect(x,-7,3,14);
      ctx.restore();
    }
  }
  function drawRoute() {
    if (!state.depot || !overlay()) return;
    const d = state.depot, plan = draft?.result || d.pending;
    ctx.save();
    const area = draft?.result.coverage || d.coverage || [];
    if (shown) {
      ctx.fillStyle = "#1570604d";
      ctx.strokeStyle = "#174d46aa";
      ctx.lineWidth = 1;
      for (const p of area) {
        const {x,y} = locate(...p);
        hexPath(x,y,S-2);
        ctx.fill();
        ctx.stroke();
      }
    }
    const origin = plan?.source || d.at;
    if (origin && d.loads) {
      const path = plan?.path || d.path;
      const p = locate(...origin);
      ctx.beginPath();
      ctx.moveTo(p.x,p.y);
      for (const step of path) {
        const q = locate(...step);
        ctx.lineTo(q.x,q.y);
      }
      const size = Math.max(1, .9 / camera.z);
      ctx.lineWidth = 5 * size;
      ctx.strokeStyle = "#e5dfce";
      ctx.stroke();
      ctx.setLineDash([7*size,3*size]);
      ctx.lineWidth = 3 * size;
      ctx.strokeStyle = "#283f54";
      ctx.stroke();
      ctx.setLineDash([]);
      if (path.length) {
        const end = locate(...path.at(-1));
        hexPath(end.x,end.y,S-4);
        ctx.lineWidth = 2.5 * size;
        ctx.stroke();
      }
    }
    if (via) {
      const p = locate(...via);
      ctx.strokeStyle = "#4c354b";
      ctx.lineWidth = 3;
      ctx.strokeRect(p.x-10,p.y-10,20,20);
    }
    ctx.restore();
  }
  function drawSites() {
    const d = state.depot, enemy = state.enemy_depot;
    if (!d) return;
    function mark(p,side,open) {
      const {x,y} = locate(...p);
      ctx.save();
      ctx.translate(x,y+17);
      const scale = Math.min(1.6, Math.max(1, .86 / camera.z));
      ctx.scale(scale,scale);
      ctx.fillStyle = SIDE_COL[side];
      ctx.fillRect(-9,-6,18,12);
      ctx.strokeStyle = "#eceff4";
      ctx.lineWidth = 1;
      ctx.strokeRect(-9,-6,18,12);
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.font = "bold 11px monospace";
      ctx.fillStyle = "#fff";
      ctx.fillText(open ? "F" : "W",0,1);
      ctx.restore();
    }
    if (d.at && d.loads) mark(d.at,state.side,d.phase === "open");
    if (enemy) mark(enemy.at,state.side === "blue" ? "red" : "blue",enemy.open);
  }
  function escape() {
    if (!shown) return false;
    if (draft || via || message) { reset(); refresh(); draw(); }
    else close();
    return true;
  }
  function bind() {
    $("wagons").onclick = show;
    $("depot-close").onclick = close;
    $("depot-suggest").onclick = suggest;
    $("depot-send").onclick = () => submit(false);
    $("depot-clear").onclick = () => submit(true);
    $("depot-source").onchange = () => {
      if (draft) return choose(tiles.get(at(draft.order.target)));
      sequence++;
      message = "";
      refresh();
    };
    $("depot-locate").onclick = () => {
      const origin = state.depot.at || draft?.result.source || state.depot.pending?.source;
      if (!origin) return;
      const p = locate(...origin);
      camera.x = canvas.clientWidth / 2 - p.x * camera.z;
      camera.y = canvas.clientHeight / 2 - p.y * camera.z;
      draw();
    };
  }
  return {bind,refresh,plotting:editing,close,escape,choose,drawTraffic,drawRoute,drawSites,overlay,hint};
})();
