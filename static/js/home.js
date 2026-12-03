(function () {
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // Compteur du bandeau : vrai nombre de paiements sandbox réussis
  var el = document.getElementById("sx-count");
  if (el) {
    var target = parseInt(el.getAttribute("data-n"), 10) || 0;
    var fmt = function (n) { return n.toLocaleString("fr-FR"); };
    if (reduce || target === 0) { el.textContent = fmt(target); }
    else {
      var t0 = null;
      var step = function (t) {
        if (!t0) t0 = t;
        var k = Math.min((t - t0) / 1200, 1);
        el.textContent = fmt(Math.round(target * (1 - Math.pow(1 - k, 3))));
        if (k < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    }
  }
  // Apparition douce des sections
  var items = document.querySelectorAll(".sx-reveal");
  if (!("IntersectionObserver" in window) || reduce) { items.forEach(function (i) { i.classList.add("in"); }); return; }
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
  }, { threshold: 0.12 });
  items.forEach(function (i) { io.observe(i); });
  // Menu mobile : fermer au clic sur un lien
  document.querySelectorAll(".sx-sheet a").forEach(function (a) {
    a.addEventListener("click", function () { var d = document.querySelector(".sx-burger"); if (d) d.open = false; });
  });
})();
