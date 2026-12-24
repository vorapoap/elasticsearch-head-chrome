// Unit tests for the plain functions in elasticsearch-head/health.js.
//   node tests/test_health.js
const assert = require("assert");
const path = require("path");
const H = require(path.join(__dirname, "..", "elasticsearch-head", "health.js"));

const GB = 1024 ** 3;
let count = 0, failed = 0;
function test(name, fn) {
    count++;
    try { fn(); console.log("ok   " + name); }
    catch (e) { failed++; console.log("FAIL " + name + ": " + e.message); }
}
const node = (o) => Object.assign({ name: "a", timestamp: 1000, jvm: { uptime_in_millis: 5000 }, thread_pool: {}, breakers: {}, indices: { indexing: { index_total: 0, index_time_in_millis: 0 }, search: { query_total: 0, query_time_in_millis: 0 } } }, o);
const counted = (ops, ms, extra) => node(Object.assign({ indices: { indexing: { index_total: ops, index_time_in_millis: ms }, search: { query_total: 0, query_time_in_millis: 0 } } }, extra));

test("sizes", () => {
    assert.strictEqual(H.parseBytes("200GB"), 200 * GB);
    assert.strictEqual(H.parseBytes("500mb"), 500 * 1024 ** 2);
    assert.strictEqual(H.parseBytes("-1"), null);
});
test("lookup finds keys that contain dots", () => {
    const o = { watermark: { low: "85%", "low.max_headroom": "200GB" } };
    assert.strictEqual(H.lookup(o, "watermark.low"), "85%");
    assert.strictEqual(H.lookup(o, "watermark.low.max_headroom"), "200GB");
    assert.strictEqual(H.lookup(o, "watermark.high"), undefined);
});
test("transient wins over persistent, persistent over defaults", () => {
    const at = (v) => ({ cluster: { routing: { allocation: { disk: { watermark: { low: v } } } } } });
    assert.strictEqual(H.readSettings({ transient: at("1%"), persistent: at("2%"), defaults: at("3%") }).watermarks.low, "1%");
    assert.strictEqual(H.readSettings({ transient: {}, persistent: at("2%"), defaults: at("3%") }).watermarks.low, "2%");
});
test("no settings answer gives the defaults", () => {
    const s = H.readSettings(undefined);
    assert.strictEqual(s.watermarks.high, "90%");
    assert.strictEqual(s.maxShardsPerNode, null);
});
test("watermark as percent, ratio and free size", () => {
    assert.ok(Math.abs(H.requiredFree(1000, "85%") - 150) < 1e-6);
    assert.ok(Math.abs(H.requiredFree(1000, "0.85") - 150) < 1e-6);
    assert.strictEqual(H.requiredFree(1000 * GB, "50gb"), 50 * GB);
});
test("max headroom: a 10 TB disk at 90% is fine, 1.5 TB free is past no watermark", () => {
    const w = H.readSettings({ defaults: { cluster: { routing: { allocation: { disk: { watermark: { low: "85%", high: "90%", flood_stage: "95%", "low.max_headroom": "200GB", "high.max_headroom": "150GB", "flood_stage.max_headroom": "100GB" } } } } } } }).watermarks;
    assert.strictEqual(H.diskStage(10000 * GB, 1000 * GB, w), null);
    assert.strictEqual(H.diskStage(10000 * GB, 180 * GB, w), "low");
    assert.strictEqual(H.diskStage(10000 * GB, 90 * GB, w), "flood");
});
test("disk stages at the default percentages", () => {
    const at = (used) => H.diskStage(100, 100 - used, H.DEFAULT_WATERMARKS);
    assert.deepStrictEqual([80, 86, 91, 96].map(at), [null, "low", "high", "flood"]);
});
test("rate is per second and latency per operation", () => {
    const a = H.takeSample({ nodes: { x: counted(100, 50) } }, 0);
    const b = H.takeSample({ nodes: { x: counted(200, 250, { timestamp: 6000, jvm: { uptime_in_millis: 10000 } }) } }, 0);
    const r = H.rates(a, b);
    assert.strictEqual(r.indexRate, 20);
    assert.strictEqual(r.indexMs, 2);
    assert.strictEqual(r.searchRate, 0);
    assert.strictEqual(r.searchMs, null); // no searches: no average, not 0 ms
});
test("a restarted node, a falling total and a new node are left out", () => {
    const a = H.takeSample({ nodes: { x: counted(100, 50), y: counted(900, 90) } }, 0);
    const later = (up) => ({ timestamp: 6000, jvm: { uptime_in_millis: up } });
    const r = H.rates(a, H.takeSample({ nodes: { x: counted(5000, 5000, later(10)), y: counted(10, 1, later(9000)), z: counted(7000, 1, later(9000)) } }, 0));
    assert.strictEqual(r.indexRate, null);
});
test("the first reading has no rate", () => assert.strictEqual(H.rates(null, H.takeSample({ nodes: { x: counted(1, 1) } }, 0)).indexRate, null));

const rejecting = (n) => ({ nodes: { x: node({ thread_pool: { write: { rejected: n } } }) } });
test("rejections: old ones are a note, new ones a warning", () => {
    const first = H.takeSample(rejecting(5), 0);
    const base = H.updateBaseline({}, null, first);
    assert.deepStrictEqual(H.warnings({ sample: first, baseline: base }), [{ level: "info", key: "Health.WarnRejectedBefore", args: ["a", "write", 5] }]);
    assert.deepStrictEqual(H.warnings({ sample: H.takeSample(rejecting(8), 0), baseline: base }), [{ level: "warn", key: "Health.WarnRejectedNow", args: ["a", "write", 3] }]);
});
test("shard limit counts unassigned shards and data nodes only", () => {
    const settings = { watermarks: H.DEFAULT_WATERMARKS, maxShardsPerNode: 100 };
    const w = (health) => H.warnings({ settings, health: Object.assign({ number_of_data_nodes: 2 }, health) }).map((x) => x.level);
    assert.deepStrictEqual(w({ active_shards: 150 }), []);
    assert.deepStrictEqual(w({ active_shards: 150, unassigned_shards: 40 }), ["warn"]);
    assert.deepStrictEqual(w({ active_shards: 200 }), ["crit"]);
});
test("node rows read 2.x and 8.x answers, and missing numbers stay unknown", () => {
    const rows = H.nodeRows({ nodes: { b: { name: "b", os: { cpu_percent: 90, load_average: 3 } }, a: { name: "a", roles: ["master"], os: { cpu: { percent: -1, load_average: { "1m": 9 } } } } } }, { nodes: { a: { os: { allocated_processors: 4 } } } }, { b: 7 }, "a");
    assert.deepStrictEqual(rows.map((r) => [r.name, r.master, r.data, r.cpu, r.load, r.shards]), [["a", true, false, null, 9, null], ["b", false, true, 90, 3, 7]]);
    assert.strictEqual(rows[0].levels.load, "crit");
    assert.strictEqual(rows[1].levels.load, "none"); // CPU count unknown
    assert.strictEqual(rows[1].levels.disk, "none");
});
test("unassigned copies, primaries first", () => {
    const s = (index, shard, prirep, state) => ({ index, shard, prirep, state });
    assert.deepStrictEqual(H.unassigned([s("a", "0", "r", "UNASSIGNED"), s("b", "10", "p", "UNASSIGNED"), s("b", "0", "p", "STARTED")]).map((x) => x.index + x.shard + x.primary), ["b10true", "a0false"]);
});
test("explain groups nodes that gave the same reason", () => {
    const d = (n, decider, explanation, decision) => ({ node_name: n, deciders: [{ decider, explanation, decision: decision || "NO" }] });
    const e = H.readExplain({ allocate_explanation: "no", node_allocation_decisions: [d("a", "same_shard", "copy 1"), d("b", "same_shard", "copy 2"), d("c", "filter", "f"), d("d", "x", "y", "YES")] });
    assert.deepStrictEqual(e.reasons.map((r) => [r.decider, r.nodes]), [["same_shard", ["a", "b"]], ["filter", ["c"]]]);
});
test("axis tops are round", () => assert.deepStrictEqual([0, 3, 97, 1000, 0.7].map(H.niceMax), [1, 4, 100, 1000, 0.8]));

console.log(failed ? failed + " failed" : "PASS " + count + " tests");
process.exit(failed ? 1 : 0);
