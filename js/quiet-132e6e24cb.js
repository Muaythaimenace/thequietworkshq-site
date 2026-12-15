(()=>{
 const root=document.querySelector('.site-header');
 const nav=root.querySelector('.nav'),menu=root.querySelector('.menu-btn'),
  languages=root.querySelector('.lang-menu'),search=root.querySelector('.search-btn');
 function fold(){
   nav.classList.remove('open');
   menu.setAttribute('aria-expanded','false');
 }
 function close(){fold();languages.open=false}
 root.addEventListener('click',event=>{
   if(menu.contains(event.target)){
     languages.open=false;
     // The site's menu control toggles the panel. Move keyboard focus into it.
     if(!event.detail)requestAnimationFrame(()=>{if(nav.classList.contains('open'))nav.querySelector('a').focus()})
   }else if(languages.contains(event.target))fold();
   else if(!nav.contains(event.target))close()
 });
 document.addEventListener('click',event=>{if(!root.contains(event.target))close()});
 document.addEventListener('focusin',event=>{if(!root.contains(event.target))close()});
 document.addEventListener('keydown',event=>{
   if(event.key!=='Escape')return;
   if(languages.open){languages.open=false;languages.querySelector('summary').focus()}
   else if(nav.classList.contains('open')){fold();menu.focus()}
   else if(event.target.closest('[data-search-overlay]'))requestAnimationFrame(()=>search.focus())
 });
 matchMedia('(max-width:980px)').addEventListener('change',close)
})();

(()=>{
 const header=document.querySelector('.site-header'),nav=header.querySelector('.nav'),
       link=header.querySelector('.sub-btn'),menu=header.querySelector('.menu-btn'),
       small=matchMedia('(max-width:650px)');
 function place(){
   link.classList.toggle('mobile-sub',small.matches);
   if(small.matches)nav.append(link);
   else menu.before(link)
 }
 place();
 small.addEventListener('change',place)
})();
