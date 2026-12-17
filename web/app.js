"use strict";
const $ = id => document.getElementById(id);
const paths = {
    pulse: "M2 12h5l3-8 4 16 3-8h5", chart: "M4 20V10m7 10V4m7 16v-7",
    download: "M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4", plus: "M12 5v14M5 12h14",
    search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6",
    close: "M6 6l12 12M18 6 6 18", right: "m9 6 6 6-6 6", left: "m15 6-6 6 6 6",
    check: "M4 12l5 5L20 6", shield: "m12 2 8 3v6q0 7-8 11-8-4-8-11V5Zm0 5v5m0 4h.01",
    device: "M3 4h18v13H3Zm5 17h8m-4-4v4", clock: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM12 6v6l4 2",
    globe: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM2 12h20M12 2q-9 10 0 20 9-10 0-20Z",
    done: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM7.5 12l3 3 6-6",
    key: "M11 13a5 5 0 1 1-2-2L18 2h4v4h-3v3h-3l-5 5Z",
    reopen: "M4 11a8 8 0 1 1 2 7M4 5v6h6"
};
const icon = name => '<i aria-hidden="true"><svg viewBox="0 0 24 24"><path d="' + paths[name] + '"/></svg></i>';
document.querySelectorAll("[data-icon]").forEach(el => el.outerHTML = icon(el.dataset.icon));
const pad = n => String(n).padStart(2, "0");
const pct = n => (100 * n).toFixed(1) + "%";
const fmt = n => Number(n.toFixed(2)).toString();
const stamp = e => e.at.slice(8, 10) + " Dec";
const colors = [["#ebe7ff", "#6045ad"], ["#d9f4f0", "#087567"], ["#e0eeff", "#2664a8"], ["#fce7dd", "#a54f20"], ["#f5e2f1", "#a32b83"]];
const offline = !!window.VIGIL_DATA;
const pageSize = 7;
let report, options, users, data, selected, page = 0, filter = "flagged", timer, busy = false;
const offlineHistory = {};
const stateNames = { open: "Open", confirmed: "Confirmed", dismissed: "Dismissed" };

async function request(path, body) {
    const response = await fetch("/api/" + path, body === undefined ? {} : {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
    });
    const json = await response.json();
    if (!response.ok)
        throw new Error(json.error || "Request failed");
    return json;
}

function toast(text) {
    clearTimeout(timer);
    $("toast").textContent = text;
    $("toast").hidden = false;
    timer = setTimeout(() => $("toast").hidden = true, 3600);
}

function avatar(user) {
    const [bg, fg] = colors[(Number(user.user.slice(1)) - 1) % colors.length];
    return '<span class="avatar" style="background:' + bg + ';color:' + fg + '">' + user.name.split(" ").map(x => x[0]).join("") + '</span>';
}

function riskClass(e) { return !e.flagged ? "" : e.score >= 75 ? "critical" : "elevated"; }

function tag(text, cls = "") { return '<span class="tag ' + cls + '"><b class="dot"></b>' + text + '</span>'; }

function metric(label, value, note, img) {
    return '<div class="metric"><div class="metric-label">' + icon(img) + label + '</div><strong>' + value + '</strong><small>' + note + '</small></div>';
}

function summary() {
    const flagged = data.filter(e => e.flagged).length;
    const reviewed = data.filter(e => e.status !== "open").length;
    const bins = Array.from({ length: 42 }, () => [0, 0]);
    for (const e of data) {
        const i = (Number(e.at.slice(8, 10)) - 10) * 6 + Math.floor(Number(e.at.slice(11, 13)) / 4);
        bins[i][0]++;
        if (e.flagged)
            bins[i][1]++;
    }
    const peak = Math.max(...bins.map(x => x[0]));
    let bars = "", ticks = "";
    for (let day = 0; day < 7; day++) {
        ticks += '<span>' + (10 + day) + ' Dec</span>';
        bars += "<div>";
        for (let k = 0; k < 6; k++) {
            const [count, flags] = bins[day * 6 + k];
            const title = (10 + day) + " Dec, " + pad(k * 4) + ":00 UTC · " + count + " events · " + flags + " flagged";
            bars += '<span title="' + title + '" style="height:' + 100 * count / peak + '%"><em style="height:' + 100 * flags / Math.max(count, 1) + '%"></em></span>';
        }
        bars += "</div>";
    }
    $("summary").innerHTML = metric("Total sign-ins", data.length.toLocaleString("en-US"), Object.keys(users).length + " accounts", "pulse") +
        metric("Flagged", flagged, pct(flagged / data.length) + " of sign-ins", "shield") +
        metric("Reviewed", reviewed, data.filter(e => e.flagged && e.status === "open").length + " flags pending", "done") +
        '<div class="volume"><div class="line"><strong>Sign-in volume</strong><div class="legend"><b></b>Unflagged <b></b>Flagged</div></div><div class="bars" aria-label="Sign-ins by four-hour interval">' + bars + '</div><div class="ticks">' + ticks + '</div></div>';
}

function filtered(mode = filter) {
    const q = $("search").value.toLowerCase().trim();
    const exactId = /^ev-\d+$/.test(q);
    return data.filter(e => (mode === "all" || (mode === "flagged" ? e.flagged && e.status === "open" : e.status !== "open"))
        && (exactId ? q === "ev-" + e.id :
            [users[e.user].name, e.device, e.country, e.user, "EV-" + e.id, e.status].join(" ").toLowerCase().includes(q)));
}

function renderQueue() {
    const matches = filtered();
    const total = matches.length;
    const maxPage = Math.max(0, Math.ceil(total / pageSize) - 1);
    page = Math.min(maxPage, Math.max(0, page));
    const shown = matches.slice(page * pageSize, (page + 1) * pageSize);
    if (!shown.some(e => e.id === selected))
        selected = shown[0]?.id;
    $("filters").innerHTML = [["flagged", "Flagged"], ["all", "All events"], ["reviewed", "Reviewed"]].map(([k, l]) => '<button data-filter="' + k + '" class="' + (k === filter ? "active" : "") + '" aria-pressed="' + (k === filter) + '">' + l + ' <span>' + filtered(k).length + '</span></button>').join("");
    $("rows").innerHTML = shown.map(e => {
        const u = users[e.user];
        return '<tr data-id="' + e.id + '" class="' + (selected === e.id ? "selected" : "") + '"><td><div class="person">' + avatar(u) +
            '<div><button aria-label="View ' + u.name + ', event ' + e.id + '">' + u.name + '</button><small>' + e.device + (e.source === "simulation" ? " · Simulated" : e.status === "open" ? "" : " · " + stateNames[e.status]) + '</small></div></div></td>' +
            '<td class="location">' + e.country + '</td><td>' + tag(fmt(e.score), riskClass(e)) + '</td><td>' + e.at.slice(11, 16) + '<small>' + stamp(e) + '</small></td><td>' + icon("right") + '</td></tr>';
    }).join("") || '<tr><td colspan="5" class="empty">No matching sign-ins. Try a different filter.</td></tr>';
    $("pager").innerHTML = '<span>' + (total ? page * pageSize + 1 : 0) + '–' + (page * pageSize + shown.length) + ' of ' + total + ' events</span><div><button class="icon" aria-label="Previous page" data-step="-1" ' + (page === 0 ? "disabled" : "") + '>' + icon("left") + '</button><button class="icon" aria-label="Next page" data-step="1" ' + (page === maxPage ? "disabled" : "") + '>' + icon("right") + '</button></div>';
    $("export").disabled = !total;
    detail();
}

function signalValues(e) {
    const u = users[e.user], delta = Math.abs(u.hour - Number(e.at.slice(11, 13)));
    return [+(u.usual !== e.device), +(u.home !== e.country), +(Math.min(delta, 24 - delta) >= 6), Math.min(e.failures, 6) / 6];
}

async function detail() {
    const e = data.find(x => x.id === selected);
    if (!e) {
        $("detail").innerHTML = '<div class="empty">Select an event to inspect its risk score.</div>';
        return;
    }
    const u = users[e.user], values = signalValues(e), open = e.status === "open";
    const icons = ["device", "globe", "clock", "key"];
    const notes = [e.device + " instead of " + u.usual, e.country + " instead of " + u.home,
        e.at.slice(11, 16) + " UTC · usual hour " + pad(u.hour) + ":00", e.failures + " in the previous 15 minutes"];
    const signals = values.map((v, i) => v ? '<div class="signal">' + icon(icons[i]) + '<div><strong>' + report.features[i] + '</strong><p>' + notes[i] + '</p></div><b title="Contribution in log-odds">+' + (v * report.weights[i + 1]).toFixed(2) + '</b></div>' : "").join("");
    const status = open ? tag(e.flagged ? "Flagged" : "Routine", riskClass(e)) : tag(stateNames[e.status], "neutral");
    const review = open ? '<button data-action="dismissed">' + icon("close") + 'Dismiss</button><button class="primary" data-action="confirmed">' + icon("check") + 'Confirm risk</button>' : '<button data-action="open">' + icon("reopen") + 'Reopen review</button>';
    $("detail").innerHTML = '<div class="line"><h2>Event details</h2><span class="eventid">EV-' + e.id + '</span></div><div class="person">' + avatar(u) + '<div><strong>' + u.name + '</strong><small>' + stamp(e) + ' · ' + e.at.slice(11, 16) + ' UTC</small></div>' + status + '</div>' +
        '<div class="risk"><div class="line"><b>Risk score</b><div><strong>' + fmt(e.score) + '</strong><small>/ 100</small></div></div><div class="track"><div class="' + (e.flagged ? (e.score >= 75 ? "high" : "medium") : "") + '" style="width:' + e.score + '%"></div><b style="left:' + report.threshold + '%"></b></div><p>' + (e.flagged ? "Above or at" : "Below") + ' the ' + report.threshold + '-point alert threshold</p></div>' +
        '<h3>Risk factors</h3>' + (signals || '<p>No unusual signals relative to this profile.</p>') +
        '<details><summary>How this score works</summary><p>' + e.device + ' · ' + e.country + ' · ' + e.failures + ' prior failures. The numbers above add to a base of ' + report.weights[0].toFixed(2) + ' in log-odds. A sigmoid turns the sum into a 0–100 score. The model only learned synthetic patterns.</p><p><a href="#model">Explore the model report →</a></p></details>' +
        (e.version ? '<details><summary>Review history (' + e.version + ')</summary><div id="history"></div></details>' : "") +
        '<div id="review">' + review + '</div>';
    if (e.version) {
        const target = $("history");
        try {
            const history = offline ? offlineHistory[e.id] : (await request("events/" + e.id)).history;
            target.innerHTML = history.map(h => '<p>' + stateNames[h.status] + ' · ' + h.at.slice(0, 19).replace("T", " ") + ' UTC</p>').join("");
        }
        catch {
            target.textContent = "Could not load history.";
        }
    }
}

async function review(status) {
    if (busy)
        return;
    const e = data.find(x => x.id === selected);
    if (!e)
        return;
    busy = true;
    try {
        if (offline) {
            e.status = status;
            e.version++;
            (offlineHistory[e.id] ||= []).push({ status, at: new Date().toISOString() });
        }
        else
            Object.assign(e, await request("events/" + e.id + "/review", { status, version: e.version }));
        toast("EV-" + e.id + " · " + stateNames[status] + (status === "open" ? " again" : ""));
        summary();
        renderQueue();
    }
    catch (err) {
        toast(err.message);
        if (!offline) {
            data = await request("events");
            summary();
            renderQueue();
        }
    }
    finally {
        busy = false;
    }
}

function syncUser() {
    const u = users[$("user").value];
    $("country").value = u.home;
    $("device").value = u.usual;
    $("hour").value = u.hour;
    $("failures").value = 0;
    $("usual").textContent = "Usual pattern · " + u.home + " / " + u.usual + " / " + pad(u.hour) + ":00 UTC";
}

function option(v, label = v) { return '<option value="' + v + '">' + label + '</option>'; }

function initForm() {
    $("user").innerHTML = options.users.map(u => option(u.user, u.name)).join("");
    $("country").innerHTML = options.countries.map(x => option(x)).join("");
    $("device").innerHTML = options.devices.map(x => option(x)).join("");
    $("hour").innerHTML = Array.from({ length: 24 }, (_, i) => option(i, pad(i) + ":00")).join("");
    $("user").onchange = syncUser;
    $("simulate").onclick = () => { syncUser(); $("formError").textContent = ""; $("dialog").showModal(); };
    $("close").onclick = () => $("dialog").close();
    $("unusual").onclick = () => {
        const u = users[$("user").value];
        $("country").value = options.countries.find(x => x !== u.home);
        $("device").value = options.devices.find(x => x !== u.usual);
        $("hour").value = (u.hour + 10) % 24;
        $("failures").value = 4;
    };
    $("form").onsubmit = async (ev) => {
        ev.preventDefault();
        if (busy)
            return;
        busy = true;
        try {
            const fields = Object.fromEntries(new FormData(ev.target));
            fields.hour = Number(fields.hour);
            fields.failures = Number(fields.failures);
            let row;
            if (offline) {
                row = { ...fields, id: data[0].id + 1, source: "simulation", status: "open", version: 0, at: "2026-12-16T" + pad(fields.hour) + ":00:00+00:00" };
                const z = signalValues(row).reduce((sum, v, i) => sum + v * report.weights[i + 1], report.weights[0]);
                row.score = Number((100 / (1 + Math.exp(-z))).toFixed(2));
                row.flagged = row.score >= report.threshold;
            }
            else
                row = await request("events", fields);
            data.unshift(row);
            selected = row.id;
            page = 0;
            filter = row.flagged ? "flagged" : "all";
            $("dialog").close();
            $("search").value = "";
            summary();
            renderQueue();
            toast("Simulation scored " + fmt(row.score) + " / 100");
            focusDetail();
        }
        catch (error) {
            $("formError").textContent = error.message;
        }
        finally {
            busy = false;
        }
    };
}

function focusDetail() {
    if (window.innerWidth <= 850) {
        $("detail").focus();
        $("detail").scrollIntoView({block: "start"});
    }
}

function exportCSV() {
    const lines = [["id", "account", "time_utc", "country", "device", "failures", "score", "flagged", "status", "source"]];
    for (const e of filtered())
        lines.push([e.id, users[e.user].name, e.at, e.country, e.device, e.failures, e.score, e.flagged, e.status, e.source]);
    const csv = lines.map(row => row.map(c => '"' + String(c).replaceAll('"', '""') + '"').join(",")).join("\r\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "vigil-" + filter + ".csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function reportPage() {
    const { threshold, sizes, weights, features } = report;
    const strength = Math.max(...weights.slice(1).map(Math.abs));
    $("modelBody").innerHTML = '<div class="report-grid"><article class="card"><h2>Threshold explorer</h2><p>Try a different cutoff on the ' + sizes[2] + ' held-out sign-ins. The queue still uses ' + threshold + '. Review decisions and simulations never change this test set.</p>' +
        '<h3 class="line"><label for="cut">Alert threshold &nbsp; <output id="cutValue"></output></label><button id="reset" class="textlink">Reset to ' + threshold + '</button></h3><input type="range" min="1" max="99" id="cut" value="' + threshold + '"><div id="scores" aria-live="polite"></div></article>' +
        '<article class="card"><h2>How the model learns</h2><p>We simulate 48 fictional accounts with a typical device, country and active hour. Ordinary sign-ins can look unusual, and anomalies can look routine.</p><div class="split">' + ["Training", "Validation", "Test"].map((n, i) => '<span>' + n + '<strong>' + sizes[i] + '</strong>' + (i === 0 ? '5 Nov – 2 Dec' : i === 1 ? '3–9 Dec' : '10–16 Dec') + '</span>').join("") +
        '</div><p>Training fits the weights. Validation selects the cutoff with the highest F1 score. Test results measure performance on the final week.</p><h3>Learned weights</h3>' +
        features.map((f, i) => '<div class="coef"><span class="line">' + f + '<b>' + weights[i + 1].toFixed(2) + '</b></span><div><em style="width:' + Math.abs(weights[i + 1]) / strength * 100 + '%"></em></div></div>').join("") +
        '<p>Each weight adds to the base log-odds of ' + weights[0].toFixed(2) + '. Failures are divided by six and capped at one. An unusual hour is six or more hours from the usual hour, accounting for midnight.</p></article></div>';
    $("cut").oninput = updateReport;
    $("reset").onclick = () => { $("cut").value = threshold; updateReport(); };
    updateReport();
}

function updateReport() {
    const t = Number($("cut").value), m = report.curve[t - 1], b = report.baseline;
    $("cutValue").textContent = t + " / 100";
    const stat = (num, name) => '<div><strong>' + pct(num) + '</strong><span>' + name + '</span></div>';
    const cell = (num, name, warn = false) => '<div class="' + (warn ? "warn" : "") + '"><strong>' + num + '</strong>' + name + '</div>';
    $("scores").innerHTML = '<div class="statrow">' + stat(m.precision, "Precision") + stat(m.recall, "Recall") + stat(m.f1, "F1 score") + '</div>' +
        '<div class="matrix">' + cell(m.tp, "Anomalies caught") + cell(m.fp, "False alarms", true) + cell(m.fn, "Anomalies missed", true) + cell(m.tn, "Correctly cleared") + '</div>' +
        '<p>At this cutoff, ' + (m.tp + m.fp) + ' events need review. The model catches ' + m.tp + ' of ' + (m.tp + m.fn) + ' anomalies.</p><h3>Simple rule comparison</h3><p>Flagging every sign-in with at least three prior failures catches ' + b.tp + ' anomalies and raises ' + b.fp + ' false alarms (F1 ' + pct(b.f1) + '). These results apply only to this synthetic dataset.</p>';
}

function route() {
    const model = location.hash === "#model";
    $("activity").hidden = model;
    $("model").hidden = !model;
    $("navA").classList.toggle("active", !model);
    $("navM").classList.toggle("active", model);
    document.title = "Vigil · " + (model ? "Model report" : "Sign-in activity");
    window.scrollTo(0, 0);
}

async function start() {
    if (offline) {
        ({ report, options, events: data } = window.VIGIL_DATA);
        $("mode").innerHTML = "<b></b>Offline demo";
        $("storage").textContent = "Session only · Reload to reset";
    }
    else {
        [report, options, data] = await Promise.all(["report", "options", "events"].map(x => request(x)));
        $("storage").textContent = "Saved locally in SQLite";
    }
    users = Object.fromEntries(options.users.map(u => [u.user, u]));
    $("filters").onclick = e => {
        const b = e.target.closest("[data-filter]");
        if (!b)
            return;
        filter = b.dataset.filter;
        page = 0;
        selected = null;
        renderQueue();
    };
    $("pager").onclick = e => {
        const b = e.target.closest("[data-step]");
        if (!b)
            return;
        page += Number(b.dataset.step);
        renderQueue();
    };
    $("rows").onclick = e => {
        const row = e.target.closest("[data-id]");
        if (!row)
            return;
        selected = Number(row.dataset.id);
        $("rows").querySelectorAll("tr").forEach(r => r.classList.toggle("selected", r === row));
        detail();
        focusDetail();
    };
    $("detail").onclick = e => { const b = e.target.closest("[data-action]"); if (b)
        review(b.dataset.action); };
    $("search").oninput = () => { page = 0; renderQueue(); };
    $("export").onclick = exportCSV;
    initForm();
    summary();
    renderQueue();
    reportPage();
    $("load").hidden = true;
    window.addEventListener("hashchange", route);
    route();
}
start().catch(err => { $("load").textContent = "Unable to load Vigil. " + err.message + " Start python3 app.py or use the standalone demo."; });
