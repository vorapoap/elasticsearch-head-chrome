// Unit test for splitCredentials() in elasticsearch-head/app.js.
//   node tests/test_split.js
// Pulls the function out of app.js by its source text, so this test fails
// loudly if the function is renamed or reshaped.
const fs = require("fs");
const path = require("path");
const assert = require("assert");

const appPath = path.join(__dirname, "..", "elasticsearch-head", "app.js");
const src = fs.readFileSync(appPath, "utf8");
const match = src.match(/function splitCredentials\(url\) \{[\s\S]*?\n    \}\n/);
if (!match) {
    console.error("splitCredentials(url) not found in " + appPath);
    process.exit(1);
}
global.window = { btoa: (s) => Buffer.from(s, "latin1").toString("base64") };
const splitCredentials = new Function(match[0] + "\nreturn splitCredentials;")();

const basic = (s) => "Basic " + Buffer.from(s, "utf8").toString("base64");
const cases = [
    // [input, expected url, expected decoded user:pass or null]
    ["http://localhost:9200/_cluster/state", "http://localhost:9200/_cluster/state", null],
    ["http://elastic:changeme@localhost:9200/_cat/indices?v", "http://localhost:9200/_cat/indices?v", "elastic:changeme"],
    ["https://us%40r:p%40ss%3Aword@es.example.com:9243/", "https://es.example.com:9243/", "us@r:p@ss:word"],
    ["http://user:pässwörd@10.0.0.5:9200/", "http://10.0.0.5:9200/", "user:pässwörd"],
    ["http://justuser@host:9200/", "http://host:9200/", "justuser:"],
    ["not a url", "not a url", null],
];

let failed = 0;
for (const [input, url, creds] of cases) {
    const r = splitCredentials(input);
    try {
        assert.strictEqual(r.url, url, "url");
        assert.strictEqual(r.display, url, "display");
        assert.strictEqual(r.authorization, creds === null ? null : basic(creds), "authorization");
        console.log("ok   " + input);
    } catch (e) {
        failed++;
        console.log("FAIL " + input + " (" + e.message + "): got " + JSON.stringify(r));
    }
}
console.log(failed ? failed + " failed" : "PASS " + cases.length + " cases");
process.exit(failed ? 1 : 0);
