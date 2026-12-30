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
    /* Remember a language the visitor picks. */
    if (a.hasAttribute("data-set-lang")) {
      var to = a.getAttribute("data-set-lang");
      try { localStorage.setItem("qwLang", to); } catch (x) {}
      if (to !== (GA.content_language || "")) track("language_switch", { language_from: GA.content_language, language_to: to, method: "menu" });
      return;
    }
    if (a.hasAttribute("data-seek") || a.closest("[data-share]")) return; /* tracked by their own handlers */
    /* evidence: a source in the list, or a cited link inside the story text */
    // Citation numbers span several lists. Local footnote and return links stay on the article.
    if (a.closest("#sources") && !a.getAttribute("href").startsWith("#") &&
        (a.hasAttribute("data-source") || (a.protocol === "https:" && a.hostname !== location.hostname))) {
      var li = a.closest("li");
      var pos = !li ? 0 : (li.value > 0 ? li.value : Array.prototype.indexOf.call(li.parentNode.children, li) + 1);
      track("source_click", { source_id: a.getAttribute("data-source") || a.hostname.replace(/^www\./, ""), source_position: pos, link_location: "sources" });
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

  /* Keep real chapter URLs. After the frame loads, seek in place on an ordinary click. */
  var player = $("[data-player]");
  var selectedTime = null;
  $$("[data-seek]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      if (!player || !player.contentWindow || e.defaultPrevented || e.button !== 0 ||
          e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      var t = parseInt(a.getAttribute("data-seek"), 10), d = +player.getAttribute("data-duration") || 0;
      if (!(t >= 0) || (d && t >= d)) return;
      e.preventDefault();
      selectedTime = t;
      track("chapter_click", { video_id: ytId(player.src), seconds: t, chapter: (a.textContent || "").replace(/^\s*\d+:\d+\s*/, "").trim().slice(0, 90) });
      function cmd(func, args) { player.contentWindow.postMessage(JSON.stringify({ event: "command", func: func, args: args || [] }), new URL(player.src).origin); }
      if (player.hasAttribute("data-player-loading")) {
        // A message sent to an uninitialized frame can be lost. Use the requested time in its URL.
        var src = new URL(player.src);
        src.searchParams.set("start", String(t));
        player.setAttribute("data-start", String(t));
        if (player.src !== src.href) player.src = src.href;
        if (!player.hasAttribute("data-play-requested")) {
          player.setAttribute("data-play-requested", "");
          player.addEventListener("load", function () {
            player.removeAttribute("data-play-requested");
            cmd("playVideo");
          }, {once:true});
        }
      } else {
        cmd("seekTo", [t, true]); cmd("playVideo");
      }
      player.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block: "center" });
    });
  });
  /* first opening of the transcript */
  var tr = $("details.transcript");
  if (tr) tr.addEventListener("toggle", function once() { if (tr.open) { track("transcript_open", {}); tr.removeEventListener("toggle", once); } });
  /* in-page jumps (contents, "Check the sources"...): move keyboard focus to the target so the next Tab continues there */
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (!a || a.getAttribute("href").length < 2 || e.defaultPrevented || e.button !== 0 ||
        e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var t = document.getElementById(a.getAttribute("href").slice(1));
    if (!t) return;
    // Complete the jump now. A later focus change belongs to the visitor.
    if (!t.hasAttribute("tabindex") && !/^(A|BUTTON|INPUT|TEXTAREA|SELECT|IFRAME)$/.test(t.tagName)) t.setAttribute("tabindex", "-1");
    t.focus({ preventScroll: true });
  });

  /* search */
  /* One on-demand catalogue for the header, home page and full search. */
  var locale = LPRE.replace('/', '') || 'en';
  var strings = ({
    en:['Surprise me','Featured video','Explore stories','Close suggestions','Browse all stories','No matches','Search unavailable','bridge ocean sea construction engineering'],
    es:['Sorpréndeme','Vídeo destacado','Explora las historias','Cerrar sugerencias','Ver todas las historias','Sin resultados','Búsqueda no disponible','puente mar construcción ingeniería'],
    de:['Überrasch mich','Videotipp','Geschichten entdecken','Vorschläge schließen','Alle Beiträge ansehen','Keine Treffer','Suche nicht verfügbar','Brücke Meer Ozean Brückenbau'],
    fr:['Au hasard','Vidéo à la une','À découvrir','Fermer les suggestions','Voir tous les articles','Aucun résultat','Recherche indisponible','pont mer océan construction'],
    pt:['Surpreenda-me','Vídeo em destaque','Explore as histórias','Fechar sugestões','Ver todas as histórias','Nenhum resultado','Pesquisa indisponível','ponte mar oceano construção'],
    id:['Acak cerita','Video pilihan','Jelajahi cerita','Tutup saran','Lihat semua cerita','Tidak ada hasil','Pencarian tidak tersedia','jembatan laut konstruksi'],
    ja:['おまかせ','注目の動画','記事を探す','候補を閉じる','記事をすべて見る','該当する記事はありません','検索を利用できません','橋 海 建設 海上']
  })[locale];
  var index, loading, featureRequest, newerCatalog=false;
  function norm(s) {
    const value=String(s||'').normalize('NFKC').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').normalize('NFC');
    return locale==='es'||locale==='pt'?value.replace(/\bpoquer\b/g,'poker'):value;
  }
  var WORDSEP = /[\s.,;:!?"'()\u201c\u201d\u00ab\u00bb\u00bf\u00a1\u3001\u3002\u30fb\u300c\u300d-]+/;
  function article(it){return it.u.indexOf(LPRE+'blog/')===0}
  function validRow(it){
    if(!it||typeof it.t!=='string'||typeof it.u!=='string')return false;
    if('shortId' in it){
      const id=it.shortId;
      return typeof id==='string'&&/^[\w-]{11}$/.test(id)&&it.id==='short-'+id&&
        it.u===LPRE+'videos/#'+it.id&&typeof it.i==='string'&&it.i.startsWith('img/v/short-'+id+'-')&&
        /^img\/v\/short-[\w-]{11}-[a-f0-9]{8}-540\.webp$/.test(it.i)&&!it.featured;
    }
    return it.u.indexOf(LPRE)===0 &&
      /^(blog|topics)\/[a-z0-9-]+\/$/.test(it.u.slice(LPRE.length)) &&
      (!it.i || /^after-hours\/topics\/[a-z0-9-]+\.svg$/.test(it.i) || /^img\/(?:v|topics)\/[\w.-]+\.webp$/.test(it.i));
  }
  function getResource(url,asJson){
    const ac = new AbortController(), timer = setTimeout(()=>ac.abort(),asJson?5500:2500);
    return fetch(url,{signal:ac.signal,mode:'same-origin',cache:asJson?'no-cache':'default'}).then(r=>{
      if(!r.ok)throw Error('Unavailable');
      if(!asJson)return r.text();
      // Files from one Pages build may have slightly different timestamps.
      // Match the ten-second allowance in episodes.js before dropping the homepage feature.
      newerCatalog=Date.parse(r.headers.get('Last-Modified')||'')-Date.parse(document.lastModified)>10000;
      return r.json();
    }).finally(()=>clearTimeout(timer));
  }
  function stories(){
    if(!loading) loading=getResource(ROOT+LPRE+'search-index.json',true).then(a=>{
      const list=a.filter(validRow);
      if(!list.length)throw Error('Empty index');
      return list;
    }).catch(e=>{loading=null;throw e});
    return loading;
  }
  // The featured-video updater replaces the home poster before a written story may exist.
  // Read only its title and local image path. Never execute or mount fetched HTML.
  function feature(){
    if(!featureRequest){
      const onHome=!!$('[data-hero-search]');
      const source=onHome?Promise.resolve($('#latest-story')):getResource(ROOT+LPRE,false).then(html=>{
        const block=html.match(/<[^>]+id="latest-story"[^>]*>[\s\S]{0,9000}?<\/h2>/);
        if(!block)return null;
        const template=document.createElement('template');
        template.innerHTML=block[0];
        return template.content;
      });
      featureRequest=source.then(root=>{
        if(!root)return null;
        const a=$('.feature-title a',root),poster=$('[data-yt]',root);
        if(!a||!poster)return null;
        const key=poster.getAttribute('data-yt'),t=a.textContent.trim();
        if(!/^[\w-]{11}$/.test(key)||!t)return null;
        const image=$('img',poster),match=image&&image.getAttribute('src').match(/img\/v\/featured\.webp(?:\?v=[a-f0-9]+)?$/);
        return {id:'featured-'+key,u:LPRE+'#latest-story',t:t,c:strings[1],d:'',dd:'',s:'',featured:true,
          k:'',i:match?match[0]:'img/v/featured.webp'};
      }).catch(()=>{featureRequest=null;return null});
    }
    return featureRequest;
  }
  async function loadIndex(){
    if(index)return index;
    const rows=await stories();
    // A cached catalog may predate the film displayed on this homepage.
    // Check its actual ID without downloading a second copy of the page.
    const active=!newerCatalog&&$('#latest-story [data-yt]')?.dataset.yt;
    const catalogHasVideo=rows.some(it=>article(it)&&it.video&&(!active||active===it.video));
    const featured=catalogHasVideo||newerCatalog?null:await feature();
    const items=featured&&!rows.some(it=>norm(it.t)===norm(featured.t))?[featured,...rows]:rows;
    if(catalogHasVideo||featureRequest)index=items;
    return items;
  }
  function terms(q){
    return norm(q).split(WORDSEP).filter(Boolean);
  }
  function matches(rows,q){
    if(!q)return rows;
    let words=terms(q.slice(0,160));
    if(locale==='en'){
      const significant=words.filter(w=>!/^((a|the|and|of|is|how|what|does|my|can|where|why|do|we|your|you|to|in|for|at|it|i|s))$/.test(w));
      if(significant.length)words=significant;
    }
    if(!words.length)return [];
    return rows.map((item,i)=>{
      const title=norm(item.t),tags=norm([item.c,item.s].join(' '));
      const keys=norm([item.k,item.d,locale==='en'&&item.id==='topic-travel-and-transport'?'plane airplane flight travel airport landing':''].join(' '));
      let score=0;
      for(let w of words){
        if(locale==='en'&&w.length>4&&w.endsWith('s'))w=w.slice(0,-1);
        if(title.includes(w))score+=8;
        else if(tags.includes(w))score+=4;
        else if(keys.includes(w))score++;
        else return null;
      }
      return {item,score,i};
    }).filter(Boolean).sort((a,b)=>b.score-a.score||a.i-b.i).map(r=>r.item);
  }
  function destination(it){
    if(it.shortId)return href(LPRE+'videos/')+'#'+it.id;
    return it.featured?($('#latest-story')?'#latest-story':href(LPRE)+'#latest-story'):href(it.u);
  }
  function el(tag,cls,text){
    const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;
  }
  function searchFailure(target){
    const p=el('p','sr-empty',strings[6]+'. '),link=el('a','',strings[4]);
    link.href=href(LPRE+'blog/');p.append(link);target.replaceChildren(p);
  }
  /* site search analytics: whether a search found anything (0 / 1 / 2+ results) and which story was picked.
     The words searched are never sent. One event per settled search (1.5 s after typing stops), deduplicated. */
  var lastQ = "", qTimer = null;
  function trackSearch(q, n, loc) {
    clearTimeout(qTimer);
    qTimer = setTimeout(function () {
      var k = norm(q).trim();
      if (k.length < 2 || k === lastQ) return;
      lastQ = k;
      track("search_results_seen", { results_band: band(n), search_location: loc });
    }, 1500);
  }
  document.addEventListener("click", function (e) {
    var r = e.target.closest && e.target.closest(".sr-item, [data-page-results] .card-link");
    // Use the clicked list's count even before the search debounce timer fires.
    if (r) track("search_result_click", { dest_story_id: r.getAttribute("data-dest") || "", results_band: r.dataset.resultBand, search_location: r.closest("[data-page-results]") ? "page" : "overlay" });
  });
  function picture(it){
    if(!it.i)return null;
    const img=el('img');img.alt='';img.width=112;img.height=63;
    img.decoding='async';img.loading='lazy';img.onerror=()=>img.remove();img.src=ROOT+it.i;
    return img;
  }
  function matched(tag,cls,text,q){
    const node=el(tag,cls);
    const words=q.slice(0,160).split(WORDSEP).filter(w=>w.length>2).slice(0,10);
    if(!words.length){node.textContent=text;return node}
    const escaped=words.map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'));
    const pattern=new RegExp('('+escaped.join('|')+')','ig');
    text.split(pattern).forEach((s,i)=>node.append(i%2?el('mark','',s):document.createTextNode(s)));
    return node;
  }
  function result(it,full,q,total){
    const link=el('a',full?'card-link':'sr-item');
    link.href=destination(it);link.dataset.dest=it.id||'';link.dataset.resultBand=band(total);
    const img=picture(it),body=el('div',full?'card-body':'');
    const title=matched(full?'h3':'strong','',it.t,q);
    if(it.shortId){
      title.lang=it.lang===locale?locale:'en';
      img.className='short-poster';
      img.srcset=ROOT+it.i.replace(/540\.webp$/,'270.webp')+' 270w, '+ROOT+it.i+' 540w';
      img.sizes=full?'(max-width: 600px) 34vw, 180px':'48px';
    }
    if(full){
      const card=el('article','card');
      if(img){
        const thumb=el('div','thumb');img.width=640;img.height=360;thumb.append(img);
        if(it.v&&it.vd)thumb.append(el('span','dur',it.vd));link.append(thumb);
      }
      body.append(el('p','eyebrow',[it.c,it.s].filter(Boolean).join(' · ')),title);
      if(it.d)body.append(matched('p','card-desc',it.d,q));
      if(!it.featured&&article(it))body.append(el('p','meta',[it.dd,it.m?T('{m} min read',{m:it.m}):''].filter(Boolean).join(' · ')));
      link.append(body);card.append(link);return card;
    }
    if(img)link.append(img);
    body.append(title,el('span','',[it.c,it.s,it.dd,it.v&&it.vd?T('{d} video',{d:it.vd}):''].filter(Boolean).join(' · ')));
    link.append(body);return link;
  }
  var ov=$('[data-search-overlay]'),sin=$('[data-search-input]'),sres=$('[data-search-results]'),hs=$('[data-hero-search]');
  function goSearch(value){
    location.href=href(LPRE+'search/')+(value?'#q='+encodeURIComponent(value):'');
  }
  function suggestions(input,box,isHome){
    const list=el('div','qw-options'),caption=el('div',isHome?'intro':'sr-head'),label=el('span');
    caption.append(label);
    if(isHome){
      const close=el('button','dismissHits','×');close.type='button';close.tabIndex=-1;close.setAttribute('aria-label',strings[3]);
      close.onclick=()=>{input.focus({preventScroll:true});dismiss()};caption.append(close);
    }
    list.id=isHome?'home-matches':'site-matches';
    list.setAttribute('role','listbox');list.setAttribute('aria-label',strings[2]);
    const fallback=el('div','qw-fallback');
    label.setAttribute('role','status');label.setAttribute('aria-live','polite');
    list.hidden=true;fallback.hidden=true;box.replaceChildren(caption,list,fallback);
    input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');input.setAttribute('aria-controls',list.id);
    input.setAttribute('aria-expanded','false');input.autocomplete='off';
    let version=0,active=-1,links=[];
    function clear(){
      input.removeAttribute('aria-activedescendant');active=-1;links=[];
    }
    function dismiss(){
      version++;clear();input.setAttribute('aria-expanded','false');
      if(isHome)box.hidden=true;
    }
    function select(step){
      if(!links.length)return;
      active=active<0?(step===1?0:links.length-1):(active+step+links.length)%links.length;
      links.forEach((a,i)=>a.setAttribute('aria-selected',String(active===i)));
      const a=links[active];input.setAttribute('aria-activedescendant',a.id);
      const r=a.getBoundingClientRect(),outer=box.getBoundingClientRect();
      if(r.top<outer.top)box.scrollTop+=r.top-outer.top;
      if(r.bottom>outer.bottom)box.scrollTop+=r.bottom-outer.bottom;
    }
    function message(text){
      // Only options may appear inside the listbox. Keep the recovery link keyboard reachable.
      list.hidden=true;list.replaceChildren();label.textContent=text;
      const browse=el('a','qw-empty',strings[4]);browse.href=href(LPRE+'blog/');
      fallback.replaceChildren(browse);fallback.hidden=false;
      box.hidden=false;box.scrollTop=0;input.setAttribute('aria-expanded','false');
    }
    async function show(step){
      const seq=++version,q=input.value.trim();clear();
      let items;
      try{items=matches(await loadIndex(),q)}catch{
        if(seq!==version||(isHome&&document.activeElement!==input)||(!isHome&&ov.hidden))return;
        message(strings[6]);return;
      }
      if(seq!==version||(isHome&&document.activeElement!==input)||(!isHome&&ov.hidden))return;
      if(q&&!isHome)trackSearch(q,items.length,'overlay');
      label.textContent=!items.length?strings[5]:q?T(items.length===1?'{n} result for “{q}”':'{n} results for “{q}”',{n:items.length,q}):strings[2];
      links=items.slice(0,isHome?5:8).map((it,i)=>{
        const a=result(it,false,q,items.length);a.id=list.id+'-'+i;a.tabIndex=-1;
        a.setAttribute('role','option');a.setAttribute('aria-selected','false');
        a.addEventListener('click',()=>{if(isHome)dismiss();else closeSearch()});
        return a;
      });
      if(!links.length){message(strings[5]);return}
      fallback.hidden=true;fallback.replaceChildren();list.hidden=false;
      list.replaceChildren(...links);
      box.hidden=false;box.scrollTop=0;input.setAttribute('aria-expanded','true');
      if(step)select(step);
    }
    input.addEventListener('input',e=>{if(!e.isComposing)show()});
    input.addEventListener('compositionend',()=>show());
    input.addEventListener('keydown',e=>{
      if(e.isComposing)return;
      if(e.key==='ArrowUp'||e.key==='ArrowDown'){
        e.preventDefault();const step=e.key==='ArrowDown'?1:-1;
        if(box.hidden)show(step);else select(step);
      }else if(e.key==='Enter'&&active>=0){e.preventDefault();links[active].click()}
      else if(e.key==='Escape'&&!box.hidden){e.preventDefault();e.stopPropagation();if(isHome)dismiss();else closeSearch()}
      else if(e.key==='Tab'&&isHome&&links.length)dismiss();
    });
    if(isHome){
      const group=box.parentElement;
      input.addEventListener('focus',()=>show());
      input.addEventListener('click',()=>{if(box.hidden)show()});
      for(const key of ['pointerdown','focusin'])document.addEventListener(key,e=>{if(!group.contains(e.target))dismiss()});
      window.addEventListener('pagehide',dismiss);
    }
    return {show,dismiss};
  }
  let overlayUI,priorFocus,previousOverflow;
  function openSearch(){
    if(!ov||!ov.hidden)return;
    priorFocus=document.activeElement;previousOverflow=document.body.style.overflow;
    ov.hidden=false;document.body.style.overflow='hidden';sin.focus();overlayUI.show();
  }
  function closeSearch(){
    if(!ov||ov.hidden)return;
    overlayUI.dismiss();ov.hidden=true;document.body.style.overflow=previousOverflow;
    if(priorFocus)priorFocus.focus({preventScroll:true});
  }
  if(ov&&sin&&sres){
    overlayUI=suggestions(sin,sres,false);
    $$('[data-open-search]').forEach(b=>{
      b.setAttribute('aria-haspopup','dialog');
      if(b.tagName==='A'){
        b.setAttribute('role','button');
        b.addEventListener('keydown',e=>{
          if(e.key===' '&&!e.repeat){e.preventDefault();openSearch()}
        });
      }
      b.addEventListener('click',e=>{
        if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
        e.preventDefault();openSearch();
      });
    });
    $('[data-close-search]').addEventListener('click',closeSearch);
    ov.addEventListener('click',e=>{if(e.target===ov)closeSearch()});
    $('[data-search-form]').addEventListener('submit',e=>{
      e.preventDefault();
      const page=$('[data-page-search]');
      if(page){closeSearch();page.q.value=sin.value.trim();page.requestSubmit()}
      else goSearch(sin.value.trim());
    });
    ov.addEventListener('keydown',e=>{
      if(e.key!=='Tab')return;
      const stops=$$('input,button,a[href]:not([tabindex="-1"])',ov).filter(n=>n.getClientRects().length);
      const first=stops[0],last=stops[stops.length-1];
      if(e.shiftKey&&e.target===first){e.preventDefault();last.focus()}
      else if(!e.shiftKey&&e.target===last){e.preventDefault();first.focus()}
    });
    document.addEventListener('keydown',e=>{
      if(e.key==='Escape')closeSearch();
      if((e.key==='/'||(e.key==='k'&&(e.metaKey||e.ctrlKey)))&&ov.hidden&&!/input|textarea|select/i.test(document.activeElement.tagName)){e.preventDefault();openSearch()}
    });
    window.addEventListener('pagehide',closeSearch);
  }
  if(hs)hs.addEventListener('submit',e=>{e.preventDefault();goSearch(hs.q.value.trim())});
  const results=$('[data-page-results]');
  // Keep only state belonging to this page. Never copy arbitrary parameters,
  // tracking tokens or form contents into a different language edition.
  const languageLinks=$$('a[data-set-lang]').map(a=>[a,a.getAttribute('href')]);
  function setLanguageSuffix(suffix){
    for(const [link,path] of languageLinks)link.setAttribute('href',path+suffix);
  }
  if(STORY && player){
    const parts=$$('.film-text section[id], .sources.by-chapter li[id]');
    let moved=false;
    for(const event of ['wheel','touchmove'])window.addEventListener(event,()=>{moved=true},{passive:true});
    window.addEventListener('keydown',e=>{
      if(['ArrowDown','ArrowUp','PageUp','PageDown','Home','End',' '].includes(e.key))moved=true;
    });
    function readingPlace(){
      const hash=location.hash;
      const anchor=/^#(?:part-\d+|sources?-\d+|chapters|sources|story|watch|main)$/.test(hash)
        && document.getElementById(hash.slice(1)) ? hash : '';
      const cue=selectedTime===null ? Number(player.getAttribute('data-start')) : selectedTime;
      const stamp=Number.isInteger(cue)&&cue>0&&cue<Number(player.dataset.duration)?'?t='+cue:'';
      const edge=Math.max(0,$('header').getBoundingClientRect().bottom)+38;
      // A reader can scroll through several chapters without changing the URL.
      const part=parts.find(el=>{
        const box=el.getBoundingClientRect();
        return box.top<=edge && box.bottom>edge;
      });
      const watching=player.getBoundingClientRect().bottom>edge && player.getBoundingClientRect().top<innerHeight;
      if(watching && selectedTime!==null)setLanguageSuffix(stamp+'#watch');
      else if(!moved && (anchor || stamp))setLanguageSuffix((!anchor || anchor==='#watch'?stamp:'')+anchor);
      else if(part)setLanguageSuffix('#'+part.id);
      else if(watching && stamp)setLanguageSuffix(stamp+'#watch');
      else setLanguageSuffix((!anchor || anchor==='#watch'?stamp:'')+anchor);
    }
    // Refresh before keyboard, touch, context-menu or pointer navigation.
    for(const [link] of languageLinks){
      for(const event of ['pointerdown','focus','click','contextmenu'])link.addEventListener(event,readingPlace);
    }
    window.addEventListener('hashchange',()=>{moved=false;selectedTime=null;readingPlace()});
    window.addEventListener('pageshow',readingPlace);
    readingPlace();
  }
  if(results){
    const form=$('[data-page-search]'),count=$('[data-page-count]');
    form.q.value=new URLSearchParams(location.hash.slice(1)).get('q')||new URLSearchParams(location.search).get('q')||'';
    let request=0;
    async function run(){
      const n=++request,q=form.q.value.trim();
      setLanguageSuffix(q?'#q='+encodeURIComponent(q):'');
      try{
        const items=matches(await loadIndex(),q);
        if(n!==request)return;
        if(q)trackSearch(q,items.length,'page');
        count.textContent=q?T(items.length===1?'{n} result for “{q}”':'{n} results for “{q}”',{n:items.length,q}):strings[2];
        results.replaceChildren(...items.map(it=>result(it,true,q,items.length)));
        if(!items.length){
          const ask=el('a','qw-empty',T('Suggest a story'));ask.href=href(LPRE+'ask/');results.append(ask);
        }
      }catch{if(n===request){count.textContent='';searchFailure(results)}}
    }
    form.addEventListener('submit',e=>{e.preventDefault();history.replaceState(null,'','#q='+encodeURIComponent(form.q.value.trim()));run()});
    form.q.addEventListener('input',e=>{if(!e.isComposing)run()});
    form.q.addEventListener('compositionend',run);
    window.addEventListener('hashchange',()=>{
      form.q.value=new URLSearchParams(location.hash.slice(1)).get('q')||'';
      run();
    });
    run();
  }
  /* Explore topics while the first episode arrives. Then draw from the archive. */
  function shuffleControl(){
    const button=el('button','shuffle');button.type='button';
    button.innerHTML='<svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="2.5" y="2.5" width="19" height="19" rx="5" stroke="currentColor" stroke-width="2.2"/><g fill="currentColor"><circle cx="7.8" cy="7.8" r="1.6"/><circle cx="16.2" cy="16.2" r="1.6"/><circle cx="16.2" cy="7.8" r="1.6"/><circle cx="7.8" cy="16.2" r="1.6"/><circle cx="12" cy="12" r="1.6"/></g></svg>';button.append(document.createTextNode(strings[0]));
    const key='qw-draw'+(LPRE?'-'+locale:'');let seen=[];
    try{const v=JSON.parse(sessionStorage.getItem(key)||'[]');if(Array.isArray(v))seen=v}catch{}
    button.addEventListener('click',async()=>{
      if(button.disabled)return;
      button.disabled=true;button.setAttribute('aria-busy','true');
      try{
        const available=await stories();
        const posts=available.filter(article);
        const pool=(posts.length>1?posts:available).map(it=>it.u);
        if(!pool.length)throw Error('No articles');
        let left=pool.filter(u=>!seen.includes(u));
        if(!left.length){
          const last=seen[seen.length-1];seen=[];
          left=pool.length===1?pool:pool.filter(u=>u!==last);
        }
        const next=left[Math.floor(Math.random()*left.length)];
        seen.push(next);try{sessionStorage.setItem(key,JSON.stringify(seen))}catch{}
        location.assign(href(next));
      }catch{
        const local=$$('main .card-link[href]').filter(a=>a.getAttribute('href').startsWith(ROOT+LPRE+'blog/'));
        location.assign(local.length?local[Math.floor(Math.random()*local.length)].href:href(LPRE+'blog/'));
      }finally{button.disabled=false;button.removeAttribute('aria-busy')}
    });
    return button;
  }
  if(hs&&!hs.closest('.searchGroup')){
    const group=el('div','searchGroup'),box=el('div');
    box.id='suggest';box.hidden=true;
    hs.before(group);group.append(hs,shuffleControl(),box);
    const homeUI=suggestions(hs.q,box,true);hs.addEventListener('submit',homeUI.dismiss);
  }
  const directory=$('main [data-browse],main .topics-list,main .section-tight>.sec-h+.grid');
  const heading=$('main .page-head:not(.topic-head)>.wrap');
  if(directory&&heading&&!$('.post')&&!hs&&!results){
    const roll=shuffleControl();
    roll.classList.add('qw-draw');
    const sortRow=$('.filters > .filter-row',directory);
    if(sortRow&&$('[data-sort]',sortRow))sortRow.before(roll);
    else heading.append(roll);
  }

  /* A thin, non-interactive marker follows the written story, excluding the footer. */
  const reading=$('.post .post-body'),barHost=$('.site-header');
  if(reading&&barHost){
    const line=el('span','qw-progress');line.setAttribute('aria-hidden','true');barHost.append(line);
    let frame=0;
    function measure(){
      frame=0;
      const box=reading.getBoundingClientRect(),top=barHost.getBoundingClientRect().bottom;
      const fraction=(top-box.top)/Math.max(1,box.height-(window.innerHeight-top));
      line.style.transform='scaleX('+Math.max(0,Math.min(1,fraction))+')';
    }
    const schedule=()=>{if(!frame)frame=requestAnimationFrame(measure)};
    window.addEventListener('scroll',schedule,{passive:true});
    window.addEventListener('resize',schedule);
    if(window.ResizeObserver)new ResizeObserver(schedule).observe(reading);
    measure();
  }
  const symbolNodes=$$('.hero-tools .hero-chips .chip,[data-browse] .chip[data-cat]');
  if(symbolNodes.length){
    const symbols={"science":"<svg aria-hidden=\"true\" class=\"topic-symbol\" width=\"18\" height=\"18\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><ellipse cx=\"12\" cy=\"12\" rx=\"11\" ry=\"4.4\" transform=\"rotate(-38 12 12)\"/><ellipse cx=\"12\" cy=\"12\" rx=\"11\" ry=\"4.4\" transform=\"rotate(38 12 12)\"/><circle cx=\"12\" cy=\"12\" r=\"1.6\" fill=\"currentColor\" stroke=\"none\"/></svg>","technology":"<svg aria-hidden=\"true\" class=\"topic-symbol\" width=\"18\" height=\"18\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><rect x=\"5\" y=\"5\" width=\"14\" height=\"14\" rx=\"3\"/><path d=\"M9 9h6v6H9zM9 2v3m6-3v3m-6 14v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3\"/></svg>","money-and-business":"<svg aria-hidden=\"true\" class=\"topic-symbol\" width=\"18\" height=\"18\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><circle cx=\"12\" cy=\"12\" r=\"9.4\"/><path d=\"M15.4 8.4c-1.6-1.5-6.6-1.4-6.6 1.5 0 3.1 6.5 1.2 6.5 4.3 0 2.6-4.6 3.1-6.9 1.2M12 5.7v12.6\"/></svg>","all":"<svg aria-hidden=\"true\" class=\"topic-symbol\" width=\"18\" height=\"18\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><rect x=\"3\" y=\"3\" width=\"6.5\" height=\"6.5\" rx=\"1.6\"/><rect x=\"14.5\" y=\"3\" width=\"6.5\" height=\"6.5\" rx=\"1.6\"/><rect x=\"3\" y=\"14.5\" width=\"6.5\" height=\"6.5\" rx=\"1.6\"/><rect x=\"14.5\" y=\"14.5\" width=\"6.5\" height=\"6.5\" rx=\"1.6\"/></svg>","travel-and-transport":"<svg aria-hidden=\"true\" class=\"topic-symbol\" width=\"18\" height=\"18\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"m2 15 8-5 1-6a2 2 0 0 1 4 0l.2 6 6.8 5v2l-7-2-.5 4 2.5 2H8l2.5-2-.5-4-8 2z\" transform=\"rotate(36 12 12)\"/></svg>"};
    for(const chip of symbolNodes){
      const path=chip.getAttribute('href')||'';
      const kind=chip.hasAttribute('data-cat')?chip.dataset.cat:(path.match(/topics\/([^/]+)\/$/)||[])[1];
      const key=kind||'all';if(!symbols[key]||$('.topic-symbol',chip))continue;
      chip.dataset.qwIcon=key;
      chip.insertAdjacentHTML('afterbegin',symbols[key]);
    }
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
      var n = 0, q = norm(st.q).trim(), words = terms(q);
      cells.forEach(function (c) {
        var card = c.firstElementChild;
        var ok = (!st.cat || card.getAttribute("data-cat") === st.cat) && (!st.sub || card.getAttribute("data-sub") === st.sub) &&
          (!q || words.every(function (w) { return c.getAttribute("data-text").indexOf(w) > -1; }));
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
        .then(function () { track("generate_lead", { form_name: "ask_question", link_location: where(f) }); qf.value = ""; nf.value = ""; say(T("Thanks! Your idea is in. The best ones become films."), true); st.focus(); })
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
