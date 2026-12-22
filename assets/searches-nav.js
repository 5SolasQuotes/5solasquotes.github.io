/* searches-nav.js - adds a "Searches" link to the menu on every page, and a "Library searches" section on the home page.
   Loaded by a small block at the end of site.js. If anything here fails, the rest of the site is not affected. */
(function(){try{
var cssHref=(document.querySelector('link[rel=stylesheet]')||{getAttribute:function(){return 'assets/style.css'}}).getAttribute('href')||'assets/style.css';
var pre=cssHref.split('assets/style.css')[0];
// 1. menu link
var nav=document.querySelector('header.site nav');
if(nav&&!nav.querySelector('a[href$="searches.html"]')){
 var a=document.createElement('a');a.href=pre+'searches.html';a.textContent='Searches';
 var about=nav.querySelector('a[href$="about.html"]');
 if(about)nav.insertBefore(a,about);else nav.insertBefore(a,nav.querySelector('.themewrap'));
}
// 2. home page section
var hero=document.querySelector('main .hero');
if(!hero||document.getElementById('srhome'))return;
var target=null;[].forEach.call(document.querySelectorAll('main h2.sect'),function(h){if(!target&&/^\s*Recently added/i.test(h.textContent))target=h.closest('section')||h.parentNode});
if(!target)return;
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}
var MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
function fdate(d){var m=/^(\d{4})-(\d\d)-(\d\d)/.exec(d||'');if(!m)return '';var s=MON[+m[2]-1]+' '+(+m[3]);return +m[1]===new Date().getFullYear()?s:s+', '+m[1]}
function num(n){return n==null?'':Number(n).toLocaleString('en-US')}
function safeUrl(u){u=String(u||'');return /^https:\/\//i.test(u)?u:'#'}
fetch(pre+'assets/searches.json?t='+Date.now()).then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(L){
 if(!Array.isArray(L))return;L=L.filter(function(e){return e&&e.n&&e.u});if(!L.length)return;
 var idx=L.map(function(e,i){return {e:e,i:i}});
 idx.sort(function(a,b){var x=a.e.d||'',y=b.e.d||'';return x<y?1:x>y?-1:b.i-a.i});
 var top3=idx.slice(0,3).map(function(o){return o.e}),cnt={};
 L.forEach(function(e){var c=e.c||'Other';cnt[c]=(cnt[c]||0)+1});
 var tops=Object.keys(cnt).sort(function(a,b){if(a==='Other')return 1;if(b==='Other')return -1;return cnt[b]-cnt[a]||(a<b?-1:1)});
 if(!document.getElementById('srhome-css')){var st=document.createElement('style');st.id='srhome-css';st.textContent=
  '.srh-list{list-style:none;padding:0;margin:.3rem 0 0}.srh-list li{padding:.7rem 0;border-bottom:1px solid var(--rule)}'+
  '.srh-list a{font-size:1.1rem;line-height:1.3;display:block;text-decoration:none;color:var(--accent)}.srh-list a:hover{text-decoration:underline}'+
  '.srh-m{font:.8rem system-ui,sans-serif;color:var(--muted);margin-top:.25rem}'+
  '.srh-t{display:flex;flex-wrap:wrap;gap:8px;margin:.9rem 0 0;font-family:system-ui,sans-serif}'+
  '.srh-t a{font-size:.9rem;min-height:40px;display:inline-flex;align-items:center;padding:0 .95rem;border-radius:999px;border:1px solid var(--rule);background:var(--card);color:var(--ink);text-decoration:none}'+
  '.srh-t a:hover{border-color:var(--accent);color:var(--accent)}.srh-t a.all{border-color:var(--accent);color:var(--accent)}';document.head.appendChild(st)}
 var sec=document.createElement('section');sec.id='srhome';
 sec.innerHTML='<h2 class="sect">Library searches <a class="linkbtn" href="'+pre+'searches.html">See all '+L.length+'</a></h2>'+
  '<p class="lede">Searches across a theology library, each saved with every passage found.</p><ul class="srh-list">'+
  top3.map(function(e){return '<li><a href="'+esc(safeUrl(e.u))+'" target="_blank" rel="noopener">'+esc(e.n)+'</a><div class="srh-m">'+
   [e.t,fdate(e.d),e.b!=null?num(e.b)+' books':'',e.p!=null?num(e.p)+' passages':''].filter(Boolean).map(esc).join(' · ')+'</div></li>'}).join('')+
  '</ul><div class="srh-t">'+tops.map(function(c){return '<a href="'+pre+'searches.html#topic='+encodeURIComponent(c)+'">'+esc(c)+' <span style="color:var(--muted);margin-left:.35rem">'+cnt[c]+'</span></a>'}).join('')+
  '<a class="all" href="'+pre+'searches.html">All '+L.length+' searches →</a></div>';
 target.parentNode.insertBefore(sec,target);
}).catch(function(){});
}catch(e){}})();
