/* Orbit · small, finite pulses on scroll. The page needs no JS to render. */
(() => {
  if (!window.IntersectionObserver || !Element.prototype.animate || navigator.connection?.saveData) return;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const fields = document.querySelectorAll('main .quiet,main .hero,main .page-head,main .post-head,.site-footer');
  const visible = new Set();
  let next = 0, index = 0;
  function pulse(e) {
    if (e.timeStamp < next || document.hidden || reduce.matches) return;
    next = e.timeStamp + 195;
    for (const field of visible) {
      const star = field.lastElementChild.children[index % 6];
      if (!star?.classList.contains('orbit-glint')) continue;
      star.animate([
        { opacity: 0, transform: 'scale(.4)' },
        { opacity: .91, transform: 'scale(1.13)', offset: .34 },
        { opacity: 0, transform: 'scale(.55)' }
      ], { duration: 690, easing: 'ease-in-out' });
    }
    index++;
  }
  const observer = new IntersectionObserver(entries => {
    for (const e of entries) {
      if (e.isIntersecting) visible.add(e.target);
      else visible.delete(e.target);
    }
    if (visible.size && !reduce.matches) addEventListener('scroll', pulse, {passive:true});
    else removeEventListener('scroll', pulse);
  });
  function setup() {
    removeEventListener('scroll', pulse);
    observer.disconnect();
    visible.clear();
    for (const field of fields) {
      field.querySelector('.orbit-sky')?.remove();
      if (reduce.matches) continue;
      const sky = document.createElement('span');
      sky.className = 'orbit-sky';
      sky.setAttribute('aria-hidden','true');
      for (let i = 0; i < 6; i++) {
        const star = document.createElement('span');
        star.className = 'orbit-glint';
        sky.append(star);
      }
      field.append(sky);
      observer.observe(field);
    }
  }
  setup();
  reduce.addEventListener?.('change', setup);
})();
