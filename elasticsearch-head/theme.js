// Sets the colour theme before the page paints. Light unless the user picked
// dark with the header button (app.js, ui.Header), which stores the choice here.
(function () {
    var theme = "light";
    try {
        if (localStorage.getItem("meh-theme") === "dark") {
            theme = "dark";
        }
    } catch (e) {}
    document.documentElement.setAttribute("data-theme", theme);
})();
