// The Health tab: node table, warnings, why shards are unassigned, live charts
// and one row per saved cluster.
//
// The first half (MehHealth) is plain functions over Elasticsearch responses,
// with no page and no network, and is what tests/test_health.js tests.
// The second half (ui.Health) fetches and draws. It only reads from the
// cluster, and only polls while the tab is on show.
(function (global) {
    "use strict";

    var GB = 1024 * 1024 * 1024;
    var UNITS = { b: 1, kb: 1024, k: 1024, mb: 1024 * 1024, m: 1024 * 1024, gb: GB, g: GB, tb: 1024 * GB, t: 1024 * GB, pb: 1024 * 1024 * GB, p: 1024 * 1024 * GB };

    // Used until the cluster's own settings arrive, or when it will not show them.
    var DEFAULT_WATERMARKS = { low: "85%", high: "90%", flood: "95%", headroom: {}, enabled: true };

    // Heap and CPU in percent, load as a multiple of the processor count.
    var LIMITS = { heap: [85, 95], cpu: [80, 95], load: [1, 2] };

    function number(v) {
        return typeof v === "number" && isFinite(v) ? v : null;
    }

    function parseBytes(text) {
        var m = /^\s*(\d+(?:\.\d+)?)\s*([a-z]+)\s*$/i.exec(String(text));
        var unit = m && UNITS[m[2].toLowerCase()];
        return unit ? parseFloat(m[1]) * unit : null;
    }

    // Reads "a.b.c" from an object whose keys may themselves contain dots, as in
    // {"watermark": {"low": "85%", "low.max_headroom": "200GB"}}.
    function lookup(obj, path) {
        if (obj === null || typeof obj !== "object") return undefined;
        if (path in obj) return obj[path];
        for (var i = path.indexOf("."); i !== -1; i = path.indexOf(".", i + 1)) {
            var found = lookup(obj[path.slice(0, i)], path.slice(i + 1));
            if (found !== undefined) return found;
        }
        return undefined;
    }

    // From GET _cluster/settings?include_defaults=true
    function readSettings(response) {
        function setting(key) {
            var layers = ["transient", "persistent", "defaults"];
            for (var i = 0; i < layers.length; i++) {
                var v = lookup((response || {})[layers[i]], key);
                if (v !== undefined) return v;
            }
            return undefined;
        }
        var disk = "cluster.routing.allocation.disk.";
        var perNode = parseInt(setting("cluster.max_shards_per_node"), 10);
        return {
            watermarks: {
                low: setting(disk + "watermark.low") || DEFAULT_WATERMARKS.low,
                high: setting(disk + "watermark.high") || DEFAULT_WATERMARKS.high,
                flood: setting(disk + "watermark.flood_stage") || DEFAULT_WATERMARKS.flood,
                headroom: {
                    low: setting(disk + "watermark.low.max_headroom"),
                    high: setting(disk + "watermark.high.max_headroom"),
                    flood: setting(disk + "watermark.flood_stage.max_headroom"),
                },
                enabled: String(setting(disk + "threshold_enabled")) !== "false",
            },
            maxShardsPerNode: perNode > 0 ? perNode : null,
        };
    }

    // How many bytes must stay free for this watermark. A watermark is a used
    // share ("85%" or "0.85") or a free size ("50gb"); a max headroom caps what
    // a percentage asks for on a large disk.
    function requiredFree(total, watermark, headroom) {
        var text = String(watermark).trim();
        var share = /^\d+(\.\d+)?%$/.test(text) ? parseFloat(text) / 100 : /^[01](\.\d+)?$/.test(text) ? parseFloat(text) : null;
        if (share === null) return parseBytes(text);
        var free = total * (1 - share);
        var cap = headroom === undefined ? null : parseBytes(headroom);
        return cap === null ? free : Math.min(free, cap);
    }

    // The highest watermark this disk has passed: "flood", "high", "low" or null.
    function diskStage(total, available, watermarks) {
        if (!total || available === null) return null;
        var stages = ["flood", "high", "low"];
        for (var i = 0; i < stages.length; i++) {
            var need = requiredFree(total, watermarks[stages[i]], watermarks.headroom[stages[i]]);
            if (need !== null && available < need) return stages[i];
        }
        return null;
    }

    function level(value, limits) {
        if (value === null) return "none";
        return value >= limits[1] ? "crit" : value >= limits[0] ? "warn" : "ok";
    }

    function isData(roles) {
        // Before 5.0 nodes had no roles list; treat them as data nodes.
        return !Array.isArray(roles) || roles.some(function (r) { return r === "data" || (r.indexOf("data_") === 0 && r !== "data_frozen"); });
    }

    // stats: _nodes/stats, info: _nodes/os, shards: {node name: count}, masterId: id
    function nodeRows(stats, info, shards, masterId, watermarks) {
        var nodes = (stats && stats.nodes) || {};
        return Object.keys(nodes)
            .map(function (id) {
                var n = nodes[id];
                var about = (info && info.nodes && info.nodes[id]) || {};
                var os = n.os || {};
                var cpu = number(os.cpu && os.cpu.percent);
                if (cpu === null) cpu = number(os.cpu_percent); // 2.x
                if (cpu !== null && cpu < 0) cpu = null; // -1: the node cannot tell
                var average = os.cpu && os.cpu.load_average;
                var load = number(average ? average["1m"] : os.load_average);
                if (load !== null && load < 0) load = null;
                var cores = number(about.os && (about.os.allocated_processors || about.os.available_processors));
                var disk = (n.fs && n.fs.total) || {};
                var total = number(disk.total_in_bytes);
                var free = number(disk.available_in_bytes);
                var heap = number(n.jvm && n.jvm.mem && n.jvm.mem.heap_used_percent);
                var roles = n.roles || about.roles;
                var stage = diskStage(total, free, watermarks || DEFAULT_WATERMARKS);
                return {
                    id: id,
                    name: n.name || id,
                    master: id === masterId,
                    data: isData(roles),
                    heap: heap,
                    cpu: cpu,
                    load: load,
                    cores: cores,
                    diskTotal: total,
                    diskFree: free,
                    diskUsed: total && free !== null ? Math.round((1 - free / total) * 100) : null,
                    diskStage: stage,
                    shards: shards && n.name in shards ? shards[n.name] : null,
                    levels: {
                        heap: level(heap, LIMITS.heap),
                        cpu: level(cpu, LIMITS.cpu),
                        load: level(load !== null && cores ? load / cores : null, LIMITS.load),
                        disk: !total || free === null ? "none" : stage === "low" ? "warn" : stage ? "crit" : "ok",
                    },
                };
            })
            .sort(function (a, b) {
                return a.name < b.name ? -1 : a.name > b.name ? 1 : 0;
            });
    }

    // The running totals of every node at one moment, for rates and for "since you opened".
    function takeSample(stats, now) {
        var nodes = (stats && stats.nodes) || {};
        var sample = { t: now, nodes: {} };
        Object.keys(nodes).forEach(function (id) {
            var n = nodes[id];
            var indexing = (n.indices && n.indices.indexing) || {};
            var search = (n.indices && n.indices.search) || {};
            var rejected = {};
            var tripped = {};
            Object.keys(n.thread_pool || {}).forEach(function (pool) {
                rejected[pool] = number(n.thread_pool[pool].rejected) || 0;
            });
            Object.keys(n.breakers || {}).forEach(function (name) {
                tripped[name] = number(n.breakers[name].tripped) || 0;
            });
            sample.nodes[id] = {
                name: n.name || id,
                t: number(n.timestamp) || now,
                uptime: number(n.jvm && n.jvm.uptime_in_millis),
                index: [number(indexing.index_total), number(indexing.index_time_in_millis)],
                search: [number(search.query_total), number(search.query_time_in_millis)],
                rejected: rejected,
                tripped: tripped,
            };
        });
        return sample;
    }

    function restarted(before, after) {
        return before.uptime !== null && after.uptime !== null && after.uptime < before.uptime;
    }

    // Per second rates and average time per operation between two samples.
    // Totals fall when a shard moves away or a node restarts: such a node is
    // left out for that step, since its real number is not known.
    function rates(prev, cur) {
        var out = { t: cur.t, indexRate: null, searchRate: null, indexMs: null, searchMs: null };
        if (!prev) return out;
        [["index", "indexRate", "indexMs"], ["search", "searchRate", "searchMs"]].forEach(function (m) {
            var perSecond = 0, ops = 0, ms = 0, seen = false;
            Object.keys(cur.nodes).forEach(function (id) {
                var a = prev.nodes[id], b = cur.nodes[id];
                if (!a || restarted(a, b) || b.t <= a.t) return;
                if (a[m[0]][0] === null || b[m[0]][0] === null) return;
                var dOps = b[m[0]][0] - a[m[0]][0];
                var dMs = b[m[0]][1] - a[m[0]][1];
                if (dOps < 0 || dMs < 0) return;
                seen = true;
                perSecond += dOps / ((b.t - a.t) / 1000);
                ops += dOps;
                ms += dMs;
            });
            if (seen) out[m[1]] = perSecond;
            if (ops > 0) out[m[2]] = ms / ops;
        });
        return out;
    }

    // Keeps the first totals seen for each node, so a warning can say "since you
    // opened this tab". A restarted node starts again from zero.
    function updateBaseline(baseline, prev, cur) {
        Object.keys(cur.nodes).forEach(function (id) {
            var n = cur.nodes[id];
            var before = prev && prev.nodes[id];
            if (!baseline[id]) baseline[id] = { rejected: n.rejected, tripped: n.tripped };
            else if (before && restarted(before, n)) baseline[id] = { rejected: {}, tripped: {} };
        });
        return baseline;
    }

    // Returns [{level, key, args}], worst first. key is a "Health.*" language key.
    function warnings(input) {
        var out = [];
        function add(lvl, key) {
            out.push({ level: lvl, key: "Health." + key, args: Array.prototype.slice.call(arguments, 2) });
        }
        var watermarks = (input.settings || {}).watermarks || DEFAULT_WATERMARKS;
        (input.rows || []).forEach(function (r) {
            if (r.diskStage) {
                var lvl = r.diskStage === "low" ? "warn" : "crit";
                if (!r.data || !watermarks.enabled) add(lvl, "WarnDisk", r.name, r.diskUsed);
                else add(lvl, { low: "WarnDiskLow", high: "WarnDiskHigh", flood: "WarnDiskFlood" }[r.diskStage], r.name, r.diskUsed);
            }
            if (r.levels.heap === "warn" || r.levels.heap === "crit") add(r.levels.heap, "WarnHeap", r.name, r.heap);
            if (r.levels.cpu === "warn" || r.levels.cpu === "crit") add(r.levels.cpu, "WarnCpu", r.name, r.cpu);
        });
        var sample = input.sample;
        if (sample) {
            Object.keys(sample.nodes).forEach(function (id) {
                var n = sample.nodes[id];
                var base = (input.baseline || {})[id] || { rejected: n.rejected, tripped: n.tripped };
                [["rejected", "Rejected"], ["tripped", "Tripped"]].forEach(function (kind) {
                    Object.keys(n[kind[0]]).forEach(function (what) {
                        var total = n[kind[0]][what];
                        var fresh = total - (base[kind[0]][what] || 0);
                        if (fresh > 0) add("warn", "Warn" + kind[1] + "Now", n.name, what, fresh);
                        else if (total > 0) add("info", "Warn" + kind[1] + "Before", n.name, what, total);
                    });
                });
            });
        }
        var health = input.health;
        var perNode = (input.settings || {}).maxShardsPerNode;
        if (health && perNode) {
            var known = input.rows && input.rows.length;
            var dataNodes = known ? input.rows.filter(function (r) { return r.data; }).length : health.number_of_data_nodes;
            var limit = perNode * dataNodes;
            var open = (health.active_shards || 0) + (health.initializing_shards || 0) + (health.unassigned_shards || 0);
            if (limit && open >= limit * 0.9) add(open >= limit ? "crit" : "warn", "WarnShardLimit", open, limit);
        }
        var order = { crit: 0, warn: 1, info: 2 };
        return out
            .map(function (w, i) { return [w, i]; })
            .sort(function (a, b) { return order[a[0].level] - order[b[0].level] || a[1] - b[1]; })
            .map(function (p) { return p[0]; });
    }

    // From _cat/shards: the unassigned copies, primaries first.
    function unassigned(shards) {
        return (Array.isArray(shards) ? shards : [])
            .filter(function (s) { return s.state === "UNASSIGNED"; })
            .map(function (s) {
                return { index: s.index, shard: Number(s.shard), primary: s.prirep === "p", reason: s["unassigned.reason"] || "" };
            })
            .sort(function (a, b) {
                return b.primary - a.primary || (a.index < b.index ? -1 : a.index > b.index ? 1 : a.shard - b.shard);
            });
    }

    // From _cluster/allocation/explain: the summary line, and each distinct
    // refusal with the names of the nodes that gave it.
    function readExplain(response) {
        var found = {};
        var reasons = [];
        ((response && response.node_allocation_decisions) || []).forEach(function (node) {
            (node.deciders || []).forEach(function (d) {
                if (d.decision === "YES") return;
                // the same rule names the shard copy it found, which differs per node
                var key = d.decider === "same_shard" ? d.decider : d.decider + "|" + d.explanation;
                if (!found[key]) reasons.push((found[key] = { decider: d.decider, text: d.explanation, nodes: [] }));
                if (found[key].nodes.indexOf(node.node_name) === -1) found[key].nodes.push(node.node_name);
            });
        });
        return {
            summary: (response && (response.allocate_explanation || response.explanation)) || "",
            details: (response && response.unassigned_info && response.unassigned_info.details) || "",
            reasons: reasons,
        };
    }

    // A round axis top at or above max, for 4 equal steps.
    function niceMax(max) {
        if (!(max > 0)) return 1;
        var step = max / 4;
        var base = Math.pow(10, Math.floor(Math.log(step) / Math.LN10));
        var m = [1, 2, 2.5, 5, 10].filter(function (x) { return x * base >= step * 0.999999; })[0];
        return m * base * 4;
    }

    var MehHealth = {
        parseBytes: parseBytes,
        lookup: lookup,
        readSettings: readSettings,
        requiredFree: requiredFree,
        diskStage: diskStage,
        nodeRows: nodeRows,
        takeSample: takeSample,
        rates: rates,
        updateBaseline: updateBaseline,
        warnings: warnings,
        unassigned: unassigned,
        readExplain: readExplain,
        niceMax: niceMax,
        DEFAULT_WATERMARKS: DEFAULT_WATERMARKS,
    };
    if (typeof module !== "undefined" && module.exports) module.exports = MehHealth;
    else global.MehHealth = MehHealth;
})(this);

(function (global) {
    "use strict";
    if (!global.app) return; // under node, for the unit test

    var $ = global.jQuery;
    var app = global.app;
    var H = global.MehHealth;
    var ui = app.ns("ui");
    var services = app.ns("services");

    var STATS_PATH =
        "_nodes/stats/os,jvm,fs,thread_pool,breaker,indices?filter_path=" +
        [
            "name", "timestamp", "roles", "os.cpu", "os.cpu_percent", "os.load_average", "jvm.uptime_in_millis",
            "jvm.mem.heap_used_percent", "fs.total", "thread_pool.*.rejected", "breakers.*.tripped",
            "indices.indexing.index_total", "indices.indexing.index_time_in_millis",
            "indices.search.query_total", "indices.search.query_time_in_millis",
        ].map(function (f) { return "nodes.*." + f; }).join(",");
    var SETTINGS_PATH =
        "_cluster/settings?include_defaults=true&filter_path=*.cluster.routing.allocation.disk,*.cluster.max_shards_per_node";
    var SHARDS_PATH = "_cat/shards?format=json&h=index,shard,prirep,state,unassigned.reason";
    var SLOW_EVERY = 30000; // settings, node list, shard counts, all clusters
    var REQUEST_TIMEOUT = 15000;
    var KEEP = 30 * 60 * 1000; // the charts hold the last 30 minutes
    var AUTO_EXPLAIN = 3; // more than this waits for a click
    var MAX_UNASSIGNED = 50;

    // {0} is replaced as plain text: i18n.text(key, arg) escapes HTML, and
    // everything here goes to the page through textContent.
    function t(key) {
        var args = Array.prototype.slice.call(arguments, 1);
        return String(global.i18n.text(key) || key).replace(/\{(\d+)\}/g, function (_, i) {
            return String(args[i]);
        });
    }

    function h(tag, attrs) {
        var el = document.createElement(tag);
        Object.keys(attrs || {}).forEach(function (k) {
            if (attrs[k] === undefined || attrs[k] === null) return;
            if (k === "cls") el.className = attrs[k];
            else if (k === "on") Object.keys(attrs.on).forEach(function (e) { el.addEventListener(e, attrs.on[e]); });
            else el.setAttribute(k, attrs[k]);
        });
        // children may be nodes, strings, nulls or arrays of those
        [].concat.apply([], Array.prototype.slice.call(arguments, 2)).forEach(function (c) {
            if (c !== null && c !== undefined) el.append(c); // strings become text nodes
        });
        return el;
    }

    function svg(tag, attrs, text) {
        var el = document.createElementNS("http://www.w3.org/2000/svg", tag);
        Object.keys(attrs || {}).forEach(function (k) { el.setAttribute(k, attrs[k]); });
        if (text !== undefined) el.textContent = text;
        return el;
    }

    function amount(v, digits) {
        if (v === null || v === undefined) return "–";
        return v.toLocaleString(undefined, { maximumFractionDigits: digits === undefined ? (v < 10 ? 2 : v < 100 ? 1 : 0) : digits });
    }
    function bytes(v) {
        if (v === null) return "–";
        var units = ["B", "KB", "MB", "GB", "TB", "PB"], i = 0;
        while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
        return amount(v, v < 10 ? 1 : 0) + " " + units[i];
    }
    function clock(ms) {
        return new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    }

    function errorText(error) {
        if (error.status === 401 || error.status === 403) return t("Health.ErrorPermission", error.status);
        if (!error.status) return t("Health.ErrorNoAnswer");
        return error.reason ? error.status + ": " + error.reason : t("Health.ErrorStatus", error.status);
    }

    // A coloured dot is never alone: the word for the level is always beside it.
    function pill(lvl, text) {
        return h("span", { cls: "uiHealth-pill", "data-level": lvl }, text);
    }

    var STATUS_LEVEL = { green: "ok", yellow: "warn", red: "crit" };
    function statusPill(status) {
        return pill(STATUS_LEVEL[status] || "none", status ? t("Health.Status_" + status) : "–");
    }

    // ---------- one line chart ----------
    // series: [{key, cls, label}], points: [{t, <key>: number or null}]
    function drawChart(box, points, series, format) {
        box.textContent = "";
        var width = Math.max(240, box.clientWidth);
        var scale = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--fs")) || 1;
        var height = 130, left = Math.round(46 * scale), right = 12, top = 10, bottom = Math.round(22 * scale);
        var plotW = width - left - right, plotH = height - top - bottom;
        var highest = 0, any = false;
        points.forEach(function (p) {
            series.forEach(function (s) {
                if (p[s.key] !== null) { any = true; highest = Math.max(highest, p[s.key]); }
            });
        });
        if (!any) {
            box.append(h("p", { cls: "uiHealth-empty" }, t(points.length < 2 ? "Health.ChartWaiting" : "Health.ChartNothing")));
            return;
        }
        var start = points[0].t;
        var end = Math.max(points[points.length - 1].t, start + 60000);
        var yMax = H.niceMax(highest);
        var x = function (time) { return left + ((time - start) / (end - start)) * plotW; };
        var y = function (v) { return top + plotH - (v / yMax) * plotH; };
        var root = svg("svg", { width: width, height: height, role: "img", "aria-label": series.map(function (s) { return s.label; }).join(", ") });

        [0, 0.5, 1].forEach(function (part) {
            var v = yMax * part;
            root.append(svg("line", { class: "grid", x1: left, x2: width - right, y1: y(v), y2: y(v) }));
            root.append(svg("text", { class: "axis", x: left - 6, y: y(v) + 4, "text-anchor": "end" }, format(v)));
        });
        [[start, "start"], [(start + end) / 2, "middle"], [end, "end"]].forEach(function (tick) {
            root.append(svg("text", { class: "axis", x: x(tick[0]), y: height - 5, "text-anchor": tick[1] }, clock(tick[0])));
        });
        series.forEach(function (s) {
            var d = "", pen = false, last = null;
            points.forEach(function (p, i) {
                var v = p[s.key];
                if (v === null) { pen = false; return; }
                d += (pen ? "L" : "M") + x(p.t).toFixed(1) + " " + y(v).toFixed(1);
                // a value with a gap on both sides has no line, so give it a dot
                var alone = !pen && (i === points.length - 1 || points[i + 1][s.key] === null);
                if (alone) root.append(svg("circle", { class: "dot " + s.cls, cx: x(p.t), cy: y(v), r: 2.5 }));
                pen = true;
                last = p;
            });
            root.append(svg("path", { class: "line " + s.cls, d: d }));
            if (last) root.append(svg("circle", { class: "dot " + s.cls, cx: x(last.t), cy: y(last[s.key]), r: 4 }));
        });

        var cross = svg("line", { class: "cross", y1: top, y2: top + plotH, visibility: "hidden" });
        root.append(cross);
        var tip = h("div", { cls: "uiHealth-tip" });
        tip.hidden = true;
        box.append(root, tip);

        function hover(clientX) {
            var time = start + ((clientX - box.getBoundingClientRect().left - left) / plotW) * (end - start);
            var near = points.reduce(function (a, b) { return Math.abs(b.t - time) < Math.abs(a.t - time) ? b : a; });
            cross.setAttribute("x1", x(near.t));
            cross.setAttribute("x2", x(near.t));
            cross.setAttribute("visibility", "visible");
            tip.textContent = "";
            tip.append(h("div", { cls: "uiHealth-tipTime" }, clock(near.t)));
            series.forEach(function (s) {
                tip.append(h("div", {}, h("i", { cls: "uiHealth-key " + s.cls }), h("b", {}, format(near[s.key])), " " + s.label));
            });
            tip.hidden = false;
            var at = x(near.t) + 12;
            if (at + tip.offsetWidth > width) at = x(near.t) - 12 - tip.offsetWidth;
            tip.style.left = Math.max(0, at) + "px";
        }
        function leave() {
            box.hoverAt = null;
            cross.setAttribute("visibility", "hidden");
            tip.hidden = true;
        }
        root.addEventListener("pointermove", function (ev) { box.hoverAt = ev.clientX; hover(ev.clientX); });
        root.addEventListener("pointerleave", leave);
        // new data redraws the chart: keep the tooltip under a resting pointer
        if (typeof box.hoverAt === "number") hover(box.hoverAt);
    }

    // ---------- the page ----------
    ui.Health = ui.Page.extend({
        defaults: { cluster: null },
        init: function () {
            this._super();
            this.cluster = this.config.cluster;
            this.prefs = services.Preferences.instance();
            this._view = "one";
            this._every = this.prefs.get("health-interval");
            if ([2000, 5000, 10000, 30000, 0].indexOf(this._every) === -1) this._every = 5000;
            this._points = [];
            this._prev = null;
            this._baseline = {};
            this._explained = {};
            this._opened = {};
            this._drawn = {};
            this._slow = {};
            this._slowAt = 0;
            this._run = 0; // goes up on every start and stop, so late answers are dropped
            this._build();
        },

        show: function () {
            this.el.show();
            if (!this._running) this._start();
        },
        hide: function () {
            this.el.hide();
            this._stop();
        },
        remove: function () {
            this._stop();
            this._resize.disconnect();
            this.el.remove();
        },

        _build: function () {
            var self = this;
            var part = (this.part = {});
            function section(name, title, note) {
                part[name] = h("div", { cls: "uiHealth-" + name });
                return (part[name + "Section"] = h("section", {}, h("h2", {}, title), note ? h("p", { cls: "uiHealth-note" }, note) : null, part[name]));
            }
            function viewButton(view, label) {
                return (part["view_" + view] = h("button", { type: "button", "aria-pressed": String(view === "one"), on: { click: function () { self._setView(view); } } }, label));
            }
            part.interval = h("select", { "aria-label": t("Health.Refresh"), on: { change: function () {
                self._every = Number(part.interval.value);
                self.prefs.set("health-interval", self._every);
                self._stop();
                self._start(true);
            } } }, [[2000, t("Health.Every", 2)], [5000, t("Health.Every", 5)], [10000, t("Health.Every", 10)], [30000, t("Health.Every", 30)], [0, t("Health.Paused")]].map(function (o) {
                return h("option", { value: o[0] }, o[1]);
            }));
            part.interval.value = String(this._every);
            part.updated = h("span", { cls: "uiHealth-updated" });
            part.notice = h("div", { cls: "uiHealth-notice", role: "status" });

            function chart(name, title, note, series, format) {
                var box = h("div", { cls: "uiHealth-plot" });
                var legend = series.length < 2 ? null : h("div", { cls: "uiHealth-legend" }, series.map(function (s) {
                    return h("span", {}, h("i", { cls: "uiHealth-key " + s.cls }), s.label);
                }));
                self._charts.push({ box: box, series: series, format: format });
                return h("figure", { "data-chart": name }, h("figcaption", {}, h("b", {}, title), h("span", {}, note)), legend, box);
            }
            this._charts = [];
            var rate = function (v) { return amount(v); };
            var ms = function (v) { return v === null ? "–" : amount(v) + " ms"; };
            var charts = h("div", { cls: "uiHealth-charts" },
                chart("index", t("Health.IndexRate"), t("Health.IndexRateNote"), [{ key: "indexRate", cls: "s1", label: t("Health.PerSecond") }], rate),
                chart("search", t("Health.SearchRate"), t("Health.SearchRateNote"), [{ key: "searchRate", cls: "s2", label: t("Health.PerSecond") }], rate),
                chart("latency", t("Health.Latency"), t("Health.LatencyNote"), [
                    { key: "indexMs", cls: "s1", label: t("Health.Indexing") },
                    { key: "searchMs", cls: "s2", label: t("Health.Search") },
                ], ms)
            );
            part.numbers = h("div", { cls: "uiHealth-numbers" });
            part.numbersBox = h("details", { on: { toggle: function () { self._drawNumbers(); } } }, h("summary", {}, t("Health.ShowNumbers")), part.numbers);

            part.one = h("div", {},
                (part.tiles = h("div", { cls: "uiHealth-tiles" })),
                section("warnings", t("Health.Warnings")),
                section("why", t("Health.Why"), t("Health.WhyNote")),
                section("nodes", t("Health.Nodes")),
                h("section", {}, h("h2", {}, t("Health.Activity")), h("p", { cls: "uiHealth-note" }, t("Health.ActivityNote")), charts, part.numbersBox)
            );
            part.whySection.hidden = true;
            part.all = h("div", {}, section("clusters", t("Health.AllClusters"), t("Health.AllNote")));
            part.all.hidden = true;

            this.el = $(h("div", { cls: "uiHealth" },
                h("div", { cls: "uiHealth-bar" },
                    h("div", { cls: "uiHealth-views" }, viewButton("one", t("Health.ThisCluster")), viewButton("all", t("Health.AllClusters"))),
                    part.updated, part.interval,
                    h("button", { type: "button", cls: "uiHealth-now", on: { click: function () { self._stop(); self._start(true); } } }, t("Health.RefreshNow"))
                ),
                part.notice, part.one, part.all
            ));
            this._resize = new ResizeObserver(function () { self._drawCharts(); });
            this._resize.observe(charts);
        },

        _setView: function (view) {
            if (view === this._view) return;
            this._view = view;
            this.part.one.hidden = view !== "one";
            this.part.all.hidden = view !== "all";
            this.part.interval.hidden = view !== "one"; // all clusters are asked every SLOW_EVERY
            this.part.view_one.setAttribute("aria-pressed", String(view === "one"));
            this.part.view_all.setAttribute("aria-pressed", String(view === "all"));
            this.part.notice.textContent = "";
            this.part.updated.textContent = "";
            this._stop();
            this._start();
        },

        // ---------- polling ----------
        // One round at a time: the next is timed from the end of the last, so a
        // slow cluster is never asked again before it has answered.
        // keepLine: a refresh or a new interval does not break the chart lines.
        _start: function (keepLine) {
            var self = this;
            var run = ++this._run;
            this._running = true;
            this._slowAt = 0;
            if (!keepLine) this._prev = null;
            (function round() {
                // Connecting to another cluster empties the page without calling remove().
                if (run !== self._run || (self._attached && !document.contains(self.el[0]))) return;
                self._attached = self._attached || document.contains(self.el[0]);
                var isCurrent = function () { return run === self._run; };
                (self._view === "one" ? self._pollOne(isCurrent) : self._pollAll(isCurrent))
                    .catch(function (e) { console.error(e); })
                    .then(function () {
                        if (!isCurrent()) return;
                        var wait = self._view === "one" ? self._every : SLOW_EVERY;
                        if (wait) self._timer = setTimeout(round, wait);
                    });
            })();
        },
        _stop: function () {
            this._run++;
            this._running = false;
            clearTimeout(this._timer);
        },

        // Resolves to {data} or {error}, never rejects.
        _ask: function (path, body) {
            var cluster = this.cluster;
            return new Promise(function (resolve) {
                cluster.request({
                    type: body ? "POST" : "GET",
                    path: path,
                    data: body ? JSON.stringify(body) : undefined,
                    timeout: REQUEST_TIMEOUT,
                    success: function (data) { resolve({ data: data }); },
                    error: function (xhr) {
                        var reason = "";
                        try {
                            reason = JSON.parse(xhr.responseText).error.reason || "";
                        } catch (e) {}
                        resolve({ error: { status: xhr.status, reason: reason } });
                    },
                });
            });
        },

        _pollOne: function (isCurrent) {
            var self = this;
            var slowDue = Date.now() - this._slowAt >= SLOW_EVERY;
            var asks = [this._ask("_cluster/health"), this._ask(STATS_PATH)];
            if (slowDue) {
                asks.push(this._ask(SETTINGS_PATH), this._ask("_nodes/os"), this._ask("_cat/allocation?format=json&h=node,shards"), this._ask("_cat/master?format=json&h=id"));
            }
            return Promise.all(asks).then(function (r) {
                if (!isCurrent()) return;
                var health = r[0].data, stats = r[1].data;
                if (slowDue) {
                    self._slowAt = Date.now();
                    var counts = {};
                    (Array.isArray(r[4].data) ? r[4].data : []).forEach(function (row) { counts[row.node] = Number(row.shards); });
                    self._slow = {
                        settings: H.readSettings(r[2].data),
                        info: r[3].data,
                        shards: counts,
                        master: Array.isArray(r[5].data) && r[5].data[0] ? r[5].data[0].id : null,
                    };
                }
                var rows = H.nodeRows(stats, self._slow.info, self._slow.shards, self._slow.master, self._slow.settings.watermarks);
                if (stats) {
                    var sample = H.takeSample(stats, Date.now());
                    self._points.push(H.rates(self._prev, sample));
                    H.updateBaseline(self._baseline, self._prev, sample);
                    self._prev = sample;
                } else {
                    self._points.push({ t: Date.now(), indexRate: null, searchRate: null, indexMs: null, searchMs: null });
                    self._prev = null;
                }
                self._points = self._points.filter(function (p) { return p.t > Date.now() - KEEP; });

                var failed = [["_cluster/health", r[0]], ["_nodes/stats", r[1]]].filter(function (x) { return x[1].error; });
                self._drawNotice(failed.map(function (x) { return t("Health.Missing", x[0], errorText(x[1].error)); }));
                if (failed.length < 2) self.part.updated.textContent = t("Health.Updated", clock(Date.now()));
                self._drawHeader(health);
                self._drawTiles(health);
                self._drawWarnings(stats && health ? H.warnings({
                    rows: rows, settings: self._slow.settings, sample: self._prev, baseline: self._baseline, health: health,
                }) : null);
                self._drawNodes(rows, r[1].error);
                self._drawCharts();
                self._drawNumbers();
                return self._pollUnassigned(health, slowDue, isCurrent);
            });
        },

        _pollUnassigned: function (health, slowDue, isCurrent) {
            var self = this;
            var count = health ? health.unassigned_shards : 0;
            if (!count) {
                this._unassignedCount = 0;
                this.part.whySection.hidden = true;
                return;
            }
            if (!slowDue && count === this._unassignedCount) return;
            this._unassignedCount = count;
            return this._ask(SHARDS_PATH).then(function (r) {
                if (!isCurrent()) return;
                self.part.whySection.hidden = false;
                if (r.error) {
                    self.part.why.textContent = errorText(r.error);
                    self._drawn.why = null;
                    return;
                }
                var list = H.unassigned(r.data);
                self._explained = {}; // ask again: the reason may have changed
                self._drawWhy(list, count);
                list.slice(0, AUTO_EXPLAIN).forEach(function (s) { self._explain(s); });
                list.slice(AUTO_EXPLAIN).forEach(function (s) {
                    if (self._opened[self._shardKey(s)]) self._explain(s);
                });
            });
        },

        // ---------- drawing ----------
        // Redraws a part only when its content changed, so text stays selected
        // and buttons keep the focus between rounds.
        _redraw: function (name, content, build) {
            var key = JSON.stringify(content);
            if (this._drawn[name] === key) return;
            this._drawn[name] = key;
            this.part[name].textContent = "";
            this.part[name].append.apply(this.part[name], [].concat(build()));
        },

        _drawNotice: function (lines) {
            this._redraw("notice", lines, function () {
                return lines.map(function (l) { return h("p", {}, l); });
            });
        },

        // The header keeps the answer of the last overview refresh; do not let it
        // say green next to a yellow status here.
        _drawHeader: function (health) {
            if (!health) return;
            var total = health.active_shards + health.initializing_shards + health.unassigned_shards;
            $(".uiHeader-status").text(t("Header.ClusterHealth", health.status, health.active_shards, total)).css("background", health.status).attr("data-health", health.status);
        },

        _drawTiles: function (health) {
            var v = function (key) { return health && typeof health[key] === "number" ? amount(health[key], 0) : "–"; };
            var status = health && health.status;
            var moving = health ? (health.relocating_shards || 0) + (health.initializing_shards || 0) : null;
            var tiles = [
                [t("Health.Nodes"), v("number_of_nodes")],
                [t("Health.ActiveShards"), v("active_shards")],
                [t("Health.Unassigned"), v("unassigned_shards"), health && health.unassigned_shards ? (status === "red" ? "crit" : "warn") : "quiet"],
                [t("Health.Moving"), amount(moving, 0), moving ? null : "quiet"],
                [t("Health.Pending"), v("number_of_pending_tasks"), health && health.number_of_pending_tasks ? null : "quiet"],
            ];
            this._redraw("tiles", [status, tiles], function () {
                return [h("div", {}, h("span", {}, t("Health.Status")), statusPill(status))].concat(tiles.map(function (x) {
                    return h("div", { "data-level": x[2] || "" }, h("span", {}, x[0]), h("strong", {}, x[1]));
                }));
            });
        },

        _drawWarnings: function (list) {
            // nothing wrong: one green line without a heading, so the nodes move up
            this.part.warningsSection.classList.toggle("allFine", !!list && !list.length);
            this._redraw("warnings", list, function () {
                if (!list) return h("p", { cls: "uiHealth-empty" }, t("Health.WarningsUnknown"));
                if (!list.length) return h("p", { cls: "uiHealth-empty" }, t("Health.NoWarnings"));
                return h("ul", {}, list.map(function (w) {
                    return h("li", {}, pill(w.level, t("Health.Level_" + w.level)), h("span", {}, t.apply(null, [w.key].concat(w.args.map(function (a) {
                        return typeof a === "number" ? amount(a, 0) : a;
                    })))));
                }));
            });
        },

        _drawNodes: function (rows, error) {
            this._redraw("nodes", [rows, error], function () {
                if (error) return h("p", { cls: "uiHealth-empty" }, errorText(error));
                function meter(value, lvl, text, tip) {
                    var bar = value === null ? null : h("span", { cls: "uiHealth-meter" }, h("i", { style: "width:" + Math.max(0, Math.min(100, value)) + "%" }));
                    var word = lvl === "warn" || lvl === "crit" ? h("em", {}, t("Health.Level_" + lvl)) : null;
                    return h("td", { "data-level": lvl, title: tip }, h("span", { cls: "uiHealth-value" }, text, word), bar);
                }
                var percent = function (v) { return v === null ? "–" : v + "%"; };
                return h("div", { cls: "uiHealth-scroll" }, h("table", {},
                    h("thead", {}, h("tr", {}, ["Node", "Heap", "Cpu", "Load", "Disk", "Shards"].map(function (k) { return h("th", {}, t("Health.Col" + k)); }))),
                    h("tbody", {}, rows.map(function (r) {
                        return h("tr", {},
                            h("td", {}, h("b", {}, r.name), r.master ? h("span", { cls: "uiHealth-master" }, t("Health.Master")) : null),
                            meter(r.heap, r.levels.heap, percent(r.heap), t("Health.TipHeap")),
                            meter(r.cpu, r.levels.cpu, percent(r.cpu), t("Health.TipCpu")),
                            meter(null, r.levels.load, amount(r.load, 2) + (r.load !== null && r.cores ? " " + t("Health.OfCores", r.cores) : ""), t("Health.TipLoad")),
                            meter(r.diskUsed, r.levels.disk, r.diskUsed === null ? "–" : t("Health.DiskText", r.diskUsed, bytes(r.diskFree), bytes(r.diskTotal)), t("Health.TipDisk")),
                            h("td", {}, amount(r.shards, 0))
                        );
                    }))
                ));
            });
        },

        _shardKey: function (s) {
            return s.index + "/" + s.shard + "/" + (s.primary ? "p" : "r");
        },

        _drawWhy: function (list, count) {
            var self = this;
            var part = this.part.why;
            part.textContent = "";
            var shown = {};
            list.slice(0, MAX_UNASSIGNED).forEach(function (s, i) {
                var key = self._shardKey(s);
                if (shown[key]) return; // two replicas of one shard get one answer
                shown[key] = true;
                var answer = h("div", { cls: "uiHealth-answer" });
                if (i >= AUTO_EXPLAIN && !self._opened[key]) {
                    answer.append(h("button", { type: "button", on: { click: function () { self._opened[key] = true; self._explain(s); } } }, t("Health.Explain")));
                }
                self._explained[key] = answer;
                part.append(h("article", {},
                    h("header", {}, h("b", {}, s.index), " ", t(s.primary ? "Health.PrimaryShard" : "Health.ReplicaShard", s.shard),
                        s.primary ? pill("crit", t("Health.DataMissing")) : null,
                        s.reason ? [" ", h("code", {}, s.reason)] : null),
                    answer));
            });
            if (list.length > MAX_UNASSIGNED) part.append(h("p", { cls: "uiHealth-note" }, t("Health.OnlyFirst", MAX_UNASSIGNED, count)));
        },

        _explain: function (s) {
            var box = this._explained[this._shardKey(s)];
            if (!box) return;
            box.textContent = t("Health.Asking");
            this._ask("_cluster/allocation/explain", { index: s.index, shard: s.shard, primary: s.primary }).then(function (r) {
                box.textContent = "";
                if (r.error) {
                    box.append(errorText(r.error));
                    return;
                }
                var e = H.readExplain(r.data);
                if (e.summary) box.append(h("p", {}, e.summary));
                if (e.details) box.append(h("p", { cls: "uiHealth-note" }, e.details));
                if (e.reasons.length) {
                    box.append(h("ul", {}, e.reasons.map(function (x) {
                        var hint = global.i18n.text("Health.Decider_" + x.decider);
                        return h("li", {}, hint ? h("b", {}, hint + " ") : null, x.text, h("span", { cls: "uiHealth-note" }, " (" + x.nodes.join(", ") + ")"));
                    })));
                }
                if (!box.childNodes.length) box.append(t("Health.NoReason"));
            });
        },

        _drawCharts: function () {
            if (!this.el.is(":visible") || this._view !== "one") return;
            var points = this._points;
            this._charts.forEach(function (c) { drawChart(c.box, points, c.series, c.format); });
        },

        // The same data as the charts, newest first, for reading and for screen readers.
        _drawNumbers: function () {
            if (!this.part.numbersBox.open) return;
            var cols = [["indexRate", t("Health.IndexRate")], ["searchRate", t("Health.SearchRate")], ["indexMs", t("Health.Indexing") + " ms"], ["searchMs", t("Health.Search") + " ms"]];
            this.part.numbers.textContent = "";
            this.part.numbers.append(h("table", {},
                h("thead", {}, h("tr", {}, h("th", {}, t("Health.Time")), cols.map(function (c) { return h("th", {}, c[1]); }))),
                h("tbody", {}, this._points.slice().reverse().map(function (p) {
                    return h("tr", {}, h("td", {}, clock(p.t)), cols.map(function (c) { return h("td", {}, amount(p[c[0]])); }));
                }))
            ));
        },

        // ---------- all clusters ----------
        // Asked only while this view is open, one small request per cluster.
        _pollAll: function (isCurrent) {
            var self = this;
            var saved = this.prefs.get("app-cluster_list") || {};
            var list = Object.keys(saved).map(function (k) { return saved[k]; }).filter(function (c) { return c && c.uri && c.uri.indexOf("?") === -1; });
            if (!this._clusterRows) this._drawClusters(list.map(function (c) { return { uri: c.uri, name: c.name, version: c.version, state: "asking" }; }));
            return Promise.all(list.map(function (c) {
                return self._askCluster(c.uri).then(function (r) {
                    return $.extend({ uri: c.uri, name: c.name, version: c.version }, r);
                });
            })).then(function (rows) {
                if (!isCurrent()) return;
                self.part.updated.textContent = t("Health.Updated", clock(Date.now()));
                self._drawClusters(rows);
            });
        },

        // fetch without the browser's own credentials, for the same reason as
        // services.Cluster.probe: no sign-in box. Each cluster only ever gets its
        // own login; the one from an auth_user link belongs to the open cluster.
        _askCluster: function (uri) {
            var target = services.splitCredentials(uri);
            var auth = target.authorization;
            if (!auth && uri === this.cluster.base_uri) auth = ($.ajaxSettings.headers || {}).Authorization;
            var abort = new AbortController();
            var timer = setTimeout(function () { abort.abort(); }, 8000);
            var began = performance.now();
            return fetch(target.url + "_cluster/health", { credentials: "omit", signal: abort.signal, headers: auth ? { Authorization: auth } : {} })
                .then(function (r) {
                    if (r.status === 401) return { state: "login" };
                    if (r.status === 403) return { state: "forbidden" };
                    if (!r.ok) return { state: "error", code: r.status };
                    return r.json().then(function (health) {
                        return { state: "ok", health: health, took: Math.round(performance.now() - began) };
                    });
                })
                .catch(function () { return { state: "unreachable" }; })
                .then(function (r) { clearTimeout(timer); return r; });
        },

        _drawClusters: function (rows) {
            var self = this;
            this._clusterRows = rows;
            var rank = function (r) { return r.state === "asking" ? 0 : r.state !== "ok" ? 1 : { red: 0, yellow: 2, green: 3 }[r.health.status]; };
            rows = rows.slice().sort(function (a, b) {
                return rank(a) - rank(b) || String(a.name).localeCompare(String(b.name)) || (a.uri < b.uri ? -1 : 1);
            });
            this._redraw("clusters", rows, function () {
                if (!rows.length) return h("p", { cls: "uiHealth-empty" }, t("Health.NoClusters"));
                return h("div", { cls: "uiHealth-scroll" }, h("table", {},
                    h("thead", {}, h("tr", {}, ["Status", "Cluster", "Nodes", "ActiveShards", "Unassigned", "Version", "Took"].map(function (k) { return h("th", {}, t("Health." + k)); }), h("th", {}))),
                    h("tbody", {}, rows.map(function (r) {
                        var ok = r.state === "ok";
                        var open = r.uri === self.cluster.base_uri;
                        var state = ok ? statusPill(r.health.status) : pill(r.state === "asking" ? "none" : "crit", t("Health.State_" + r.state, r.code));
                        return h("tr", {},
                            h("td", {}, state),
                            h("td", {}, h("b", {}, r.name || "–"), h("span", { cls: "uiHealth-address" }, services.splitCredentials(r.uri).display)),
                            h("td", {}, ok ? amount(r.health.number_of_nodes, 0) : "–"),
                            h("td", {}, ok ? amount(r.health.active_shards, 0) : "–"),
                            h("td", {}, ok ? amount(r.health.unassigned_shards, 0) : "–"),
                            h("td", {}, r.version || "–"),
                            h("td", {}, ok ? r.took + " ms" : "–"),
                            h("td", {}, open ? t("Health.IsOpen") : h("button", { type: "button", on: { click: function () { self._open(r.uri); } } }, t("Health.Open")))
                        );
                    }))
                ));
            });
        },

        // The same as picking it in the list at the top of the page.
        _open: function (uri) {
            this._stop();
            var select = $(".uiClusterSelector-select select");
            // a cluster added in another browser tab is not in this page's list yet
            if (!select.find("option").filter(function () { return this.value === uri; }).length) select.append(h("option", { value: uri }));
            select.val(uri).trigger("change");
        },
    });
})(this);
