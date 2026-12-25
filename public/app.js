const pages = ["Overview", "Transactions", "Alerts", "Analytics", "Simulator"],
  interval = 1100;
let query = "",
  level = "All";
const band = (s) =>
  s >= 80 ? "Critical" : s >= 60 ? "High" : s >= 30 ? "Medium" : "Low";
function inspect(id) {
  let t = data.events.find((x) => x.id === id),
    history = data.events.filter((x) => x.customer === t.customer);
  modal(
    `<h2>${id} · ${money(t.amount)}</h2><p>${new Date(t.ts * 1000).toLocaleString()} · ${t.kind} · ${t.device} · ${t.region}</p><h2>${t.score}/100 · ${{ Critical: "Simulated decline", High: "Manual review", Medium: "Monitor", Low: "Approve" }[band(t.score)]}</h2><p>${t.reasons}</p><div class="row"><button onclick="api('replay',{id:'${id}'})">Replay event</button>${t.score >= 60 && !t.resolved ? `<button class="primary" onclick="$('#panel').close();api('resolve',{id:'${id}'})">Resolve alert</button>` : ""}</div><br><h2>${t.customer} · Recent history</h2>${table(
      "Merchant|Region|Amount|Score",
      history
        .slice(0, 8)
        .map((x) => [x.merchant, x.region, money(x.amount), x.score]),
    )}`,
  );
}
function render() {
  let { events: e, cfg: c } = data,
    a = e
      .filter((t) => t.score >= 60 && !t.resolved)
      .sort((x, y) => y.score - x.score),
    f = e.filter((t) => t.score >= 60),
    tp = f.filter((t) => t.label).length,
    b = e.filter((t) => t.label),
    recent = e.slice(0, 45).reverse();
  $("#action").textContent = c.running
    ? "Pause simulation"
    : "Start simulation";
  let view = page === "Alerts" ? a : e;
  let list = () =>
    table(
      "Transaction|Customer|Merchant|Amount|Risk|Status",
      view
        .filter(
          (t) =>
            Object.values(t)
              .join(" ")
              .toLowerCase()
              .includes(query.toLowerCase()) &&
            (level === "All" || band(t.score) === level),
        )
        .slice(0, page === "Overview" ? 8 : 500)
        .map((t) => [
          `<button onclick="inspect('${t.id}')">${t.id}</button>`,
          t.customer,
          t.merchant,
          money(t.amount),
          `<span class="pill ${t.score >= 60 ? "warn" : ""}">${t.score} · ${band(t.score)}</span>`,
          t.resolved ? "Resolved" : t.score >= 60 ? "Open" : "Scored",
        ]),
    );
  let summary =
    stats({
      "Latest events": e.length,
      "Open alerts": a.length,
      "Flagged volume": money(f.reduce((s, t) => s + t.amount, 0)),
      Stream: c.running ? "Live" : "Paused",
    }) +
    `<section><h2>Risk score · last 45 decisions</h2>${chart(
      recent.map((t) => t.score),
      recent.map((t) => t.id),
    )}</section>`;
  $("#content").innerHTML =
    page === "Simulator"
      ? `<section><h2>Detection settings</h2><p>Changes affect future events. Scores of 60 or higher create alerts.</p><form class="row"><label>Events per tick<input required type="number" min="1" max="10" name="rate" value="${c.rate}"></label><label>Amount threshold ($)<input required type="number" min="1" max="100000" name="limit" value="${c.limit_usd}"></label><button>Save settings</button></form></section>`
      : page === "Analytics"
        ? summary +
          stats({
            "True positives": tp,
            "False positives": f.length - tp,
            Precision: ((100 * tp) / (f.length || 1)).toFixed(1) + "%",
            Recall: ((100 * tp) / (b.length || 1)).toFixed(1) + "%",
          }) +
          "<p>Combined rules and model at 60 points, compared with synthetic labels in the latest 500 events.</p>"
        : (page === "Overview" ? summary : "") +
          `<section><h2>${page === "Alerts" ? "Prioritized alerts" : "Transaction feed"}</h2><div class="row"><input placeholder="Search events" aria-label="Search events" value="${esc(query)}"><select aria-label="Risk level">${["All", "Low", "Medium", "High", "Critical"].map((x) => `<option ${x === level ? "selected" : ""}>${x}</option>`).join("")}</select></div><div id="list">${list()}</div></section>`;
  if ($("#list")) {
    $("#content input").oninput = (x) => {
      query = x.target.value;
      $("#list").innerHTML = list();
    };
    $("select").onchange = (x) => {
      level = x.target.value;
      $("#list").innerHTML = list();
    };
  }
  if ($("form"))
    $("form").onsubmit = (x) => {
      x.preventDefault();
      api("settings", Object.fromEntries(new FormData(x.target))).then(
        (ok) => ok && toast("Settings saved"),
      );
    };
}
