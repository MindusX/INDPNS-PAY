/* Accueil : compteur du bandeau (le reste — apparition des sections, menu mobile — est dans site.js) */
(function () {
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var el = document.getElementById("sx-count");
  if (!el) return;
  var target = parseInt(el.getAttribute("data-n"), 10) || 0;
  var fmt = function (n) { return n.toLocaleString("fr-FR"); };
  if (reduce || target === 0) { el.textContent = fmt(target); return; }
  var t0 = null;
  var step = function (t) {
    if (!t0) t0 = t;
    var k = Math.min((t - t0) / 1200, 1);
    el.textContent = fmt(Math.round(target * (1 - Math.pow(1 - k, 3))));
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
})();
