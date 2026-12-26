/* Topic discovery on the home and topic directory pages. */
(() => {
  'use strict';
  const tools = document.querySelector('[data-topic-tools]');
  if (tools) {
    const input = tools.querySelector('input');
    const clear = tools.querySelector('button');
    const count = tools.querySelector('b');
    const none = document.querySelector('.topic-empty');
    const normalize = value => value.toLocaleLowerCase(document.documentElement.lang)
      .normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[^\p{L}\p{N}\p{M}]+/gu, ' ').trim();
    const entries = Array.from(document.querySelectorAll('#topic-results .topic-card'), card => {
      const summary = card.querySelector('p');
      const label = normalize(card.querySelector('h3').textContent);
      const question = summary.textContent;
      const visible = label + ' ' + normalize(question);
      return {card, summary, question, visible, all: visible + ' ' + normalize(card.dataset.keywords)};
    });
    function filter() {
      const terms = normalize(input.value).split(' ');
      const matches = text => terms.every(term => text.includes(term));
      let found = 0;
      for (const {card, summary, question, visible, all} of entries) {
        card.hidden = !matches(all);
        if (card.hidden) continue;
        // Make a description-only match understandable even if the sample question differs.
        const text = matches(visible) ? question : card.dataset.keywords;
        if (summary.textContent !== text) summary.textContent = text;
        found++;
      }
      count.textContent = found;
      none.hidden = found !== 0;
      clear.hidden = !input.value;
    }
    function reset() {
      input.value = '';
      input.focus({preventScroll: true});
      filter();
    }
    clear.addEventListener('click', reset);
    input.addEventListener('input', filter);
    input.addEventListener('keydown', e => {
      if (e.isComposing) return;
      if (e.key === 'Escape' && input.value) {
        e.preventDefault();
        reset();
      } else if (e.key === 'Enter') {
        const matches = entries.filter(entry => !entry.card.hidden);
        if (matches.length === 1) matches[0].card.click();
        else if (matches.length) matches[0].card.focus();
      }
    });
    window.addEventListener('pageshow', filter);
    filter();
    tools.hidden = false;
  }

  // A single frame callback drives the visible tubes. Leave native scrolling intact.
  if (!window.IntersectionObserver || !window.matchMedia) return;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const signs = document.querySelectorAll('.subjects .topic-visual');
  const active = new Set();
  const clamp = n => Math.min(1, Math.max(0, n));
  const finish = sign => {
    sign.classList.remove('is-tracing');
    active.delete(sign);
  };
  let frame = 0;
  function draw() {
    frame = 0;
    const height = window.innerHeight;
    const measurements = Array.from(active, sign => [sign, sign.getBoundingClientRect()]);
    for (const [sign, rect] of measurements) {
      if (!rect.height) continue;
      const p = clamp((height - rect.top) / Math.min(rect.height + 42, height * .36));
      if (p === 1) {
        observer.unobserve(sign);
        finish(sign);
        continue;
      }
      const t = p * p * (3 - 2 * p);
      sign.style.setProperty('--offset', (1 - t).toFixed(3));
      sign.style.setProperty('--glow', clamp((1 - p) * 4).toFixed(3));
      sign.style.setProperty('--power', (.4 + .6 * t).toFixed(3));
      sign.classList.add('is-tracing');
    }
  }
  function requestDraw() {
    if (active.size && !frame) frame = requestAnimationFrame(draw);
  }
  const observer = new IntersectionObserver(records => {
    for (const item of records) {
      if (item.isIntersecting && !reduced.matches) active.add(item.target);
      else finish(item.target);
    }
    requestDraw();
  }, {rootMargin: '0px 0px 80px 0px'});
  function configure() {
    observer.disconnect();
    window.removeEventListener('scroll', requestDraw);
    window.removeEventListener('resize', requestDraw);
    for (const sign of signs) finish(sign);
    if (reduced.matches) return;
    for (const sign of signs) observer.observe(sign);
    window.addEventListener('scroll', requestDraw, {passive: true});
    window.addEventListener('resize', requestDraw);
  }
  tools?.addEventListener('input', requestDraw);
  tools?.addEventListener('click', requestDraw);
  document.querySelector('.other-topics')?.addEventListener('toggle', requestDraw);
  reduced.addEventListener('change', configure);
  configure();
})();
