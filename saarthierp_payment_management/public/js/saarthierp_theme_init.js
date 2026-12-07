// Runs before first paint (external file: the page allows no inline script). Applies the stored theme preference.
(function () {
	try {
		var p = window.localStorage.getItem("saarthierp.theme");
		var dark = p === "dark" || ((!p || p === "system") && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
		document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
	} catch (e) {
		/* storage blocked: the application applies the server-side preference */
	}
})();
