/* Keep the full accessible name intact when space is tight. */
(() => {
 const field=document.querySelector('[data-hero-search] input[data-compact]');
 if(!field || !window.ResizeObserver) return;
 const adjust=()=>{ const next=field.clientWidth<field.dataset.wide.length*7.05+18 ? field.dataset.compact : field.dataset.wide;
 if(field.placeholder!==next) field.placeholder=next; };
 adjust();
 new ResizeObserver(adjust).observe(field);
})();
