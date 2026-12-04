/* INDPNS Pay — script central (toutes les pages). Amélioration progressive : le site reste utilisable sans JavaScript. */
(function () {
  "use strict";
  var d = document;
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* 1. Apparition douce des sections (.sx-reveal) */
  var items = d.querySelectorAll(".sx-reveal");
  if (items.length) {
    if (!("IntersectionObserver" in window) || reduce) {
      items.forEach(function (i) { i.classList.add("in"); });
    } else {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
      }, { threshold: 0.12 });
      items.forEach(function (i) { io.observe(i); });
    }
  }

  /* 2. Menu mobile public : fermer au clic sur un lien ou sur Échap */
  var burger = d.querySelector(".sx-burger");
  if (burger) {
    d.querySelectorAll(".sx-sheet a").forEach(function (a) { a.addEventListener("click", function () { burger.open = false; }); });
  }

  /* 3. Menus déroulants de l'espace connecté (<details class="ap-dd">) : un seul ouvert, fermeture au clic extérieur */
  var dds = d.querySelectorAll("details.ap-dd");
  d.addEventListener("click", function (e) {
    dds.forEach(function (dd) { if (dd.open && !dd.contains(e.target)) dd.open = false; });
  });
  dds.forEach(function (dd) {
    dd.addEventListener("toggle", function () {
      if (dd.open) dds.forEach(function (o) { if (o !== dd) o.open = false; });
    });
  });

  /* 4. Tiroir latéral mobile de l'espace connecté */
  var toggle = d.getElementById("ap-toggle");
  if (toggle) {
    d.querySelectorAll(".ap-side a").forEach(function (a) { a.addEventListener("click", function () { toggle.checked = false; }); });
    var label = d.querySelector(".ap-burger");
    if (label) label.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle.checked = !toggle.checked; } });
  }
  d.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    if (burger && burger.open) burger.open = false;
    if (toggle && toggle.checked) toggle.checked = false;
    dds.forEach(function (dd) { dd.open = false; });
  });

  /* 5. Bouton « Copier » sur les blocs de code */
  function copy(text, btn) {
    var done = function () { var t = btn.textContent; btn.textContent = "Copié ✓"; setTimeout(function () { btn.textContent = t; }, 1600); };
    if (navigator.clipboard && window.isSecureContext) { navigator.clipboard.writeText(text).then(done, done); return; }
    var ta = d.createElement("textarea"); ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
    d.body.appendChild(ta); ta.select(); try { d.execCommand("copy"); } catch (err) {} d.body.removeChild(ta); done();
  }
  d.querySelectorAll(".code:not(.nocopy)").forEach(function (code) {
    var wrap = d.createElement("div"); wrap.className = "code-wrap";
    code.parentNode.insertBefore(wrap, code); wrap.appendChild(code);
    var btn = d.createElement("button"); btn.type = "button"; btn.className = "copy-btn"; btn.textContent = "Copier";
    btn.setAttribute("aria-label", "Copier le contenu du bloc de code");
    btn.addEventListener("click", function () { copy(code.innerText, btn); });
    wrap.appendChild(btn);
  });
})();
