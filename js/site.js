(function () {
  "use strict";
  var me = document.currentScript;
  var ROOT = me.getAttribute("data-root") || "";
  var PREVIEW = !!me.getAttribute("data-preview");
  var LPRE = me.getAttribute("data-lang-pre") || "";
  var TT = window.QW_T || {};
  function T(s, kw) { var t = TT[s] || s; for (var k in (kw || {})) t = t.split("{" + k + "}").join(kw[k]); return t; }
  /* Google Analytics 4 events (no-op when GA isn't loaded).
     Privacy rule: events carry only allow-listed public context (story ID, language, page type, placement, video ID,
     numeric offsets, result-count bands, controlled error types). Never search words, form text, names, emails,
     provider error messages or user-entered URLs. See tools/website/EVENTS.md. */
  var GA = window.QW_GA || {};
  var STORY = document.body.getAttribute("data-story") || "";
  var ALLOW = /^(story_id|dest_story_id|placement|link_location|link_url|link_type|video_id|video_type|platform|seconds|chapter|percent_scrolled|engagement_seconds|results_band|results_count|search_location|form_name|error_type|method|content_type|item_id|language_from|language_to|source_id|source_position)$/;
  function track(name, p) {
    try {
      if (!window.gtag) return;
      var q = {}, k; p = p || {};
      if (STORY && !p.story_id) p.story_id = STORY;
      for (k in p) if (ALLOW.test(k) && p[k] !== undefined && p[k] !== "") q[k] = p[k];
      /* page context on every event: the Google tag can ignore the parameters of the on-page config command */
      if (GA.content_group) q.content_group = GA.content_group;
      if (GA.content_language) q.content_language = GA.content_language;
      if (GA.debug_mode) q.debug_mode = true;
      window.gtag("event", name, q);
    } catch (x) {}
  }
  function band(n) { return n === 0 ? "0" : n === 1 ? "1" : "2+"; }
  function where(el) {
    if (el.closest("header")) return "header";
    if (el.closest("footer")) return "footer";
    if (el.closest(".search-overlay")) return "search";
    if (el.closest("[data-share]")) return "share";
    var s = el.closest("section[class], div[class]");
    return (GA.content_group || "page") + (s ? ":" + s.className.split(" ")[0] : "");
  }
  function ytId(u) { var m = /[?&]v=([\w-]{11})/.exec(u) || /(?:youtu\.be|shorts|embed)\/([\w-]{11})/.exec(u); return m ? m[1] : ""; }
  var SOCIAL = { "instagram.com": "Instagram", "tiktok.com": "TikTok", "facebook.com": "Facebook", "pinterest.com": "Pinterest", "x.com": "X", "twitter.com": "X" };
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href]");
    if (!a) return;
    /* remember a language the visitor picks, so the automatic switch never overrides it */
    if (a.hasAttribute("data-set-lang")) {
      var to = a.getAttribute("data-set-lang");
      try { localStorage.setItem("qwLang", to); } catch (x) {}
      if (to !== (GA.content_language || "")) track("language_switch", { language_from: GA.content_language, language_to: to, method: "menu" });
      return;
    }
    if (a.hasAttribute("data-seek") || a.closest("[data-share]")) return; /* tracked by their own handlers */
    /* evidence: a source in the list, or a cited link inside the story text */
    if (a.closest("#sources") && a.hasAttribute("data-source")) {
      var li = a.closest("li"), pos = li ? Array.prototype.indexOf.call(li.parentNode.children, li) + 1 : 0;
      track("source_click", { source_id: a.getAttribute("data-source"), source_position: pos, link_location: "sources" });
      return;
    }
    if (a.closest(".prose, .facts, .dtable, .steps") && a.hostname && a.hostname !== location.hostname && a.protocol.indexOf("http") === 0) {
      track("source_click", { source_id: a.hostname.replace(/^www\./, ""), link_location: "inline" });
      return;
    }
    var rel = a.closest("[data-related] [data-placement]");
    if (rel && a.hasAttribute("data-dest")) { track("related_story_click", { dest_story_id: a.getAttribute("data-dest"), placement: rel.getAttribute("data-placement") }); return; }
    var u = a.href, host = a.hostname.replace(/^www\./, "");
    if (/(^|\.)youtube\.com$|^youtu\.be$/.test(host)) {
      var vid = ytId(u);
      if (/sub_confirmation=1/.test(u)) track("subscribe_click", { link_url: u, link_location: where(a) });
      else track("youtube_click", { link_url: u, link_type: vid ? "video" : "channel", video_id: vid, link_location: where(a) });
    } else if (a.protocol === "mailto:") {
      track("email_click", { link_url: u.split("?")[0], link_location: where(a) });
    } else {
      for (var d in SOCIAL) if (host === d || host.slice(-d.length - 1) === "." + d) { track("social_click", { platform: SOCIAL[d], link_url: u, link_location: where(a) }); break; }
    }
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
      track("video_play_click", { video_id: id, video_type: el.hasAttribute("data-short") ? "short" : "long", link_location: where(el), story_id: el.getAttribute("data-story") || STORY });
      var f = document.createElement("iframe");
      f.src = "https://www.youtube-nocookie.com/embed/" + id + "?autoplay=1&rel=0&playsinline=1&enablejsapi=1&origin=" + encodeURIComponent(location.origin);
      f.title = (el.querySelector("img") || {}).alt || "Video";
      f.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share";
      f.allowFullscreen = true;
      el.innerHTML = ""; el.appendChild(f);
    });
  });

  /* chapter links (?t=SECONDS on this page) seek the article player in place: no reload, no URL change (no extra page view).
     Without JavaScript the link still works: the page reloads with ?t= and the player is cued there (inline script). */
  var player = $("[data-player]");
  $$("[data-seek]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      if (!player || !player.contentWindow) return;
      var t = parseInt(a.getAttribute("data-seek"), 10), d = +player.getAttribute("data-duration") || 0;
      if (!(t >= 0) || (d && t >= d)) return;
      e.preventDefault();
      track("chapter_click", { video_id: ytId(player.src), seconds: t, chapter: (a.textContent || "").replace(/^\s*\d+:\d+\s*/, "").trim().slice(0, 90) });
      function cmd(func, args) { player.contentWindow.postMessage(JSON.stringify({ event: "command", func: func, args: args || [] }), "*"); }
      cmd("seekTo", [t, true]); cmd("playVideo");
      player.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  });
  /* first opening of the transcript */
  var tr = $("details.transcript");
  if (tr) tr.addEventListener("toggle", function once() { if (tr.open) { track("transcript_open", {}); tr.removeEventListener("toggle", once); } });
  /* in-page jumps (contents, "Check the sources"...): move keyboard focus to the target so the next Tab continues there */
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (!a || a.getAttribute("href").length < 2) return;
    var t = document.getElementById(a.getAttribute("href").slice(1));
    if (!t) return;
    setTimeout(function () { if (!t.hasAttribute("tabindex") && !/^(A|BUTTON|INPUT|TEXTAREA|SELECT|IFRAME)$/.test(t.tagName)) t.setAttribute("tabindex", "-1"); t.focus({ preventScroll: true }); }, 0);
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
  /* site search analytics: whether a search found anything (0 / 1 / 2+ results) and which story was picked.
     The words searched are never sent. One event per settled search (1.5 s after typing stops), deduplicated. */
  var lastQ = "", lastBand = "", qTimer = null;
  function trackSearch(q, n, loc) {
    clearTimeout(qTimer);
    qTimer = setTimeout(function () {
      var k = norm(q).trim();
      if (k.length < 2 || k === lastQ) return;
      lastQ = k; lastBand = band(n);
      track("search_results_seen", { results_band: lastBand, search_location: loc });
    }, 1500);
  }
  document.addEventListener("click", function (e) {
    var r = e.target.closest && e.target.closest(".sr-item, [data-page-results] .card-link");
    if (r) track("search_result_click", { dest_story_id: r.getAttribute("data-dest") || "", results_band: lastBand, search_location: r.closest("[data-page-results]") ? "page" : "overlay" });
  });
  function hl(text, q) {
    var out = esc(text);
    norm(q).split(WORDSEP).filter(function (t) { return t.length > 2; }).forEach(function (w) {
      out = out.replace(new RegExp("(" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig"), "<mark>$1</mark>");
    });
    return out;
  }
  function row(it, q) {
    return '<a class="sr-item" data-dest="' + esc(it.id || "") + '" href="' + href(it.u) + '">' + (it.i ? '<img src="' + ROOT + it.i + '" alt="" width="112" height="63" loading="lazy">' : "") +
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
      var all = search(q), r = all.slice(0, 8);
      trackSearch(q, all.length, "overlay");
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
    location.href = href(LPRE + "search/") + (q ? "#q=" + encodeURIComponent(q) : "");  /* fragment, not query: see search.html */
  });

  /* search page */
  var pr = $("[data-page-results]");
  if (pr) {
    var form = $("[data-page-search]"), cnt = $("[data-page-count]");
    var q0 = new URLSearchParams(location.hash.slice(1)).get("q") || new URLSearchParams(location.search).get("q") || "";
    form.q.value = q0;
    var run = function () {
      var q = form.q.value.trim();
      loadIndex().then(function () {
        var list = q ? search(q).map(function (r) { return r.it; }) : index;
        if (q) trackSearch(q, list.length, "page");
        cnt.textContent = q ? T(list.length === 1 ? "{n} result for “{q}”" : "{n} results for “{q}”", { n: list.length, q: q }) : T("Everything, newest first");
        pr.innerHTML = list.map(function (it) {
          return '<article class="card"><a class="card-link" data-dest="' + esc(it.id || "") + '" href="' + href(it.u) + '">' + (it.i ? '<div class="thumb"><img src="' + ROOT + it.i + '" alt="" width="640" height="360" loading="lazy">' + (it.v ? '<span class="dur">' + esc(it.vd) + "</span>" : "") + "</div>" : "") +
            '<div class="card-body"><p class="eyebrow">' + esc(it.c) + (it.s ? " · " + esc(it.s) : "") + "</p><h3>" + hl(it.t, q) + '</h3><p class="card-desc">' + hl(it.d, q) + '</p><p class="meta">' + esc(it.dd) + " · " + esc(T("{m} min read", { m: it.m })) + "</p></div></a></article>";
        }).join("") || '<p class="empty">' + esc(T("Nothing yet.")) + ' <a href="' + href(LPRE + "ask/") + '">' + esc(T("Ask us to explain it")) + "</a> " + esc(T("and it could be our next video.")) + "</p>";
      });
    };
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      history.replaceState(null, "", "#q=" + encodeURIComponent(form.q.value.trim()));  /* hash-only change: no extra GA page_view (tested live) */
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
      $$("button[data-cat]", br).forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-cat") === st.cat); });
      $$("[data-sub-chips]", br).forEach(function (u) {
        u.hidden = u.getAttribute("data-sub-chips") !== st.cat;
        $$("button[data-sub]", u).forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-sub") === st.sub); });
      });
      var p = new URLSearchParams();
      if (st.cat) p.set("topic", st.cat); if (st.sub) p.set("sub", st.sub); if (st.q) p.set("q", st.q);
      history.replaceState(null, "", p.toString() ? "#" + p.toString() : location.pathname + location.search);
    }
    $$("button[data-cat]", br).forEach(function (b) { b.addEventListener("click", function () { st.cat = b.getAttribute("data-cat"); st.sub = ""; apply(); }); });
    $$("button[data-sub]", br).forEach(function (b) { b.addEventListener("click", function () { st.sub = b.getAttribute("data-sub"); apply(); }); });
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

  /* ask form -> Web3Forms. Without JavaScript the form still POSTs to Web3Forms (never a GET to this page).
     With it: inline validation, one send at a time, 15 s timeout, text kept on failure, success announced.
     generate_lead fires only after Web3Forms confirms success. */
  function post(url, opts, ms) {
    var ctl = window.AbortController ? new AbortController() : null, timer;
    if (ctl) { opts.signal = ctl.signal; timer = setTimeout(function () { ctl.abort(); }, ms); }
    return fetch(url, opts).then(function (r) { clearTimeout(timer); return r; }, function (e) { clearTimeout(timer); throw new Error(e && e.name === "AbortError" ? "timeout" : "network"); });
  }
  $$("[data-ask-form]").forEach(function (f) {
    var st = $(".ask-status", f), btn = $("button[type=submit]", f), qf = f.elements.question, nf = f.elements.name, err = $(".field-err", f), busy = false;
    var label = btn.textContent;
    f.noValidate = true; /* our inline, translated message replaces the browser's bubble; without JS the native "required" check still applies */
    function say(msg, ok) { st.hidden = false; st.textContent = msg; st.className = "ask-status " + (ok ? "ok" : "err"); }
    qf.addEventListener("input", function () { if (qf.value.trim()) { err.hidden = true; qf.removeAttribute("aria-invalid"); } });
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      if (busy) return;
      var q = qf.value.trim(), n = nf.value.trim(), to = f.getAttribute("data-email");
      if (!q) { err.hidden = false; qf.setAttribute("aria-invalid", "true"); qf.focus(); return; }
      if (f.elements.botcheck && f.elements.botcheck.checked) return;
      busy = true; btn.disabled = true; btn.textContent = T("Sending..."); st.hidden = true;
      post("https://api.web3forms.com/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({ access_key: f.elements.access_key.value, subject: "Website question: " + q.slice(0, 60), from_name: "The Quiet Works website", question: q, name: n || "(not given)", language: f.elements.language ? f.elements.language.value : "", page: location.origin + location.pathname, botcheck: false })
      }, 15000).then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok || String(j.success) !== "true") throw new Error("rejected"); }); })
        .then(function () { track("generate_lead", { form_name: "ask_question", link_location: where(f) }); qf.value = ""; nf.value = ""; say(T("Thanks! Your question is in. The best ones become videos."), true); st.focus(); })
        .catch(function (x) {
          var kind = x && /^(timeout|network|rejected)$/.test(x.message) ? x.message : "network";
          track("form_error", { form_name: "ask_question", error_type: kind });
          say(T("Sorry, that didn't go through. You can email it to {to} instead.", { to: to }), false);
          var a = document.createElement("a");
          a.href = "mailto:" + to + "?subject=" + encodeURIComponent("Question: " + q.slice(0, 70)) + "&body=" + encodeURIComponent(q + (n ? "\n\nFrom: " + n : ""));
          a.textContent = " " + T("Open email");
          st.appendChild(a); st.focus();
        })
        .then(function () { busy = false; btn.disabled = false; btn.textContent = label; });
    });
  });

  /* weekly email -> Kit (double opt-in). sign_up = Kit accepted the request; the subscription is confirmed by email later.
     Kit can answer "quarantined" with a url instead of "success": a short "are you human?" check that Kit's own forms
     show in a pop-up. We show the same check (Kit's page in a frame) and count the signup only when Kit's page reports
     "ckjs:guard:confirmed". If anything else goes wrong, the message links to Kit's own page for this form. */
  function kitCheck(url, done) {
    var u;
    try { u = new URL(url, location.href); } catch (e) { return done(false); }
    if (u.protocol !== "https:" || !/(^|\.)(kit|convertkit)\.com$/.test(u.hostname)) return done(false);
    var back = document.activeElement, over = document.createElement("div"), box = document.createElement("div"),
        x = document.createElement("button"), fr = document.createElement("iframe"), ended = false;
    over.className = "kit-check"; box.className = "kit-check-box";
    box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-label", T("Quick check from our email service"));
    x.type = "button"; x.className = "kit-check-close"; x.setAttribute("aria-label", T("Close")); x.textContent = "✕";
    fr.title = T("Quick check from our email service"); fr.src = u.href;
    box.appendChild(x); box.appendChild(fr); over.appendChild(box); document.body.appendChild(over);
    function end(ok) {
      if (ended) return; ended = true;
      window.removeEventListener("message", msg); document.removeEventListener("keydown", key);
      if (over.parentNode) over.parentNode.removeChild(over);
      if (back && back.focus) back.focus();
      done(ok);
    }
    function msg(ev) {
      var d = ev.data;
      if (ev.source !== fr.contentWindow || !d || typeof d !== "object") return;
      if (d.name === "ckjs:guard:confirmed") end(true);
      else if (d.name === "ckjs:guard:size") {
        var h = +d.height, w = +d.width;
        if (h > 0) fr.style.height = Math.min(h, window.innerHeight - 96) + "px";
        if (w > 0) fr.style.width = Math.min(w, window.innerWidth - 32) + "px";
      }
    }
    function key(e) { if (e.key === "Escape") end(false); else if (e.key === "Tab") { e.preventDefault(); (document.activeElement === x ? fr : x).focus(); } }
    window.addEventListener("message", msg); document.addEventListener("keydown", key);
    x.addEventListener("click", function () { end(false); });
    over.addEventListener("click", function (e) { if (e.target === over) end(false); });
    x.focus();
  }
  $$("[data-news-form]").forEach(function (f) {
    var st = f.parentNode.querySelector(".news-status"), btn = $("button", f), busy = false, label = btn.textContent,
        page = f.getAttribute("data-kit-page") || "";
    function idle() { busy = false; btn.disabled = false; btn.textContent = label; }
    function ok() {
      track("sign_up", { method: "newsletter", link_location: where(f) });
      f.hidden = true; st.hidden = false; st.textContent = T("Almost done! Check your inbox and click the confirm link.");
    }
    function fail(kind, text) {
      track("form_error", { form_name: "newsletter", error_type: kind });
      st.hidden = false; st.textContent = text || T("That didn't work. Please try again.");
      if (/^https:\/\//.test(page)) {
        var a = document.createElement("a");
        a.href = page; a.target = "_blank"; a.rel = "noopener"; a.textContent = T("Or sign up on our email page");
        st.appendChild(document.createTextNode(" ")); st.appendChild(a);
      }
    }
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      if (busy) return;
      busy = true; btn.disabled = true; btn.textContent = "..."; st.hidden = true;
      post(f.action, { method: "POST", body: new FormData(f), headers: { "Accept": "application/json" } }, 15000)
        .then(function (r) { return r.json().catch(function () { return { status: "http_" + r.status }; }); })
        .then(function (j) {
          j = j || {};
          if (j.status === "success") { ok(); idle(); }
          else if (j.status === "quarantined" && j.url) {
            kitCheck(j.url, function (passed) {
              if (passed) ok(); else fail("check_not_finished", T("Please finish the quick check to sign up."));
              idle();
            });
          }
          else {
            fail(/^http_\d{3}$/.test(j.status) ? j.status : j.status === "quarantined" ? "check_unavailable" : "rejected",
                 j.errors && j.errors.messages && j.errors.messages[0]);
            idle();
          }
        })
        .catch(function (x) { fail(x && x.message === "timeout" ? "timeout" : "network"); idle(); });
    });
  });

  /* share */
  $$("[data-share]").forEach(function (s) {
    var url = s.getAttribute("data-url"), title = s.getAttribute("data-title");
    var ns = $("[data-native-share]", s), item = GA.content_group === "Article" ? location.pathname : url;
    $$("a.icon-btn", s).forEach(function (a) {
      a.addEventListener("click", function () { track("share", { method: a.hostname.replace(/^www\./, "").split(".")[0], content_type: "article", item_id: item }); });
    });
    if (navigator.share && ns) { ns.hidden = false; ns.addEventListener("click", function () { track("share", { method: "native", content_type: "article", item_id: item }); navigator.share({ title: title, url: url }).catch(function () {}); }); }
    var cp = $("[data-copy]", s);
    if (cp) cp.addEventListener("click", function () {
      track("share", { method: "copy_link", content_type: "article", item_id: item });
      (navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject()).then(function () {
        cp.setAttribute("aria-label", T("Link copied")); cp.title = T("Link copied"); cp.style.borderColor = "#FFB122";
      }).catch(function () { prompt(T("Copy this link:"), url); });
    });
  });

  /* article reading depth: article_scroll at 25/50/75/100 %, article_read once 75 % is reached after 30 s on the page */
  if (GA.content_group === "Article") {
    var t0 = Date.now(), marks = [25, 50, 75, 100], sent = {}, readSent = false, body = $(".prose") || $("article.post") || document.body;
    var onScroll = function () {
      var r = body.getBoundingClientRect(), h = r.height - window.innerHeight;
      var pct = h <= 0 ? 100 : Math.min(100, Math.max(0, (-r.top) / h * 100));
      marks.forEach(function (m) { if (pct >= m && !sent[m]) { sent[m] = 1; track("article_scroll", { percent_scrolled: m }); } });
      if (!readSent && pct >= 75 && Date.now() - t0 >= 30000) { readSent = true; track("article_read", { engagement_seconds: Math.round((Date.now() - t0) / 1000) }); }
    };
    var sch = null;
    window.addEventListener("scroll", function () { if (!sch) sch = setTimeout(function () { sch = null; onScroll(); }, 250); }, { passive: true });
  }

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
