/* Use only the website's same-origin, filtered catalogs. Never request
   an unpublished video or embed a player in the opening state. */
(()=>{
 'use strict';
 const script=document.currentScript, base=script.dataset.assets, language=script.dataset.lang;
 const prefix=language==='en'?'':language+'/';
 const start=Date.parse('2026-12-26T07:00:00-05:00');
 const known=new Set(), id=/^[\w-]{11}$/;
 const dateText=new Intl.DateTimeFormat(language,{year:'numeric',month:'short',day:'numeric',timeZone:'America/Toronto'});
 const attr=(a,cls,txt)=>{const e=document.createElement(a);if(cls)e.className=cls;if(txt)e.textContent=txt;return e};
 const fallback='img/og-default.jpg';
 function imageFailed(){
   // A late error from a previous candidate should not replace a working image.
   if(!this.complete||this.naturalWidth)return;
   if(this.getAttribute('src')===base+fallback){
     this.removeEventListener('error',imageFailed);
     this.hidden=true;this.style.display='none';return;
   }
   this.removeAttribute('srcset');this.removeAttribute('sizes');
   this.width=1200;this.height=630;
   if(this.closest('.clip'))this.style.objectFit='contain';
   this.src=base+fallback;
 }
 // The static cards can finish loading before this deferred script runs.
 for(const el of document.querySelectorAll('.card-link .thumb img, [data-clips] .clip img')){
   el.addEventListener('error',imageFailed);
   if(el.complete&&!el.naturalWidth)imageFailed.call(el);
 }
 const img=(src,w,h)=>{
   const el=attr('img');el.alt='';el.loading='lazy';el.decoding='async';
   el.width=src===fallback?1200:w;el.height=src===fallback?630:h;
   el.addEventListener('error',imageFailed);el.src=base+src;return el;
 };
 const list=async path=>{
   const res=await fetch(base+path,{mode:'same-origin',credentials:'omit',cache:'no-cache'});
   if(!res.ok)throw Error('Catalog unavailable');
   // GitHub Pages can stamp HTML and JSON a few seconds apart in one build.
   // Treat close timestamps as the same release, never as proof of withdrawal.
   const delta=Date.parse(res.headers.get('Last-Modified')||'')-Date.parse(document.lastModified);
   if(delta < -10000)return {};
   const data=await res.json();if(!Array.isArray(data))throw Error('Unavailable');
   return {rows:data,newer:delta>10000};
 };
 const schedule=document.querySelector('[data-opening] time');
 if(schedule && Date.now()>=start){
   schedule.textContent=schedule.dataset.after;
   schedule.removeAttribute('datetime');
   schedule.parentElement.querySelector('.air-label').hidden=true;
 }
 const samples=document.getElementById('sample-questions');
 if(samples){
   const field=document.getElementById('ask-q'), key=location.hash.match(/^#suggest-([a-z0-9-]+)$/);
   if(field&&key&&!field.value){
     const dict=JSON.parse(samples.textContent);
     if(Object.prototype.hasOwnProperty.call(dict,key[1]))field.value=dict[key[1]];
   }
 }
 const gallery=document.querySelector('[data-gallery]');
 if(!gallery)return;
 const view=gallery.dataset.gallery;
 const cats=[
  ['science',/\b(planet|galaxy|galaxies|black holes?|earth|ocean|space|quantum|science|asteroid|weather|volcano|stars?|animals?|insects?|sun|gravity|nature)\b/i],
  ['technology',/\b(artificial intelligence|AI|smartphones?|phones?|internet|computer|wifi|wi-fi|tracking|software|chatgpt|digital|technology|cloud|bluetooth|microchips?|pixels?|RFID)\b/i],
  ['money-and-business',/\b(bank|payment|cash|atm|poker|casino|money|business|refund|credit card|debit card|insurance|inflation|stock market|price|dollars?|debt|taxes|paychecks?)\b/i],
  ['engineering',/\b(machines?|construction|elevators?|bridges?|skyscrapers?|engineers?|engineering|tunnels?|steam engines?|manufacturing|mechanism|factory|building|electric grid|power plants?)\b/i],
  ['travel-and-transport',/\b(airports?|planes?|airplanes?|airline|runway|aircraft|flight|packing|hotels?|passports?|trains?|transportation|traffic|roads?|cars?|luggage|baggage|suitcase|subway|travel|ships?)\b/i],
  ['human-body-and-health',/\b(brain|health|medicine|dreams?|sleep|body|nerves?|memory|virus|diseases?|cells?|doctors?|hospitals?|muscles?|heart|skin|vaccines?)\b/i],
  ['history',/\b(history|historic|ancient|medieval|century|ages|archaeology)\b/i],
  ['true-stories',/\b(true story|true stories|real events?|unsolved|happened to)\b/i],
  ['food-and-drink',/\b(bake|food|bread|coffee|restaurants?|cooking|kitchen|drinks?|tea|flour|ingredients?|fruit)\b/i],
  ['politics',/\b(elections?|ballots?|vote|voter|politics|political|candidate|parliament)\b/i],
  ['society-and-government',/\b(society|emergency|government|911|cities|municipal|court|judges?|public services?|laws?|fire stations?)\b/i],
  ['culture-and-entertainment',/\b(movies?|theat(re|er)|cinema|sports?|concerts?|musicians?|games?|stadium|entertainment|culture|television)\b/i]
 ];
 const belongs=(it,category)=>{
   if(Array.isArray(it.topics)&&it.topics.length)return it.topics.includes(category);
   const selected=cats.filter(([_,re])=>re.test(it.t+' '+it.d)).map(([k])=>k);
   return selected.includes(category)||(!selected.length&&category==='everyday-life');
 };
 function card(row,thumbs){
   const link=attr('a','card-link');link.href=base+row.u;link.dataset.dest=row.id;
   const box=attr('div','thumb'),body=attr('div','card-body'),name=attr('h3','',row.t);
   name.lang=row.lang===language?language:'en';
   let src=typeof row.i==='string'&&/^img\/v\/youtube-[\w-]+-640\.webp$/.test(row.i)?row.i:null;
   const art=thumbs.find(r=>r.kind==='long'&&r.id===row.video&&typeof r.img==='string'&&/^img\/v\/youtube-[\w-]+-1280\.jpg$/.test(r.img));
   if(!src&&art)src=art.img.replace('1280.jpg','640.webp');
   if(!src&&row.latest)src='img/v/featured.webp';
   box.append(img(src||fallback,640,360));
   const time=attr('time','meta',row.dt);time.dateTime=row.dt;
   body.append(attr('p','eyebrow',row.c),name,time);
   link.append(box,body);
   const article=attr('article','card');article.append(link);return article;
 }
 function clip(r){
   const a=attr('a','clip');a.id='short-'+r.id;a.href='https://www.youtube.com/shorts/'+r.id;a.target='_blank';a.rel='noopener noreferrer';
   const name=attr('span',null,r.title);name.lang=r.lang;
   const poster=img(r.img,540,960);
   poster.sizes='(max-width: 600px) 45vw, 240px';
   poster.srcset=base+r.img.replace(/540\.webp$/,'270.webp')+' 270w, '+base+r.img+' 540w';
   a.append(poster,name);return a;
 }
 async function show(){
   // Keep verified static links when a catalog is unavailable. Only Videos needs the Shorts list.
   const [catalog,media]=await Promise.all([list(prefix+'search-index.json').catch(()=>({})),
     view==='videos'?list('thumbs.json').catch(()=>({})):{}]);
   const stories=catalog.rows||[],thumbs=media.rows||[];
   const live=stories.filter(r=>{
     if (!r||typeof r.t!=='string'||!r.t.trim()||typeof r.u!=='string'|| !id.test(r.video||'')||known.has(r.video) || typeof r.id!=='string' || !/^[a-z0-9-]+$/.test(r.id) || r.u!==prefix+'blog/'+r.id+'/' || !/^\d{4}-\d\d-\d\d$/.test(r.dt)||r.dt<'2026-12-26'||!Number.isFinite(Date.parse(r.dt)))return false;
     known.add(r.video);return true;
   });
   if(live.length)live[0].latest=true;
   // A homepage and its catalog may have different newest films.
   const featured=feature&&feature.querySelector('[data-yt]')?.dataset.yt;
   const videos=view==='topic'?live.filter(r=>belongs(r,gallery.dataset.kind)):
     view==='home'?live.filter(r=>r.video!==featured).slice(0,3):live;
   // A failed or incomplete download must not displace the links already in the HTML.
   const topics=new Set(stories.filter(r=>r&&typeof r.u==='string').map(r=>r.u));
   const count=stories.filter(r=>r&&(r.video||String(r.u).startsWith(prefix+'blog/'))).length;
   const complete=count===live.length&&[...cats.map(pair=>pair[0]),'everyday-life'].every(key=>topics.has(prefix+'topics/'+key+'/'));
   if(complete&&videos.length){
     const bucket=gallery.querySelector('[data-full]');
     const original=[...bucket.querySelectorAll('a[data-dest]')];
     const matches=original.length===videos.length&&videos.every((r,i)=>{
       const a=original[i];
       return a.dataset.dest===r.id&&a.querySelector('h3')?.textContent===r.t&&
         a.querySelector('time')?.dateTime===r.dt&&r.i&&a.querySelector('img')?.getAttribute('src')===base+r.i;
     });
     if(!matches)bucket.replaceChildren(...videos.map(r=>card(r,thumbs)));
     if(view==='home')gallery.hidden=false;else gallery.querySelector('[data-long-list]').hidden=false;
     const standby=gallery.querySelector('[data-previews]');if(standby)standby.hidden=true;
   }else if(complete&&catalog.newer){
     // A confirmed newer directory can remove the last film from any listing.
     gallery.querySelector('[data-full]').replaceChildren();
     if(view==='home')gallery.hidden=true;else gallery.querySelector('[data-long-list]').hidden=true;
   }
   // The static cards also need local dates when the catalog is absent or older.
   for(const time of gallery.querySelectorAll('[data-full] time[datetime]')){
     const day=Date.parse(time.dateTime+'T12:00:00Z');
     if(Number.isFinite(day))time.textContent=dateText.format(day);
   }
   if(view==='videos'){
     // The publisher stores the translated titles with search results. Only
     // the verified public media list can add or remove a Short here.
     const labels=new Map(stories.filter(s=>s && s.shortId && s.lang===language &&
       s.id==='short-'+s.shortId && s.u===prefix+'videos/#'+s.id && typeof s.t==='string' && s.t.trim())
       .map(s=>[s.shortId,s]));
     const shorts=thumbs.filter(r=>r&&r.kind==='short'&&id.test(r.id)&&typeof r.title==='string'&&r.title&&
       /^img\/v\/short-[\w-]{11}-[0-9a-f]{8}-540\.webp$/.test(r.img)&&r.img.startsWith('img/v/short-'+r.id+'-')&&
       Date.parse(r.published)>=start&&Date.parse(r.published)<=Date.now()).sort((a,b)=>Date.parse(b.published)-Date.parse(a.published));
     if(media.newer&&thumbs.length&&thumbs.every(r=>r&&r.kind==='long'&&id.test(r.id))){
       // The last Short was withdrawn. Keep the fallback on a failed or incomplete download.
       gallery.querySelector('[data-clips]').replaceChildren();
       gallery.querySelector('[data-short-list]').hidden=true;
     }else if(shorts.length){
       const bucket=gallery.querySelector('[data-clips]');
       const original=[...bucket.querySelectorAll('a.clip')];
       for(const r of shorts){
         const label=labels.get(r.id);
         r.lang='en';
         if(label && label.i===r.img && label.k===r.title){
           r.title=label.t;r.lang=language;
         }else if(!catalog.rows && language!=='en' && !media.newer){
           // A failed index request must not wipe the translated HTML.
           const saved=document.getElementById('short-'+r.id)?.querySelector('span');
           if(saved?.lang===language && saved.textContent){r.title=saved.textContent;r.lang=language}
         }
       }
       const matches=original.length===shorts.length&&shorts.every((r,i)=>
         original[i].id==='short-'+r.id&&original[i].getAttribute('href')==='https://www.youtube.com/shorts/'+r.id&&
         original[i].querySelector('span')?.textContent===r.title&&original[i].querySelector('span').lang===r.lang&&
         original[i].querySelector('img')?.getAttribute('src')===base+r.img);
       // A cached gallery and the JSON catalog can arrive in either order.
       const requested=()=>{
         const key=location.hash.slice(1);
         const el=/^short-[\w-]{11}$/.test(key)&&document.getElementById(key);
         return el&&bucket.contains(el)?el:null;
       };
       const prior=requested();
       if(prior&&!media.newer&&!shorts.some(r=>'short-'+r.id===prior.id))return;
       const follow=document.activeElement===prior||(!window.scrollY&&document.activeElement===document.body);
       if(!matches)bucket.replaceChildren(...shorts.map(clip));
       gallery.querySelector('[data-short-list]').hidden=false;
       if(!matches){
         // A newly inserted anchor may have missed the browser's initial fragment navigation.
         const mark=()=>{
           const current=requested();
           bucket.querySelector('[aria-current="location"]')?.removeAttribute('aria-current');
           if(current)current.setAttribute('aria-current','location');
           return current;
         };
         const active=mark();
         window.addEventListener('hashchange',mark);
         if(active&&follow){
           active.focus({preventScroll:true});
           active.scrollIntoView({block:'start'});
         }
       }
     }
   }
 }
 const load=()=>show().catch(()=>{ /* Static listings and channel links remain available. */ });
 const feature=view==='home'&&document.getElementById('latest-story');
 if(feature&&'IntersectionObserver' in window){
   const watcher=new IntersectionObserver(entries=>{
     if(entries.some(e=>e.isIntersecting)){watcher.disconnect();load()}
   },{rootMargin:'700px'});
   watcher.observe(feature);
 }else load();
})();
