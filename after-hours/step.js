/* Walk from the rain into the workshop. Native scrolling drives one camera; nothing is hijacked. */
(() => {
  'use strict';
  const step = document.querySelector('[data-step]');
  if (!step || !window.matchMedia || !CSS.supports('width', '1cqw') || !CSS.supports('overflow', 'clip')) return;
  const $ = s => step.querySelector(s), all = s => [...step.querySelectorAll(s)];
  const reduced = matchMedia('(prefers-reduced-motion: reduce)'), upright = matchMedia('(max-aspect-ratio: 4/5)');
  const pin = $('.step-pin'), street = $('.street'), frame = $('.street .frame'), front = $('.front'), inside = $('.inside');
  const wall = $('.wall'), warmth = $('.warmth'), canvas = $('.rain'), signs = all('.sign'), cue = $('.step-cue');
  const layer = Object.fromEntries(all('.street .lay').map(e => [e.classList[1], e]));
  const room = all('.inside .lay');
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), lerp = (a, b, t) => a + (b - a) * t;
  const range = (v, a, b) => clamp((v - a) / (b - a)), ease = t => t * t * (3 - 2 * t);

  // Distances are relative to the shopfront. The target is the open middle pane, just above the scope.
  const CUTS = {
    wide: {w: 1672, h: 941, target: [759, 586], end: 12, depth: {far: 3.2, behind: 1.14, scope: 1.065, shop: 1, 'sign-off': 1, glass: 1, wires: .8, bough: .66, 'bough-2': .6}},
    tall: {w: 941, h: 1672, target: [419, 1166], end: 15, depth: {behind: 1.14, scope: 1.065, shop: 1, glass: 1, bough: .66, 'bough-2': .6}}
  };
  /* Beats, as shares of the scroll:
     0.00-0.03  the street holds            0.03-0.12  street controls step aside
     0.03-0.55  the camera walks to and through the glass
     0.55-0.84  the six signs strike, one after another
     0.84-1.00  everything holds, ready to use */
  const WALK = [.03, .55], STRIKE = [.555, .037, .095], REST = .9;

  let on = false, cut, size, shown = -1, raf = 0, last = 0, painted = -1, zoom = 1;

  function measure() {
    cut = upright.matches ? CUTS.tall : CUTS.wide;
    size = {
      w: street.clientWidth, h: street.clientHeight, x: frame.offsetLeft, y: frame.offsetTop, k: frame.offsetWidth / cut.w,
      top: step.getBoundingClientRect().top + scrollY - parseFloat(getComputedStyle(pin).top), run: step.offsetHeight - pin.offsetHeight
    };
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    canvas.width = Math.round(size.w * dpr);
    canvas.height = Math.round(size.h * dpr);
    weather.reset(dpr);
    painted = -1;
  }
  const place = (el, x, y, s, o) => {
    const show = o > .004;
    el.style.visibility = show ? '' : 'hidden';
    if (!show) return;
    el.style.transform = `translate3d(${x.toFixed(2)}px,${y.toFixed(2)}px,0) scale(${s.toFixed(5)})`;
    el.style.opacity = o === 1 ? '' : o.toFixed(3);
  };

  function render(p) {
    const t = range(p, ...WALK), walk = lerp(t, ease(t), .55);
    const S = zoom = Math.pow(cut.end, walk), z = 1 - 1 / S;
    const vx = size.w / 2 - size.x, vy = size.h / 2 - size.y;
    const aim = 1 - ease(range(walk, 0, .62));
    const rx = (cut.target[0] * size.k - vx) * aim, ry = (cut.target[1] * size.k - vy) * aim;
    const cx = cut.target[0] * size.k - vx - rx / S, cy = cut.target[1] * size.k - vy - ry / S;
    for (const name in layer) {
      const d = cut.depth[name];
      if (!d) continue;
      let o = 1;
      if (name === 'far') o = S < 1.75 ? 1 : 0;
      else if (name === 'behind') o = 1 - ease(range(S, 1.9, 3.7));
      else if (name === 'scope') o = S < cut.end * .985 ? 1 : 0;
      else if (name === 'glass') o = range(S, 1.2, 1.8) * (1 - range(S, cut.end * .82, cut.end * .97));
      else if (name === 'shop') o = 1 - range(S, cut.end * .82, cut.end * .97);
      else if (d < 1) o = 1 - ease(range(z, d * .6, d * .93));
      if (z >= d - .02) o = 0;
      const g = d - z;
      // The camera lifts over the scope as it clears the sill.
      const lift = name === 'scope' ? size.h * .95 * range(S, cut.end * .42, cut.end * .97) ** 1.6 : 0;
      place(layer[name], vx - (vx * d + cx) / g, vy - (vy * d + cy) / g + lift, d / g, o);
      if (name === 'sign-off') layer[name].style.opacity = '';
    }
    // The workshop is already there behind the glass. It fills the view as the frame passes.
    const seen = S > 1.6;
    inside.style.opacity = seen ? '' : '0'; // transparent, not hidden, so Tab can still reach the signs
    if (seen) {
      const near = lerp(.62, 1, ease(range(walk, .15, .9))), stroll = ease(range(p, WALK[1] - .06, 1));
      room.forEach((el, i) => {
        const s = near * (1 + stroll * [.045, .062, .105][i]);
        place(el, (1 - s) * el.offsetWidth / 2 + rx, (1 - s) * el.offsetHeight * .46 + ry, s, 1);
      });
      const s = near * (1 + stroll * .045) / 1.045, o = ease(range(p, .475, .55));
      wall.style.transform = `translate3d(${rx.toFixed(1)}px,${ry.toFixed(1)}px,0) scale(${s.toFixed(5)})`;
      wall.style.opacity = o.toFixed(3);
      signs.forEach((el, i) => {
        const a = range(p, STRIKE[0] + STRIKE[1] * i, STRIKE[0] + STRIKE[1] * i + STRIKE[2]);
        const stutter = a > .5 && a < .62 ? .45 : 1;
        el.style.setProperty('--offset', (1 - ease(range(a, 0, .8))).toFixed(3));
        el.style.setProperty('--lit', (ease(a) * stutter).toFixed(3));
      });
    }
    warmth.style.opacity = (.5 * ease(range(S, 2, 4.6)) * (1 - ease(range(S, 5, cut.end * .93)))).toFixed(3);
    const f = 1 - ease(range(p, .03, .115));
    street.style.setProperty('--front', f.toFixed(3));
    front.style.opacity = f.toFixed(3);
    const idle = f < .4;
    front.classList.toggle('away', idle);
    for (const child of front.children) child.style.pointerEvents = idle ? 'none' : '';
    wall.style.pointerEvents = p > .53 ? '' : 'none';
    canvas.style.opacity = (1 - ease(range(S, 2.6, 6))).toFixed(3);
  }

  /* Rain and a few loose petals. Runs only while the street is on screen. */
  const weather = (() => {
    const g = canvas.getContext('2d');
    let drops = [], petals = [], ratio = 1;
    const R = (a, b) => a + Math.random() * (b - a);
    return {
      reset(dpr) {
        ratio = dpr;
        const n = Math.round(clamp(size.w * size.h / 8200, 50, 170));
        drops = Array.from({length: n}, () => ({x: R(-.1, 1.1), y: R(-.2, 1), d: R(.35, 1)}));
        petals = Array.from({length: size.w < 700 ? 6 : 12}, () => ({x: R(0, 1), y: R(-.2, 1), d: R(.45, 1), a: R(0, 6), s: R(.6, 1.7), w: R(0, 6)}));
      },
      draw(dt, S) {
        const w = size.w, h = size.h, rush = 1 + (S - 1) * .55;
        g.setTransform(ratio, 0, 0, ratio, 0, 0);
        g.clearRect(0, 0, w, h);
        g.lineCap = 'round';
        for (const q of drops) {
          q.y += dt * (1.05 + q.d * 1.25);
          q.x -= dt * .045 * q.d;
          if (q.y > 1.1) { q.y = R(-.25, -.02); q.x = R(-.05, 1.15); }
          const x = w / 2 + (q.x * w - w / 2) * rush, y = h / 2 + (q.y * h - h / 2) * rush, len = (16 + 40 * q.d) * Math.min(rush, 2.4);
          g.strokeStyle = `rgba(178,240,232,${.07 + .19 * q.d * q.d})`;
          g.lineWidth = .6 + q.d * .8;
          g.beginPath(); g.moveTo(x, y); g.lineTo(x + len * .035, y - len); g.stroke();
        }
        for (const q of petals) {
          q.w += dt * 1.3;
          q.a += dt * q.s;
          q.y += dt * (.055 + .06 * q.d);
          q.x += dt * (Math.sin(q.w) * .035 - .018);
          if (q.y > 1.06) { q.y = R(-.2, -.04); q.x = R(0, 1.1); }
          const r = (4 + 7 * q.d) * Math.min(rush, 3);
          g.save();
          g.translate(w / 2 + (q.x * w - w / 2) * rush, h / 2 + (q.y * h - h / 2) * rush);
          g.rotate(q.a);
          g.scale(1, .35 + .5 * Math.abs(Math.sin(q.w * .8)));
          g.fillStyle = q.d > .75 ? 'rgba(255,137,176,.92)' : 'rgba(222,84,134,.7)';
          g.beginPath(); g.moveTo(-r, 0);
          g.bezierCurveTo(-r * .4, -r * .85, r * .7, -r * .7, r, -r * .12);
          g.lineTo(r * .8, 0); g.lineTo(r, r * .12);
          g.bezierCurveTo(r * .7, r * .7, -r * .4, r * .85, -r, 0);
          g.fill(); g.restore();
        }
      }
    };
  })();

  const goal = () => clamp((scrollY - size.top) / Math.max(1, size.run));
  function tick(now) {
    raf = 0;
    if (!on) return;
    const dt = Math.min(.05, (now - last) / 1000 || .016), target = goal();
    last = now;
    shown = shown < 0 ? target : lerp(target, shown, Math.exp(-dt * 11));
    if (Math.abs(target - shown) < .0002) shown = target;
    if (shown !== painted) { render(shown); painted = shown; }
    const near = scrollY < size.top + size.run + size.h, raining = near && zoom < 6 && !document.hidden;
    if (raining) weather.draw(dt, zoom);
    if (raining || shown !== target) wake();
  }
  const wake = () => { if (on && !raf) raf = requestAnimationFrame(tick); };

  // A steady walk for the button and for keyboard focus. Any input from the visitor stops it.
  let walkId = 0, walking = false;
  function walkTo(p, ms) {
    const id = ++walkId, from = scrollY, to = size.top + size.run * p, t0 = performance.now();
    walking = !!ms;
    if (!ms) { scrollTo({top: to, behavior: 'instant'}); return; }
    const go = now => {
      if (id !== walkId || !on) return;
      const t = clamp((now - t0) / ms);
      scrollTo({top: lerp(from, to, t < .5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2), behavior: 'instant'});
      if (t < 1) requestAnimationFrame(go); else walking = false;
    };
    requestAnimationFrame(go);
  }
  const halt = () => { walkId++; walking = false; };
  for (const e of ['wheel', 'touchstart', 'pointerdown']) addEventListener(e, halt, {passive: true});
  addEventListener('keydown', e => { if (/^(Arrow|Page|Home|End|Escape| )/.test(e.key)) halt(); });

  cue.addEventListener('click', e => {
    if (!on) return;
    e.preventDefault();
    e.stopPropagation(); // the site's own in-page link script would move focus to the room
    walkTo(REST, 4200);
    if (e.detail === 0) signs[0].focus({preventScroll: true});
  });
  wall.addEventListener('focusin', () => { if (on && !walking && goal() < .8) walkTo(REST, 0); });
  front.addEventListener('focusin', () => { if (on && goal() > .08) walkTo(0, 0); });

  function start() {
    const want = !reduced.matches;
    if (want === on) return;
    on = want;
    step.classList.toggle('live', on);
    if (on) {
      for (const img of all('[data-src]')) {
        const s = img.previousElementSibling;
        if (s && s.dataset.srcset) { s.srcset = s.dataset.srcset; delete s.dataset.srcset; }
        img.src = img.dataset.src;
        delete img.dataset.src;
      }
      shown = -1;
      measure();
      last = performance.now();
      wake();
    } else {
      cancelAnimationFrame(raf);
      raf = 0;
      for (const e of [front, inside, wall, warmth, street, canvas, ...signs, ...room, ...Object.values(layer), ...front.children]) e.removeAttribute('style');
    }
  }
  addEventListener('scroll', wake, {passive: true});
  document.addEventListener('visibilitychange', wake);
  let timer = 0;
  addEventListener('resize', () => { if (on) { measure(); wake(); clearTimeout(timer); timer = setTimeout(() => { measure(); wake(); }, 180); } });
  addEventListener('load', () => { if (on) { measure(); wake(); } });
  reduced.addEventListener('change', start);
  start();
})();
