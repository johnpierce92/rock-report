#!/usr/bin/env python3
"""Make the app's www/index.html from the web page (tools/page-source.html).

The app keeps the page's look and layout. It changes where data comes from (www/nhl.js),
adds live polling, a tap-to-refresh header, bundled fonts, and home-screen install support.
Run from the project folder: python3 tools/build_page.py
"""
import re

src = open("tools/page-source.html", encoding="utf-8").read()
fonts = open("tools/fontfaces.css", encoding="utf-8").read()


def rep(s, old, new, count=1):
    n = s.count(old)
    assert n == count, f"expected {count} of {old[:70]!r}, found {n}"
    return s.replace(old, new)


s = src
# ---- head
s = rep(s, '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">')
s = re.sub(r'<meta name="claude:search"[^>]*>\n', "", s)
s = re.sub(r'<link rel="preconnect"[^>]*>\n', "", s)
s = re.sub(r'<link href="https://fonts.googleapis.com/[^>]*>\n', "", s)
s = rep(s, "<title>The Rock Report</title>\n", """<title>The Rock Report</title>
<meta name="description" content="An unofficial New Jersey Devils fan app: scores, schedule, player stats and standings.">
<meta name="theme-color" content="#ce1126" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#8c0c1b" media="(prefers-color-scheme: dark)">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Rock Report">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" href="icons/icon-192.png" sizes="192x192">
<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">
""")
s = rep(s, "<style>\n:root{", "<style>\n" + fonts + ":root{")

# ---- css: room for the phone's status bar, refresh button
s = rep(s, ".hero{background:var(--hero);color:#fff;padding:14px 0 26px}",
        ".hero{background:var(--hero);color:#fff;padding:calc(14px + env(safe-area-inset-top)) 0 26px}\n"
        ".top button{all:unset;cursor:pointer;font-size:13px;padding:6px 0 6px 12px;margin:-6px 0;-webkit-tap-highlight-color:transparent}\n"
        ".top button.spin{opacity:.6}\n"
        "html{-webkit-text-size-adjust:100%}body{-webkit-tap-highlight-color:transparent;overscroll-behavior-y:none}")

# ---- markup
s = rep(s, '<span id="upd">Loading…</span>', '<button id="upd" type="button" aria-label="Refresh">Loading…</button>')
s = rep(s, "Unofficial fan page, not affiliated with the New Jersey Devils or the NHL. Stats come from the NHL's public feed and refresh every morning.",
        "Unofficial fan app, not affiliated with the New Jersey Devils or the NHL. Stats come from the NHL's public feed. Tap the update time at the top to refresh.")
s = rep(s, "<script>\n{", '<script src="nhl.js"></script>\n<script>\n{')

# ---- script: button groups that survive a refresh
s = rep(s, """function seg(sel,fn){
  const box=$(sel);
  box.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;box.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));fn(b.dataset.f)});
}""", """function seg(sel,fn){
  const box=$(sel);box._fn=fn;if(box._wired)return;box._wired=1;
  box.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;box.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));box._fn(b.dataset.f)});
}
const cur=(sel,d)=>document.querySelector(sel+' [aria-pressed=true]')?.dataset.f||d;""")

# ---- script: the loader replaces the one-time fetch of data.json
s = rep(s, """fetch('data.json',{cache:'no-cache'}).then(r=>{if(!r.ok)throw new Error('HTTP '+r.status);return r.json()}).then(render).catch(e=>{
  $('#h1').textContent='Couldn’t load';$('#sub').textContent='Reload the page to try again. ('+(e.message||e)+')';$('#upd').textContent='';
});
""", "")

# ---- render(): safe to run again on each refresh
s = rep(s, "  $('#upd').textContent='Updated '+F({month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}).format(new Date(D.generatedAt))+' ET';\n", "")
s = rep(s, "  let LIVE=null; /* filled in by the live-score subscription below */\n", "")
s = rep(s, "  const nx=games.find(", "  $('#next').hidden=true;$('#last').hidden=true;\n  const nx=games.find(")
s = rep(s, "seg('#gseg',gf);gf('up');", "seg('#gseg',gf);gf(cur('#gseg','up'));")
s = rep(s, """  $('#pchips').innerHTML=SORT.map((s,i)=>`<button data-f="${s[0]}" aria-pressed="${i===0}">${esc(s[1])}</button>`).join('');
  seg('#pchips',pf);pf('points');""", """  const pk=cur('#pchips','points');
  $('#pchips').innerHTML=SORT.map(s=>`<button data-f="${s[0]}" aria-pressed="${s[0]===pk}">${esc(s[1])}</button>`).join('');
  seg('#pchips',pf);pf(pk);""")
s = rep(s, "seg('#sseg',sf);sf('div');", "seg('#sseg',sf);sf(cur('#sseg','div'));")
s = rep(s, "' The score updates on every goal and every few minutes.'",
        "(RR.NATIVE?' Live from the NHL, checked every 15 seconds.':' Updates about once a minute.')")
s = rep(s, """  lift();
  (async()=>{
    let db=null;
    try{db=await window.claude?.use?.('db')}catch{}
    if(!db)return;
    try{db.doc('live/game').onSnapshot(snap=>{LIVE=snap.exists?snap.data():null;drawLive()},()=>{})}catch{}
  })();
  setInterval(()=>{if(LIVE)drawLive()},30000);
}""", """  lift();
  DRAW=drawLive;
  if(LIVE)drawLive();
}

/* ---- loading, refreshing and live polling ---- */
let D=null,LIVE=null,DRAW=null,busy=false,fetchedAt=0,liveT=null,lastFin=0;
const CKEY='rr-data-v1';
function stamp(){
  if(!D)return;
  const t=new Date(D.generatedAt),same=dayET(t)===dayET(new Date());
  $('#upd').textContent='Updated '+(same?'':F({month:'short',day:'numeric'}).format(t)+', ')+F({hour:'numeric',minute:'2-digit'}).format(t)+' ↻';
}
async function refresh(){
  if(busy)return;busy=true;$('#upd').classList.add('spin');
  if(!D)$('#upd').textContent='Loading…';
  try{
    const d=await RR.loadData();
    D=d;fetchedAt=Date.now();render(d);stamp();
    try{localStorage.setItem(CKEY,JSON.stringify(d))}catch{}
  }catch(e){
    if(!D){$('#h1').textContent='Couldn’t load';$('#sub').textContent='Check your connection, then tap Retry. ('+(e.message||e)+')';$('#upd').textContent='Retry ↻'}
    else $('#upd').textContent='Offline · tap to retry ↻';
  }finally{busy=false;$('#upd').classList.remove('spin');pollLive()}
}
function liveTarget(){
  if(!D)return null;
  const now=Date.now();
  return D.games.find(g=>!g.result&&g.sched==='OK'&&now>=Date.parse(g.start)-20*60e3&&now<=Date.parse(g.start)+6*3600e3)||null;
}
async function pollLive(){
  clearTimeout(liveT);liveT=null;
  const g=liveTarget();
  if(!g||document.hidden)return;
  let wait=RR.livePollMs;
  try{
    const L=await RR.loadLive(g.id);
    if(L&&L.gameId===g.id){
      LIVE=L;if(DRAW)DRAW();
      if(!/^(LIVE|CRIT)$/.test(L.state))wait=Math.max(wait,60000);
      if(/^(OFF|FINAL)$/.test(L.state)){wait=120000;if(Date.now()-lastFin>110000){lastFin=Date.now();refresh();return}}
    }
  }catch{}
  liveT=setTimeout(pollLive,wait);
}
$('#upd').addEventListener('click',()=>refresh());
document.addEventListener('visibilitychange',()=>{
  if(document.hidden){clearTimeout(liveT);liveT=null;return}
  if(Date.now()-fetchedAt>10*60e3)refresh();else pollLive();
});
setInterval(()=>{if(!document.hidden&&fetchedAt&&Date.now()-fetchedAt>30*60e3)refresh()},60e3);
setInterval(()=>{if(LIVE&&DRAW&&!document.hidden)DRAW()},30e3);
if(RR.NATIVE)document.addEventListener('click',e=>{
  const a=e.target.closest('a[target=_blank]'),B=window.Capacitor?.Plugins?.Browser;
  if(a&&B&&/^https:/.test(a.href)){e.preventDefault();B.open({url:a.href})}
});
else if('serviceWorker' in navigator&&location.protocol==='https:')navigator.serviceWorker.register('sw.js').catch(()=>{});
try{const c=JSON.parse(localStorage.getItem(CKEY));if(c&&c.games){D=c;render(c);stamp()}}catch{}
refresh();""")

open("www/index.html", "w", encoding="utf-8").write(s)
print("www/index.html", len(s.encode()), "bytes")
