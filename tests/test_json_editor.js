// Unit test for the error locator in elasticsearch-head/json-editor.js.
//   node tests/test_json_editor.js
// Checks known mistakes land on the right line and column, and that the
// locator agrees with JSON.parse on what is valid for 300,000 random strings.
const fs = require("fs");
const path = require("path");
const g = {};
new Function("document", fs.readFileSync(path.join(__dirname, "..", "elasticsearch-head", "json-editor.js"), "utf8")).call(g, {});
const J = g.JsonEditor;
let failed = 0;

const valid = ["{}", "[]", "1", "-1.5e3", '"a\\"b"', '{"a":[1,2,{"b":null}],"c":true}', ' { "a" : "\\u00e9" } ', '"tab\\tok"', ""];
for (const t of valid) {
    if (!J.validate(t).ok || J.locate(t.trim() === "" ? "1" : t)) {
        failed++;
        console.log("FAIL valid", JSON.stringify(t));
    }
}
const invalid = [
    ['{\n  "size": 5,\n  "query": oops\n}', 3, 12],
    ['{"a":1,}', 1, 8],
    ['{"a" 1}', 1, 6],
    ["[1,2", 1, 5],
    ['{"a":"x}', 1, 6],
    ["{a:1}", 1, 2],
    ['{"a":1} x', 1, 9],
    ["[1 2]", 1, 4],
    ['"bad \\q escape"', 1, 6],
];
for (const [t, line, col] of invalid) {
    const r = J.validate(t);
    if (r.ok || r.line !== line || r.col !== col) {
        failed++;
        console.log("FAIL", JSON.stringify(t), r);
    }
}
const chars = '{}[]",:01a \\\n-.eu\tf';
let disagree = 0;
for (let k = 0; k < 300000; k++) {
    let t = "";
    const len = 1 + Math.floor(Math.random() * 10);
    for (let j = 0; j < len; j++) t += chars[Math.floor(Math.random() * chars.length)];
    let ok = true;
    try {
        JSON.parse(t);
    } catch (e) {
        ok = false;
    }
    if (ok !== (J.locate(t) === null)) {
        if (disagree++ < 5) console.log("DISAGREE", JSON.stringify(t));
    }
}
failed += disagree;
console.log(failed ? failed + " failed" : `PASS ${valid.length + invalid.length} cases, 300000 random strings agree with JSON.parse`);
process.exit(failed ? 1 : 0);
