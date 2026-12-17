// Optional Node tests for the exported HTML. These exercise logic, not browser layout.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const html = fs.readFileSync(process.env.VIGIL_DEMO || "Vigil.html", "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const elements = {};
function element(id) {
    if (!elements[id]) elements[id] = {
        value: "", innerHTML: "", classList: { toggle() {} }, focus() {},
        showModal() {}, close() {}, click() {}, querySelectorAll() { return []; }
    };
    return elements[id];
}
const env = vm.createContext({
    window: { scrollTo() {}, addEventListener() {}, innerWidth: 1280 },
    document: { getElementById: element, querySelectorAll: () => [], createElement: () => element("link") },
    location: { hash: "" }, clearTimeout() {}, setTimeout() {},
    FormData: class { *[Symbol.iterator]() {
        for (const key of ["user", "country", "device", "hour", "failures"]) yield [key, element(key).value];
    }},
    URL: {createObjectURL(blob) { env.csv = blob; return ""; }}, Blob
});
function run(code) { return vm.runInContext(code, env); }
run(scripts[0]);
element("cut").value = env.window.VIGIL_DATA.report.threshold;
element("user").value = "u01";
run(scripts[1]);

test("offline bundle has no external assets and populates the queue", () => {
    assert.equal(scripts.length, 2);
    assert.doesNotMatch(html, /(?:src|href)="(?:https?:|\/)/);
    assert.equal(element("load").hidden, true);
    assert.equal(run("filtered().length"), 59);
    assert.equal(run("data.length"), 786);
    assert.match(element("detail").innerHTML, /Event details/);
});
test("JavaScript reproduces every Python score to two decimals", () => {
    assert.equal(run(`data.filter(e => {
        const z=signalValues(e).reduce((s,x,i) => s + x*report.weights[i+1], report.weights[0]);
        return Number((100/(1+Math.exp(-z))).toFixed(2)) !== e.score;
    }).length`), 0);
});
test("search, no matches, CSV and reset", async () => {
    element("search").value="no match";
    element("search").oninput();
    assert.match(element("rows").innerHTML,/No matching/);
    element("search").value="EV-10";
    element("search").oninput();
    assert.equal(run('filtered("all").length'),1);
    element("search").value="Anika";
    element("search").oninput();
    element("export").onclick();
    const csv = await env.csv.text();
    assert.match(csv, /Anika Rao/);
    assert.equal(csv.split("\r\n").length,run("filtered().length")+1);
    element("search").value="";
    element("search").oninput();
});
test("simulate, confirm, reopen and compare a routine sign-in", async () => {
    const submit = () => element("form").onsubmit({preventDefault(){},target:{}});
    element("simulate").onclick();
    element("unusual").onclick();
    await submit();
    assert.equal(run("data[0].flagged"),true);
    assert.equal(run("data[0].id"),787);
    await run('review("confirmed")');
    assert.equal(run('filtered("reviewed").length'),1);
    run('filter="reviewed";renderQueue()');
    await run('review("open")');
    assert.equal(run("offlineHistory[787].length"),2);
    element("simulate").onclick();
    await submit();
    assert.equal(run("data[0].flagged"),false);
});
test("threshold preview leaves model cutoff and queue unchanged", () => {
    const before=run("filtered('flagged').length");
    element("cut").value=90;
    element("cut").oninput();
    assert.match(element("scores").innerHTML,/At this cutoff/);
    assert.equal(run("report.threshold"),22);
    assert.equal(run("filtered('flagged').length"),before);
});
