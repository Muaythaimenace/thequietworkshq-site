(function () {
  "use strict";
  var me = document.currentScript;
  var ROOT = me.getAttribute("data-root") || "";
  var PREVIEW = !!me.getAttribute("data-preview");
  var LPRE = me.getAttribute("data-lang-pre") || "";
  var TT = window.QW_T || {};
  function T(s, kw) { var t = TT[s] || s; for (var k in (kw || {})) t = t.split("{" + k + "}").join(kw[k]); return t; }
  /* remember a language the visitor picks, so the automatic switch never overrides it */
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("[data-set-lang]");
    if (a) try { localStorage.setItem("qwLang", a.getAttribute("data-set-lang")); } catch (x) {}
  });
  var $ = function (s, el) { return (el || document).querySelector(s); };
  var $$ = function (s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); };
  function href(u) { return ROOT + u + (PREVIEW && /\/$/.test(u) ? "index.html" : ""); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  /* mobile menu */
  var mb = $("[data-menu]"), nav = $(".nav");
  if (mb) mb.addEventListener("click", function () {
    var o = nav.classList.toggle("open"); mb.setAttribute("aria-expanded", o);
  });

  /* YouTube facades (home hero, Shorts) */
  $$("[data-yt]").forEach(function (el) {
    el.addEventListener("click", function () {
      if (el.querySelector("iframe")) return;
      var id = el.getAttribute("data-yt");
      var f = document.createElement("iframe");
      f.src = "https://www.youtube-nocookie.com/embed/" + id + "?autoplay=1&rel=0&playsinline=1";
      f.title = (el.querySelector("img") || {}).alt || "Video";
      f.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share";
      f.allowFullscreen = true;
      el.innerHTML = ""; el.appendChild(f);
    });
  });

  /* chapter links seek the article player */
  var player = $("[data-player]");
  $$("[data-seek]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      if (!player) return;
      e.preventDefault();
      var t = +a.getAttribute("data-seek");
      function cmd(func, args) { player.contentWindow.postMessage(JSON.stringify({ event: "command", func: func, args: args || [] }), "*"); }
      cmd("seekTo", [t, true]); cmd("playVideo");
      player.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  });

  /* search */
  var index = null, loading = null;
  function loadIndex() {
    if (index) return Promise.resolve(index);
    if (!loading) loading = fetch(ROOT + LPRE + "search-index.json").then(function (r) { return r.json(); }).then(function (d) { index = d; return d; });
    return loading;
  }
  var WORDSEP = /[\s.,;:!?"'()\u201c\u201d\u00ab\u00bb\u00bf\u00a1\u3001\u3002\u30fb\u300c\u300d-]+/;
  function norm(s) { return (s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, ""); }
  function search(q) {
    var terms = norm(q).split(WORDSEP).filter(function (t) { return t.length > 1; });
    if (!terms.length) return [];
    return index.map(function (it) {
      var t = norm(it.t), k = norm(it.k + " " + it.d), c = norm(it.c + " " + it.s), score = 0, all = true;
      terms.forEach(function (w) {
        var hit = 0;
        if (t.indexOf(w) > -1) hit += 6;
        if (c.indexOf(w) > -1) hit += 4;
        if (k.indexOf(w) > -1) hit += 2;
        if (!hit) all = false;
        score += hit;
      });
      return { it: it, score: all ? score : score / 3 };
    }).filter(function (r) { return r.score > 1; }).sort(function (a, b) { return b.score - a.score || (a.it.dt < b.it.dt ? 1 : -1); });
  }
  function hl(text, q) {
    var out = esc(text);
    norm(q).split(WORDSEP).filter(function (t) { return t.length > 2; }).forEach(function (w) {
      out = out.replace(new RegExp("(" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig"), "<mark>$1</mark>");
    });
    return out;
  }
  function row(it, q) {
    return '<a class="sr-item" href="' + href(it.u) + '">' + (it.i ? '<img src="' + ROOT + it.i + '" alt="" width="112" height="63" loading="lazy">' : "") +
      "<div><strong>" + hl(it.t, q) + "</strong><span>" + esc(it.c) + (it.s ? " · " + esc(it.s) : "") + " · " + esc(it.dd) + (it.v ? " · " + esc(T("{d} video", { d: it.vd })) : "") + "</span></div></a>";
  }
  var ov = $("[data-search-overlay]"), sin = $("[data-search-input]"), sres = $("[data-search-results]");
  function renderOverlay() {
    var q = sin.value.trim();
    loadIndex().then(function () {
      if (!q) {
        sres.innerHTML = '<p class="sr-head">' + esc(T("Newest")) + '</p>' + index.slice(0, 5).map(function (it) { return row(it, ""); }).join("");
        return;
      }
      var r = search(q).slice(0, 8);
      sres.innerHTML = r.length ? r.map(function (x) { return row(x.it, q); }).join("") :
        '<p class="sr-empty">' + esc(T("No matches for “{q}”.", { q: q })) + ' <a href="' + href(LPRE + "ask/") + '">' + esc(T("Ask us to explain it")) + '</a>.</p>';
    });
  }
  function openSearch() { ov.hidden = false; document.body.style.overflow = "hidden"; sin.focus(); renderOverlay(); }
  function closeSearch() { ov.hidden = true; document.body.style.overflow = ""; }
  $$("[data-open-search]").forEach(function (b) { b.addEventListener("click", openSearch); });
  if (ov) {
    $("[data-close-search]").addEventListener("click", closeSearch);
    ov.addEventListener("click", function (e) { if (e.target === ov) closeSearch(); });
    sin.addEventListener("input", renderOverlay);
    $("[data-search-form]").addEventListener("submit", function (e) {
      e.preventDefault();
      var first = $(".sr-item", sres);
      if (first) location.href = first.getAttribute("href");
    });
  }
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && ov && !ov.hidden) closeSearch();
    if ((e.key === "/" || (e.key === "k" && (e.metaKey || e.ctrlKey))) && ov && ov.hidden && !/input|textarea|select/i.test(document.activeElement.tagName)) { e.preventDefault(); openSearch(); }
  });
  /* hero search: open overlay results in place on the same site */
  var hs = $("[data-hero-search]");
  if (hs) hs.addEventListener("submit", function (e) {
    e.preventDefault();
    var q = hs.q.value.trim();
    location.href = href(LPRE + "search/") + (q ? "?q=" + encodeURIComponent(q) : "");
  });

  /* search page */
  var pr = $("[data-page-results]");
  if (pr) {
    var form = $("[data-page-search]"), cnt = $("[data-page-count]");
    var q0 = new URLSearchParams(location.search).get("q") || "";
    form.q.value = q0;
    var run = function () {
      var q = form.q.value.trim();
      loadIndex().then(function () {
        var list = q ? search(q).map(function (r) { return r.it; }) : index;
        cnt.textContent = q ? T(list.length === 1 ? "{n} result for “{q}”" : "{n} results for “{q}”", { n: list.length, q: q }) : T("Everything, newest first");
        pr.innerHTML = list.map(function (it) {
          return '<article class="card"><a class="card-link" href="' + href(it.u) + '">' + (it.i ? '<div class="thumb"><img src="' + ROOT + it.i + '" alt="" width="640" height="360" loading="lazy">' + (it.v ? '<span class="dur">' + esc(it.vd) + "</span>" : "") + "</div>" : "") +
            '<div class="card-body"><p class="eyebrow">' + esc(it.c) + (it.s ? " · " + esc(it.s) : "") + "</p><h3>" + hl(it.t, q) + '</h3><p class="card-desc">' + hl(it.d, q) + '</p><p class="meta">' + esc(it.dd) + " · " + esc(T("{m} min read", { m: it.m })) + "</p></div></a></article>";
        }).join("") || '<p class="empty">' + esc(T("Nothing yet.")) + ' <a href="' + href(LPRE + "ask/") + '">' + esc(T("Ask us to explain it")) + "</a> " + esc(T("and it could be our next video.")) + "</p>";
      });
    };
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      history.replaceState(null, "", "?q=" + encodeURIComponent(form.q.value.trim()));
      run();
    });
    form.q.addEventListener("input", run);
    run();
  }

  /* blog filters */
  var br = $("[data-browse]");
  if (br) {
    var list = $("[data-list]"), cells = $$(".cell", list), fq = $("[data-filter-q]"), sortSel = $("[data-sort]");
    var countEl = $("[data-count]"), emptyEl = $("[data-empty]");
    var st = { cat: "", sub: "", q: "" };
    var h = new URLSearchParams(location.hash.slice(1));
    st.cat = h.get("topic") || ""; st.sub = h.get("sub") || ""; st.q = h.get("q") || ""; fq.value = st.q;
    function apply() {
      var n = 0, q = norm(st.q).trim();
      cells.forEach(function (c) {
        var card = c.firstElementChild;
        var ok = (!st.cat || card.getAttribute("data-cat") === st.cat) && (!st.sub || card.getAttribute("data-sub") === st.sub) &&
          (!q || q.split(/\s+/).every(function (w) { return c.getAttribute("data-text").indexOf(w) > -1; }));
        c.hidden = !ok; if (ok) n++;
      });
      countEl.textContent = T(n === 1 ? "{n} story" : "{n} stories", { n: n });
      emptyEl.hidden = n > 0;
      $$("[data-cat]", br).forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-cat") === st.cat); });
      $$("[data-sub-chips]", br).forEach(function (u) {
        u.hidden = u.getAttribute("data-sub-chips") !== st.cat;
        $$("[data-sub]", u).forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-sub") === st.sub); });
      });
      var p = new URLSearchParams();
      if (st.cat) p.set("topic", st.cat); if (st.sub) p.set("sub", st.sub); if (st.q) p.set("q", st.q);
      history.replaceState(null, "", p.toString() ? "#" + p.toString() : location.pathname + location.search);
    }
    $$("[data-cat]", br).forEach(function (b) { b.addEventListener("click", function () { st.cat = b.getAttribute("data-cat"); st.sub = ""; apply(); }); });
    $$("[data-sub]", br).forEach(function (b) { b.addEventListener("click", function () { st.sub = b.getAttribute("data-sub"); apply(); }); });
    fq.addEventListener("input", function () { st.q = fq.value; apply(); });
    sortSel.addEventListener("change", function () {
      var v = sortSel.value;
      cells.sort(function (a, b) {
        if (v === "quick") return a.getAttribute("data-min") - b.getAttribute("data-min");
        var d = a.getAttribute("data-date") < b.getAttribute("data-date") ? -1 : 1;
        return v === "old" ? d : -d;
      }).forEach(function (c) { list.appendChild(c); });
    });
    apply();
  }

  /* ask form -> Web3Forms (falls back to mailto) */
  $$("[data-ask-form]").forEach(function (f) {
    var st = $(".ask-status", f), btn = $("button[type=submit]", f);
    function say(msg, ok) { st.hidden = false; st.textContent = msg; st.className = "ask-status " + (ok ? "ok" : "err"); }
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      var q = f.q.value.trim(); if (!q) return;
      var n = f.n.value.trim(), to = f.getAttribute("data-email");
      if (f._honey && f._honey.value) return;
      btn.disabled = true; btn.textContent = T("Sending...");
      fetch("https://api.web3forms.com/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({ access_key: f.getAttribute("data-key"), subject: "Website question: " + q.slice(0, 60), from_name: "The Quiet Works website", question: q, name: n || "(not given)", page: location.href, botcheck: false })
      }).then(function (r) { return r.json().then(function (j) { if (!r.ok || String(j.success) !== "true") throw new Error(j.message || "failed"); }); })
        .then(function () { f.q.value = ""; f.n.value = ""; say(T("Thanks! Your question is in. The best ones become videos."), true); })
        .catch(function () {
          say(T("Sorry, that didn't go through. You can email it to {to} instead.", { to: to }), false);
          var a = document.createElement("a");
          a.href = "mailto:" + to + "?subject=" + encodeURIComponent("Question: " + q.slice(0, 70)) + "&body=" + encodeURIComponent(q + (n ? "\n\nFrom: " + n : ""));
          a.textContent = " " + T("Open email");
          st.appendChild(a);
        })
        .then(function () { btn.disabled = false; btn.textContent = T("Send my question"); });
    });
  });

  /* weekly email -> Kit */
  $$("[data-news-form]").forEach(function (f) {
    var st = f.parentNode.querySelector(".news-status"), btn = $("button", f);
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      btn.disabled = true; btn.textContent = "...";
      fetch(f.action, { method: "POST", body: new FormData(f), headers: { "Accept": "application/json" } })
        .then(function (r) { return r.json(); })
        .then(function (j) {
          st.hidden = false;
          if (j.status === "success") { f.hidden = true; st.textContent = T("Almost done! Check your inbox and click the confirm link."); }
          else { st.textContent = (j.errors && j.errors.messages && j.errors.messages[0]) || T("That didn't work. Please try again."); }
        })
        .catch(function () { st.hidden = false; st.textContent = T("That didn't work. Please try again."); })
        .then(function () { btn.disabled = false; btn.textContent = T("Subscribe"); });
    });
  });

  /* share */
  $$("[data-share]").forEach(function (s) {
    var url = s.getAttribute("data-url"), title = s.getAttribute("data-title");
    var ns = $("[data-native-share]", s);
    if (navigator.share && ns) { ns.hidden = false; ns.addEventListener("click", function () { navigator.share({ title: title, url: url }).catch(function () {}); }); }
    var cp = $("[data-copy]", s);
    if (cp) cp.addEventListener("click", function () {
      (navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject()).then(function () {
        cp.setAttribute("aria-label", T("Link copied")); cp.title = T("Link copied"); cp.style.borderColor = "#FFB122";
      }).catch(function () { prompt(T("Copy this link:"), url); });
    });
  });

  /* table of contents highlight */
  var tocLinks = $$(".toc a");
  if (tocLinks.length && "IntersectionObserver" in window) {
    var map = {};
    tocLinks.forEach(function (a) { var t = document.getElementById(a.getAttribute("href").slice(1)); if (t) map[t.id] = a; });
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (e.isIntersecting) { tocLinks.forEach(function (a) { a.classList.remove("on"); }); if (map[e.target.id]) map[e.target.id].classList.add("on"); }
      });
    }, { rootMargin: "-20% 0px -70% 0px" });
    Object.keys(map).forEach(function (id) { io.observe(document.getElementById(id)); });
  }
})();
