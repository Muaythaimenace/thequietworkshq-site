/* Keep the full accessible name intact when space is tight. */
(() => {
 const field=document.querySelector('[data-hero-search] input[data-compact]');
 if(!field || !window.ResizeObserver) return;
 const adjust=()=>{ const next=field.clientWidth<field.dataset.wide.length*7.05+18 ? field.dataset.compact : field.dataset.wide;
 if(field.placeholder!==next) field.placeholder=next; };
 adjust();
 new ResizeObserver(adjust).observe(field);
})();

/* Keep the selected result inside the visible part of the opening screen. */
(() => {
  const field = document.querySelector('[data-hero-search] input');
  const list = document.getElementById('suggest');
  const header = document.querySelector('.site-header');
  const stage = field && field.closest('.step-pin');
  if (!list || !stage || !header) return;
  const view = window.visualViewport;
  const tall = matchMedia('(max-aspect-ratio: 4/5)');
  function fit() {
    if (list.hidden && document.activeElement !== field) return;
    const area = stage.getBoundingClientRect();
    const row = list.parentElement.getBoundingClientRect();
    const top = Math.max(area.top, header.getBoundingClientRect().bottom, view ? view.offsetTop : 0);
    const bottom = Math.min(area.bottom, view ? view.offsetTop + view.height : innerHeight);
    const gap = row.top - top < 192 ? 4 : 10;
    const above = row.top - top - gap - 4;
    const below = bottom - row.bottom - 12;
    const down = tall.matches ? below >= 176 || below >= above : above < 176 && below > above;
    const room = Math.max(64, Math.floor(down ? below : above));
    list.style.top = down ? 'calc(100% + 8px)' : 'auto';
    list.style.bottom = down ? 'auto' : 'calc(100% + '+gap+'px)';
    list.style.maxHeight = tall.matches ? 'min(46svh, 376px, '+room+'px)' : 'min(51vh, 465px, '+room+'px)';
    // Keep the keyboard selection in view when the viewport changes under an open list.
    const active = list.querySelector('[aria-selected="true"]');
    if (!list.hidden && active) {
      const box = list.getBoundingClientRect(), item = active.getBoundingClientRect();
      const start = box.top + list.clientTop, end = start + list.clientHeight;
      if (item.top < start) list.scrollTop -= start - item.top;
      else if (item.bottom > end) list.scrollTop += item.bottom - end;
    }
  }
  field.addEventListener('focus', fit);
  field.addEventListener('click', fit);
  window.addEventListener('resize', fit);
  if (view) {
    view.addEventListener('resize', fit);
    view.addEventListener('scroll', fit);
  }
})();
