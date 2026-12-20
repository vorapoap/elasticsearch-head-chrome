// Sets the colour theme and the text size before the page paints.
// Theme: light unless the user picked dark with the header button.
// Size: 100% unless the user changed it with the A- / A+ buttons. It sets the
// CSS variable --fs, which theme.css multiplies every font size by, so a
// smaller size shows more indices and rows on the same screen. Not CSS zoom:
// the widgets place their menus with jQuery offsets, which zoom throws off.
// Both are stored here in localStorage and changed from app.js (ui.Header).
(function (global) {
    var SIZES = [70, 80, 90, 100, 110, 125, 150];

    function read(key) {
        try {
            return localStorage.getItem(key);
        } catch (e) {
            return null;
        }
    }
    function write(key, value) {
        try {
            localStorage.setItem(key, value);
        } catch (e) {}
    }
    function size() {
        var n = Number(read("meh-zoom"));
        return SIZES.indexOf(n) === -1 ? 100 : n;
    }
    function applySize(n) {
        document.documentElement.style.setProperty("--fs", String(n / 100));
        document.documentElement.setAttribute("data-zoom", String(n));
    }

    document.documentElement.setAttribute("data-theme", read("meh-theme") === "dark" ? "dark" : "light");
    applySize(size());

    global.MehTheme = {
        toggleDark: function () {
            var next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
            document.documentElement.setAttribute("data-theme", next);
            write("meh-theme", next);
            return next;
        },
        size: size,
        // step is -1 (smaller), +1 (larger) or 0 (back to 100%); returns the new size
        resize: function (step) {
            var i = SIZES.indexOf(size()) + step;
            var next = step === 0 ? 100 : SIZES[Math.max(0, Math.min(SIZES.length - 1, i))];
            write("meh-zoom", String(next));
            applySize(next);
            return next;
        },
    };
})(this);
