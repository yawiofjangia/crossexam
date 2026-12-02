const DEMO_CLAIM = "mRNA vaccines reduce hospitalization from COVID-19";

const claimEl = document.getElementById("claim");
const runBtn = document.getElementById("run");
const prefillBtn = document.getElementById("prefill");
const statusEl = document.getElementById("status");
const fixtureBox = document.getElementById("fixture-buttons");
const docketEl = document.getElementById("docket");
const proProgress = document.getElementById("pro-progress");
const conProgress = document.getElementById("con-progress");

let activeFixture = null;
let pollTimer = null;

async function loadFixtures() {
  try {
    const res = await fetch("/api/fixtures");
    const data = await res.json();
    fixtureBox.innerHTML = "";
    for (const f of data.fixtures || []) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = f.label || f.id;
      btn.title = f.claim;
      btn.addEventListener("click", () => {
        claimEl.value = f.claim;
        activeFixture = f.id;
        startDocket();
      });
      fixtureBox.appendChild(btn);
    }
  } catch (err) {
    statusEl.textContent = "Could not load fixture claims.";
  }
}

function setRailProgress(side, { gathering, cards, terminal }) {
  const bar = side === "pro" ? proProgress : conProgress;
  const meta = document.getElementById(`${side}-meta`);
  bar.classList.remove("is-gathering", "is-done", "is-idle");
  if (terminal) {
    bar.classList.add("is-done");
    bar.style.width = "100%";
    meta.textContent = cards.length ? `${cards.length} evidence cards` : "No cards";
  } else if (gathering) {
    bar.classList.add("is-gathering");
    bar.style.width = cards.length ? `${Math.min(90, 25 + cards.length * 12)}%` : "35%";
    meta.textContent = cards.length
      ? `Gathering… ${cards.length} so far`
      : "Gathering…";
  } else {
    bar.classList.add("is-idle");
    bar.style.width = "0%";
    meta.textContent = "Waiting";
  }
}

function renderCards(side, cards) {
  const list = document.getElementById(`${side}-list`);
  list.innerHTML = "";
  for (const card of cards) {
    const li = document.createElement("li");
    li.innerHTML = `
      <p class="card-summary"></p>
      <p class="card-snippet"></p>
      <a class="card-cite" target="_blank" rel="noopener"></a>
    `;
    li.querySelector(".card-summary").textContent = card.summary;
    li.querySelector(".card-snippet").textContent = card.snippet;
    const a = li.querySelector(".card-cite");
    a.href = card.url;
    a.textContent = `${card.source} · score ${Number(card.score).toFixed(2)}`;
    list.appendChild(li);
  }
}

function renderDocket(d) {
  const pro = (d.sides && d.sides.pro) || [];
  const con = (d.sides && d.sides.con) || [];
  renderCards("pro", pro);
  renderCards("con", con);

  const terminal = ["ready", "degraded", "failed"].includes(d.status);
  const gathering = !terminal && ["queued", "gathering", "scoring", "synthesizing", "auditing"].includes(d.status);

  setRailProgress("pro", { gathering, cards: pro, terminal });
  setRailProgress("con", { gathering, cards: con, terminal });

  if (!terminal && d.status) {
    statusEl.textContent = `Status: ${d.status} · stage ${d.diagnostics?.stage || "…"}`;
    docketEl.hidden = true;
    return;
  }

  docketEl.hidden = false;
  const band = d.confidence?.band || "low";
  const rationale = d.confidence?.rationale || "";
  const confEl = document.getElementById("confidence");
  confEl.textContent = `Confidence: ${band} — ${rationale}`;
  confEl.dataset.band = band;

  document.getElementById("synth-mode").textContent = `Synthesis: ${d.synthesis_mode}`;
  document.getElementById("diversity").textContent = `Source diversity: ${d.source_diversity ?? 0}`;
  document.getElementById("overlap").textContent = `Both-sides overlap: ${d.both_sides_overlap ?? 0}`;

  const cList = document.getElementById("contradictions");
  cList.innerHTML = "";
  for (const c of d.contradictions || []) {
    const li = document.createElement("li");
    li.textContent = c.note;
    cList.appendChild(li);
  }
  if (!(d.contradictions || []).length) {
    cList.innerHTML = "<li>None flagged</li>";
  }

  const gList = document.getElementById("gaps");
  gList.innerHTML = "";
  for (const g of d.gaps || []) {
    const li = document.createElement("li");
    li.textContent = g;
    gList.appendChild(li);
  }
  if (!(d.gaps || []).length) {
    gList.innerHTML = "<li>No major gaps recorded</li>";
  }

  const diag = document.getElementById("diag-list");
  diag.innerHTML = "";
  for (const a of d.diagnostics?.adapters || []) {
    const li = document.createElement("li");
    const reason = a.detail ? ` — ${a.detail}` : "";
    li.textContent = `${a.source_id}: ${a.status} hits=${a.hits} (${a.elapsed_ms} ms)${reason}`;
    diag.appendChild(li);
  }

  const md = document.getElementById("export-md");
  md.href = `/api/dockets/${d.id}/markdown`;
  const blob = new Blob([JSON.stringify(d, null, 2)], { type: "application/json" });
  const json = document.getElementById("export-json");
  json.href = URL.createObjectURL(blob);
  json.download = `${d.id}.json`;

  if (d.status === "failed") {
    statusEl.textContent = d.message || "Docket failed.";
  } else {
    statusEl.textContent = d.message || `Docket ${d.status}.`;
  }
}

async function poll(docketId) {
  clearInterval(pollTimer);
  const tick = async () => {
    const res = await fetch(`/api/dockets/${docketId}`);
    if (!res.ok) {
      statusEl.textContent = "Docket not found.";
      clearInterval(pollTimer);
      runBtn.disabled = false;
      return;
    }
    const d = await res.json();
    renderDocket(d);
    if (["ready", "degraded", "failed"].includes(d.status)) {
      clearInterval(pollTimer);
      runBtn.disabled = false;
    }
  };
  await tick();
  pollTimer = setInterval(tick, 800);
}

async function startDocket() {
  const claim = claimEl.value.trim();
  if (claim.length < 8) {
    statusEl.textContent = "Enter a fuller claim (at least 8 characters).";
    return;
  }
  runBtn.disabled = true;
  statusEl.textContent = "Queued…";
  docketEl.hidden = true;
  document.getElementById("pro-list").innerHTML = "";
  document.getElementById("con-list").innerHTML = "";
  setRailProgress("pro", { gathering: true, cards: [], terminal: false });
  setRailProgress("con", { gathering: true, cards: [], terminal: false });

  const body = { claim };
  if (activeFixture) body.fixture = activeFixture;

  try {
    const res = await fetch("/api/dockets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) {
      statusEl.textContent = data.message || data.detail || "Request failed";
      runBtn.disabled = false;
      return;
    }
    activeFixture = null;
    await poll(data.docketId);
  } catch (err) {
    statusEl.textContent = String(err);
    runBtn.disabled = false;
  }
}

prefillBtn.addEventListener("click", () => {
  claimEl.value = DEMO_CLAIM;
  activeFixture = null;
  claimEl.focus();
  statusEl.textContent = "Demo claim prefilled — press Build docket when ready.";
});

runBtn.addEventListener("click", () => {
  activeFixture = null;
  startDocket();
});

loadFixtures();
