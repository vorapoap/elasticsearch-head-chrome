// A small JSON editor built on a plain <textarea>. No library.
//
//   var editor = JsonEditor.attach(textarea, { onSubmit: fn, onValidate: fn });
//   editor.setValue(text); editor.format(); editor.refresh(); editor.check();
//
// The textarea stays the source of truth (its .value is what callers read),
// so anything that sets .value from code must call editor.refresh().
//
// How it works: the textarea's own text is transparent and sits on top of a
// <pre> that shows the same text coloured, with a line-number gutter beside
// it. Both must use the same font, line height and padding (theme.css,
// .jsonEditor), or the caret drifts away from the coloured text.
//
// Keys: Tab / Shift+Tab indent, Enter keeps the indent, brackets and quotes
// close themselves, Ctrl+Enter or Cmd+Enter calls onSubmit. Edits go through
// execCommand("insertText") so the browser's undo keeps working.
(function (global) {
    var INDENT = "  ";
    var CLOSERS = { "{": "}", "[": "]", '"': '"' };
    var TOKEN = /("(?:\\.|[^"\\\n])*"(?=\s*:))|("(?:\\.|[^"\\\n])*"?)|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|\b(true|false)\b|\b(null)\b/g;

    function escapeHtml(s) {
        return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    }

    function highlight(text) {
        var out = "";
        var last = 0;
        text.replace(TOKEN, function (m, key, str, num, bool, nul, offset) {
            out += escapeHtml(text.slice(last, offset));
            var cls = key ? "key" : str ? "string" : num ? "number" : bool ? "boolean" : "null";
            out += '<span class="jsonEditor-' + cls + '">' + escapeHtml(m) + "</span>";
            last = offset + m.length;
            return m;
        });
        return out + escapeHtml(text.slice(last));
    }

    // Finds the first mistake: returns null for valid JSON, else { pos, message }.
    // JSON.parse stays the judge of validity; this only says where and why,
    // because current Chrome error messages no longer carry a position.
    function locate(text) {
        var i = 0;
        var n = text.length;
        var number = /-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;
        function fail(message) {
            throw { pos: Math.min(i, n), message: i >= n ? "Unexpected end of JSON" : message };
        }
        function ws() {
            while (i < n && (text[i] === " " || text[i] === "\n" || text[i] === "\t" || text[i] === "\r")) {
                i++;
            }
        }
        function string() {
            var start = i;
            i++;
            for (;;) {
                var c = text[i];
                if (i >= n || c === "\n") {
                    i = start;
                    throw { pos: start, message: "This string has no closing quote" };
                }
                if (c === '"') {
                    i++;
                    return;
                }
                if (c < " ") {
                    fail("A string cannot hold a raw tab or control character");
                }
                if (c === "\\") {
                    var esc = text[i + 1];
                    if (esc === "u" ? !/^[0-9a-fA-F]{4}$/.test(text.substr(i + 2, 4)) : '"\\/bfnrt'.indexOf(esc) === -1 || esc === undefined) {
                        fail("Invalid escape in string");
                    }
                    i += esc === "u" ? 6 : 2;
                } else {
                    i++;
                }
            }
        }
        function value() {
            ws();
            var c = text[i];
            if (i >= n) {
                fail();
            }
            if (c === "{") {
                i++;
                ws();
                if (text[i] === "}") {
                    i++;
                    return;
                }
                for (;;) {
                    ws();
                    if (text[i] !== '"') {
                        fail("Expected a property name in double quotes");
                    }
                    string();
                    ws();
                    if (text[i] !== ":") {
                        fail("Expected ':' after the property name");
                    }
                    i++;
                    value();
                    ws();
                    if (text[i] === ",") {
                        i++;
                        continue;
                    }
                    if (text[i] === "}") {
                        i++;
                        return;
                    }
                    fail("Expected ',' or '}'");
                }
            }
            if (c === "[") {
                i++;
                ws();
                if (text[i] === "]") {
                    i++;
                    return;
                }
                for (;;) {
                    value();
                    ws();
                    if (text[i] === ",") {
                        i++;
                        continue;
                    }
                    if (text[i] === "]") {
                        i++;
                        return;
                    }
                    fail("Expected ',' or ']'");
                }
            }
            if (c === '"') {
                return string();
            }
            number.lastIndex = i;
            var m = number.exec(text);
            if (m) {
                i += m[0].length;
                return;
            }
            var words = ["true", "false", "null"];
            for (var w = 0; w < words.length; w++) {
                if (text.startsWith(words[w], i)) {
                    i += words[w].length;
                    return;
                }
            }
            fail("Unexpected '" + c + "'");
        }
        try {
            value();
            ws();
            if (i < n) {
                fail("Unexpected text after the end");
            }
            return null;
        } catch (e) {
            if (e && typeof e.pos === "number") {
                return e;
            }
            throw e;
        }
    }

    // { ok: true } or { ok: false, message, line, col } (line and col from 1, when known)
    function validate(text) {
        if (text.trim() === "") {
            return { ok: true, empty: true };
        }
        try {
            JSON.parse(text);
            return { ok: true };
        } catch (e) {
            var found = locate(text);
            if (!found) {
                return { ok: false, message: String(e.message || e) };
            }
            var before = text.slice(0, found.pos);
            return { ok: false, message: found.message, line: before.split("\n").length, col: before.length - before.lastIndexOf("\n") };
        }
    }

    function insert(ta, text) {
        // keeps the undo stack; falls back to a direct edit if the command is refused
        if (!document.execCommand("insertText", false, text)) {
            ta.setRangeText(text, ta.selectionStart, ta.selectionEnd, "end");
            ta.dispatchEvent(new Event("input", { bubbles: true }));
        }
    }

    function attach(ta, options) {
        options = options || {};
        var wrap = document.createElement("div");
        wrap.className = "jsonEditor";
        var gutter = document.createElement("div");
        gutter.className = "jsonEditor-gutter";
        var area = document.createElement("div");
        area.className = "jsonEditor-area";
        var pre = document.createElement("pre");
        pre.className = "jsonEditor-highlight";
        pre.setAttribute("aria-hidden", "true");

        ta.parentNode.insertBefore(wrap, ta);
        wrap.appendChild(gutter);
        wrap.appendChild(area);
        area.appendChild(pre);
        area.appendChild(ta);
        ta.classList.add("jsonEditor-input");
        ta.setAttribute("wrap", "off");
        ta.setAttribute("spellcheck", "false");
        ta.setAttribute("autocomplete", "off");
        ta.setAttribute("autocapitalize", "off");

        var lastResult = { ok: true };

        function syncScroll() {
            pre.scrollTop = ta.scrollTop;
            pre.scrollLeft = ta.scrollLeft;
            gutter.scrollTop = ta.scrollTop;
        }

        function refresh() {
            var text = ta.value;
            lastResult = validate(text);
            // the trailing newline gives the last line its height when the text ends with one
            pre.innerHTML = highlight(text) + "\n";
            var count = text.split("\n").length;
            var numbers = "";
            for (var i = 1; i <= count; i++) {
                numbers += '<div class="' + (!lastResult.ok && lastResult.line === i ? "jsonEditor-errorLine" : "") + '">' + i + "</div>";
            }
            gutter.innerHTML = numbers;
            wrap.classList.toggle("jsonEditor-invalid", !lastResult.ok);
            syncScroll();
            if (options.onValidate) {
                options.onValidate(lastResult);
            }
        }

        function lineStart(pos) {
            return ta.value.lastIndexOf("\n", pos - 1) + 1;
        }

        function indentSelection(outdent) {
            var start = lineStart(ta.selectionStart);
            var end = ta.selectionEnd;
            var lines = ta.value.slice(start, end).split("\n");
            var changed = lines
                .map(function (line) {
                    if (!outdent) {
                        return INDENT + line;
                    }
                    return line.indexOf(INDENT) === 0 ? line.slice(INDENT.length) : line.replace(/^\s/, "");
                })
                .join("\n");
            ta.setSelectionRange(start, end);
            insert(ta, changed);
            ta.setSelectionRange(start, start + changed.length);
        }

        function onKeydown(ev) {
            var start = ta.selectionStart;
            var end = ta.selectionEnd;
            var value = ta.value;
            if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
                ev.preventDefault();
                if (options.onSubmit) {
                    options.onSubmit();
                }
                return;
            }
            if (ev.ctrlKey || ev.metaKey || ev.altKey) {
                return;
            }
            if (ev.key === "Tab") {
                ev.preventDefault();
                if (ev.shiftKey || start !== end) {
                    indentSelection(ev.shiftKey);
                } else {
                    insert(ta, INDENT);
                }
                return;
            }
            if (ev.key === "Enter") {
                ev.preventDefault();
                var indent = /^[ \t]*/.exec(value.slice(lineStart(start), start))[0];
                var before = value.charAt(start - 1);
                var after = value.charAt(end);
                if ((before === "{" && after === "}") || (before === "[" && after === "]")) {
                    insert(ta, "\n" + indent + INDENT + "\n" + indent);
                    var caret = start + 1 + indent.length + INDENT.length;
                    ta.setSelectionRange(caret, caret);
                } else if (before === "{" || before === "[") {
                    insert(ta, "\n" + indent + INDENT);
                } else {
                    insert(ta, "\n" + indent);
                }
                return;
            }
            if (start === end) {
                var next = value.charAt(start);
                // typing a closer that is already there just steps over it
                if ((ev.key === "}" || ev.key === "]" || ev.key === '"') && next === ev.key && !(ev.key === '"' && value.charAt(start - 1) === "\\")) {
                    ev.preventDefault();
                    ta.setSelectionRange(start + 1, start + 1);
                    return;
                }
                if (CLOSERS[ev.key] && (next === "" || /[\s,\]}:]/.test(next)) && !(ev.key === '"' && value.charAt(start - 1) === "\\")) {
                    ev.preventDefault();
                    insert(ta, ev.key + CLOSERS[ev.key]);
                    ta.setSelectionRange(start + 1, start + 1);
                    return;
                }
                if (ev.key === "Backspace" && CLOSERS[value.charAt(start - 1)] === next && next !== "") {
                    ev.preventDefault();
                    ta.setSelectionRange(start - 1, start + 1);
                    insert(ta, "");
                    return;
                }
            }
        }

        ta.addEventListener("input", refresh);
        ta.addEventListener("scroll", syncScroll);
        ta.addEventListener("keydown", onKeydown);
        // a manual resize of the textarea changes the area's height
        if (global.ResizeObserver) {
            new ResizeObserver(syncScroll).observe(ta);
        }
        refresh();

        return {
            refresh: refresh,
            check: function () {
                return lastResult;
            },
            setValue: function (text) {
                ta.value = text;
                refresh();
            },
            // pretty-prints when the text is valid; returns whether it was
            format: function () {
                var text = ta.value;
                if (text.trim() === "") {
                    return true;
                }
                try {
                    ta.value = JSON.stringify(JSON.parse(text), null, INDENT);
                } catch (e) {
                    refresh();
                    return false;
                }
                refresh();
                return true;
            },
        };
    }

    global.JsonEditor = { attach: attach, validate: validate, highlight: highlight, locate: locate };
})(this);
