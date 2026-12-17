// Count KPI figures up (or down) to their new value whenever the filters
// change. Only the numbers inside the existing text node are rewritten, so
// React keeps ownership of the element and later updates still land.
(function () {
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var NUM = /\d[\d,]*(?:\.\d+)?/g;

  function nums(s) { return (s.match(NUM) || []).map(function (n) { return parseFloat(n.replace(/,/g, "")); }); }

  function animate(node, from) {
    var target = node.nodeValue;
    var to = nums(target);
    if (!to.length || reduce) return;
    var start = nums(from || "");
    if (start.length !== to.length) start = to.map(function () { return 0; });
    var t0 = performance.now(), dur = 700;
    node._target = target;
    function frame(now) {
      if (node._target !== target) return;          // a newer value took over
      var p = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - p, 3), i = 0;
      var text = p < 1 ? target.replace(NUM, function (m) {
        var v = start[i] + (to[i] - start[i]) * e; i++;
        var dp = (m.split(".")[1] || "").length;
        return v.toLocaleString("en-AU", { minimumFractionDigits: dp, maximumFractionDigits: dp });
      }) : target;
      node._written = text;
      node.nodeValue = text;
      if (p < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  function isKpi(node) { var p = node.parentNode; return p && p.classList && p.classList.contains("kpi-value"); }

  new MutationObserver(function (muts) {
    muts.forEach(function (m) {
      if (m.type === "characterData" && isKpi(m.target)) {
        if (m.target.nodeValue === m.target._written) return;   // our own frame
        animate(m.target, m.oldValue);
      } else if (m.type === "childList") {
        m.addedNodes.forEach(function (n) {
          if (n.nodeType === 3 && isKpi(n)) animate(n, "");
          else if (n.querySelectorAll) n.querySelectorAll(".kpi-value").forEach(function (el) {
            if (el.firstChild && el.firstChild.nodeType === 3) animate(el.firstChild, "");
          });
        });
      }
    });
  }).observe(document.documentElement, { subtree: true, childList: true, characterData: true, characterDataOldValue: true });
})();

// Section nav: the pill for the section on screen turns white as you scroll.
(function () {
  function init() {
    var nav = document.getElementById("tca-nav");
    if (!nav) { return setTimeout(init, 300); }
    var links = Array.prototype.slice.call(nav.querySelectorAll("a"));
    var ids = links.map(function (a) { return a.getAttribute("href").slice(1); });
    var lastId = null;
    function setActive(id) {
      links.forEach(function (a) { a.classList.toggle("is-active", a.getAttribute("href") === "#" + id); });
      // On a phone the nav scrolls sideways: keep the current section's pill in view.
      if (id !== lastId && nav.scrollWidth > nav.clientWidth) {
        var a = nav.querySelector('a[href="#' + id + '"]');
        if (a) {
          var shift = a.getBoundingClientRect().left - nav.getBoundingClientRect().left - 16;
          nav.scrollTo({ left: Math.max(0, nav.scrollLeft + shift) });
        }
      }
      lastId = id;
    }
    function onScroll() {
      var current = ids[0];
      ids.forEach(function (id) {
        var el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top < window.innerHeight * 0.35) { current = id; }
      });
      if (window.innerHeight + window.scrollY >= document.body.scrollHeight - 4) { current = ids[ids.length - 1]; }
      setActive(current);
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    links.forEach(function (a) { a.addEventListener("click", function () { setActive(a.getAttribute("href").slice(1)); }); });
    onScroll();
  }
  if (document.readyState === "loading") { document.addEventListener("DOMContentLoaded", init); } else { init(); }
})();

// Phone charts: the server's first guess comes from the user agent (data-phone
// on .tca-frame). Here the real width decides, and stays right when a phone
// rotates or a desktop window is narrowed. Changing the "vw" store redraws the
// charts in their phone or desktop layout.
(function () {
  var PHONE_PX = 720, current = null, timer = null;
  function check() {
    var frame = document.querySelector(".tca-frame");
    var dc = window.dash_clientside;
    if (!frame || !dc || !dc.set_props) { return setTimeout(check, 300); }
    if (current === null) { current = frame.getAttribute("data-phone") === "1"; }
    var phone = window.innerWidth < PHONE_PX;
    if (phone !== current) {
      current = phone;
      frame.setAttribute("data-phone", phone ? "1" : "0");
      dc.set_props("vw", { data: phone });
    }
  }
  window.addEventListener("resize", function () { clearTimeout(timer); timer = setTimeout(check, 250); });
  window.addEventListener("orientationchange", function () { setTimeout(check, 300); });
  if (document.readyState === "loading") { document.addEventListener("DOMContentLoaded", check); } else { check(); }
})();

// Charts keep a fixed height, so Plotly does not follow window resizes by
// itself. Re-fit every chart to its card after a resize or rotation, and once
// more after the server has sent the phone or desktop version of the charts.
(function () {
  var timer = null;
  function fit() {
    if (!window.Plotly) { return; }
    document.querySelectorAll(".tca-page .js-plotly-plot").forEach(function (gd) {
      if (gd._fullLayout && Math.abs(gd._fullLayout.width - gd.parentElement.clientWidth) > 2) {
        window.Plotly.Plots.resize(gd);
      }
    });
  }
  function soon() {
    clearTimeout(timer);
    timer = setTimeout(function () { fit(); setTimeout(fit, 1200); setTimeout(fit, 3000); }, 300);
  }
  window.addEventListener("resize", soon);
  window.addEventListener("orientationchange", soon);
})();
