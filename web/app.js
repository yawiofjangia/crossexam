const claimEl = document.getElementById("claim");
const runBtn = document.getElementById("run");
const statusEl = document.getElementById("status");
const fixtureBox = document.getElementById("fixture-buttons");
const docketEl = document.getElementById("docket");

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

function renderCards(side, cards) {
  const list = document.getElementById(`${side}-list`);
  const meta = document.getElementById(`${side}-meta`);
  list.innerHTML = "";
  meta.textContent = cards.length ? `${cards.length} evidence cards` : "No cards yet";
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
  renderCards("pro", (d.sides && d.sides.pro) || []);
  renderCards("con", (d.sides && d.sides.con) || []);

  const terminal = ["ready", "degraded", "failed"].includes(d.status);
  if (!terminal && d.status) {
    statusEl.textContent = `Status: ${d.status} · stage ${d.diagnostics?.stage || "…"}`;
    docketEl.hidden = true;
    return;
  }

  docketEl.hidden = false;
  const band = d.confidence?.band || "low";
  const rationale = d.confidence?.rationale || "";
  document.getElementById("confidence").textContent = `Confidence: ${band} — ${rationale}`;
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
    li.textContent = `${a.source_id}: ${a.status} hits=${a.hits} (${a.elapsed_ms} ms) ${a.detail || ""}`;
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
  document.getElementById("pro-meta").textContent = "Gathering…";
  document.getElementById("con-meta").textContent = "Gathering…";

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
      statusEl.textContent = data.detail || "Request failed";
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

runBtn.addEventListener("click", () => {
  activeFixture = null;
  startDocket();
});

loadFixtures();
