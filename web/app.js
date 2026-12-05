"use strict";
const root = document.querySelector("#main");
let config, revision, busy = false;
const hash = () => location.hash.slice(1);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const go = (to) => { location.hash = to; };
const statusNames = {not_formed:"Group didn’t form",open:"Open",closed:"Joining closed",matched:"Restaurant revealed",handoff:"Grab link shared",finished:"Ended"};
const href = g => "#group/" + g.id;
const clock = t => new Intl.DateTimeFormat("en-MY", {timeZone:"Asia/Kuala_Lumpur", hour:"numeric",minute:"2-digit"}).format(new Date(1000*t));
const dateLabel = date => date ? new Intl.DateTimeFormat("en-MY",{day:"numeric",month:"short",timeZone:"UTC"}).format(new Date(date+"T00:00:00Z")) : "";
const cutoffLabel = t => dateLabel(new Date(t*1000+8*3600000).toISOString().slice(0,10))+" · "+clock(t);
const now = () => Math.floor(Date.now()/1000);
async function api(path, body) {
  const r = await fetch("/api/" + path, body === undefined ? {} :
    {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}
const options = entries => Object.entries(entries).map(([k,v]) => '<option value="'+esc(k)+'">'+esc(v)+'</option>').join("");
const checks = key => '<div class="chips">'+config.tags.map(t => '<label class="check"><input type="checkbox" name="'+key+'" value="'+esc(t)+'">'+esc(t)+'</label>').join("")+'</div>';
const amount = (key,label,low,high,placeholder) => '<label>'+label+'<input type="number" required name="'+key+'" min="'+low+'" max="'+high+'" step="1" placeholder="'+placeholder+'"></label>';
const prefs = () => amount("budget","Your meal budget (RM)",5,200,"e.g. 20")+'<fieldset><legend>Ingredients to avoid</legend>'+checks("avoid")+'</fieldset>';
const errorBox = '<p class="error" id="error" role="alert" hidden></p>';
const back = '<a class="back" href="#">← Lunch groups</a>';
const groups = rows => rows.map(g => '<article class="card group"><div><p class="tag">'+statusNames[g.state]+'</p><h2>'+esc(g.mode==="regular"?g.restaurant?.name||g.pickup:g.pickup)+'</h2><p class="muted">'+(g.mode==="regular"?esc(g.pickup)+' · ':'')+(g.lunchDate?dateLabel(g.lunchDate)+' · ':'')+esc(config.windows[g.slot])+' · '+g.count+'/'+g.capacity+' people'+(g.state==="open"?' · join by '+cutoffLabel(g.closes):'')+'</p>'+(g.mode==="regular"&&g.restaurant?'<p class="hint">Est. RM'+g.restaurant.price+' per person before fees</p>':'')+'</div><a class="btn secondary" href="'+href(g)+'">'+(g.joined?'Open':'View')+'</a></article>').join("");
const artwork = {
  search:'<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="10.8" cy="10.8" r="5.8"/><path d="m15.2 15.2 4 4"/></svg>',
  pin:'<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M19 10c0 5-7 10-7 10S5 15 5 10a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2"/></svg>',
  box:'<img class="mode-art" src="/mystery.png" alt="" draggable="false">',
  bowl:'<img class="mode-art" src="/restaurant.png" alt="" draggable="false">'
};
// Older campus groups retain rough public anchors for backward compatibility.
const legacyPickup={subang:{lat:3.0758,lon:101.5861},lakeside:{lat:3.0633,lon:101.6170}};
let nearbyPoint=null,locating=false;
function devicePoint({latitude,longitude,accuracy}){
  return [latitude,longitude,accuracy].every(Number.isFinite)&&accuracy>=0&&accuracy<=1500&&Math.abs(latitude)<=90&&Math.abs(longitude)<=180
    ? {lat:latitude,lon:longitude} : null;
}
function distanceKm(a,b){
  const rad=Math.PI/180,dLat=(b.lat-a.lat)*rad,dLon=(b.lon-a.lon)*rad;
  const h=Math.sin(dLat/2)**2+Math.cos(a.lat*rad)*Math.cos(b.lat*rad)*Math.sin(dLon/2)**2;
  return 12742*Math.asin(Math.sqrt(Math.min(1,h)));
}
function groupDistance(g){
  const pickup=g.areaPoint||legacyPickup[g.zone];
  return nearbyPoint&&pickup?distanceKm(nearbyPoint,pickup):Infinity;
}
function locationPanel(){
  return '<div class="location-panel"><button type="button" class="location-clear" id="clear-location" '+(nearbyPoint?'':'hidden')+
   '>Clear location</button><p class="location-status muted" id="location-status" role="status">'+
   (nearbyPoint?'Within 5 km':'')+'</p></div>';
}
function bindLocation(onLocate,onClear){
  const mount=document.querySelector("#top-location"),status=root.querySelector("#location-status"),clear=root.querySelector("#clear-location");
  mount.innerHTML='<button class="location-button secondary" type="button" id="locate">'+artwork.pin+'<span>Use my location</span></button>';
  const button=mount.firstElementChild,tell=message=>{status.textContent=message;};
  clear.onclick=()=>{nearbyPoint=null;clear.hidden=true;tell("Showing all locations.");onClear();};
  button.onclick=()=>{
    if(locating)return;
    if(!window.isSecureContext||!navigator.geolocation){tell("Location is unavailable here. Search by place instead.");return;}
    button.disabled=true;locating=true;tell("Finding your location…");
    const done=()=>{locating=false;button.disabled=false;return root.contains(status);};
    try{
      navigator.geolocation.getCurrentPosition(({coords})=>{
        if(!done())return;
        const point=devicePoint(coords);
        if(!point){tell("Location isn’t precise enough. Try again or search by place.");return;}
        nearbyPoint=point;clear.hidden=false;tell("Within 5 km");onLocate();
      },error=>{
        if(!done())return;
        tell(error.code===1?"Location permission is off. You can still search by place.":"Couldn’t get your location. Try again or search by place.");
      },{enableHighAccuracy:false,timeout:8000,maximumAge:0});
    }catch{if(done())tell("Couldn’t get your location. Search by place instead.");}
  };
}
function clearLocationButton(){document.querySelector("#top-location").innerHTML="";}
function publicPin(formData){
  const lat=formData.get("lat"),lon=formData.get("lon");
  if(!lat&&!lon)return null;
  if(!lat||!lon)throw new Error("Enter both coordinates for the public pickup point, or leave both blank.");
  return {lat:Number(Number(lat).toFixed(2)),lon:Number(Number(lon).toFixed(2))};
}
function bindPublicPin(form){
  const btn=form.querySelector("#public-pin"),status=form.querySelector("#pin-status");
  btn.onclick=()=>{
    if(!window.isSecureContext||!navigator.geolocation){status.textContent="Location is unavailable. Enter the public pickup coordinates instead.";return;}
    btn.disabled=true;status.textContent="Finding location…";
    const finish=(message)=>{btn.disabled=false;status.textContent=message;};
    try{
      navigator.geolocation.getCurrentPosition(({coords})=>{
        const point=devicePoint(coords);
        if(!point){finish("Location was not precise enough. Enter the public pickup coordinates instead.");return;}
        form.elements.lat.value=point.lat.toFixed(2);form.elements.lon.value=point.lon.toFixed(2);
        finish("Approximate area added. Check that this is the public pickup spot before starting the group.");
      },()=>finish("Location unavailable. Enter the public pickup coordinates instead."),{enableHighAccuracy:true,timeout:8000,maximumAge:0});
    }catch{finish("Location unavailable. Enter the public pickup coordinates instead.");}
  };
}

function placeSearch(value="", placeholder="Search neighbourhood or pickup point") {
  return '<form class="place-search" id="place-form" role="search"><label class="sr-only" for="place">Search a neighbourhood or pickup point</label>'+
    '<input id="place" type="search" value="'+esc(value)+'" placeholder="'+esc(placeholder)+'" maxlength="100">'+
    '<button aria-label="Search group orders" title="Search group orders">'+artwork.search+'</button></form>';
}
function saveFilters(query, slot) {
  try{sessionStorage.setItem("lm_filter",JSON.stringify({query,slot}));}catch{}
}
function yourGroups(data){
  const joined=data.groups.filter(g=>g.joined);
  return joined.length?'<section class="stack gap"><h2>Your groups</h2><div>'+groups(joined)+'</div></section>':'';
}
function showList(data) {
  const filters = getFilters();
  root.dataset.page="discover";
  root.innerHTML = '<section class="discover-hero"><div class="discover-lead"><h1>What’s for lunch?</h1><p>Find a lunch group or make one.</p></div>'+placeSearch(nearbyPoint?"":filters.query||"")+locationPanel()+'</section>'+
    '<nav class="discover-modes" aria-label="Lunch options"><a class="mode-tile" href="#orders"><span class="mode-title">Group<br>orders</span>'+artwork.bowl+'</a><a class="mode-tile" href="#mystery"><span class="mode-title">Mystery<br>lunch</span><span class="mode-badge">Hosted by us</span>'+artwork.box+'</a></nav>'+
    '<section class="stack discover-list"><a class="btn start-lunch" href="#create">Start a lunch group <span aria-hidden="true">＋</span></a></section>'+yourGroups(data);
  const input=root.querySelector("#place");
  root.querySelector("#place-form").onsubmit=e=>{e.preventDefault();nearbyPoint=null;saveFilters(input.value,"");go("orders");};
  bindLocation(()=>{saveFilters("","");go("orders");},()=>{});
}
function showOrders(data,mystery){
  root.dataset.page="orders";
  const filters=getFilters();
  root.innerHTML='<nav class="orders-back" aria-label="Breadcrumb"><a href="#">Home</a><span aria-hidden="true">/</span><span aria-current="page">'+(mystery?'Mystery lunch':'Group orders')+'</span></nav>'+
    '<header class="orders-heading"><h1>'+(mystery?'Mystery lunch':'Group orders')+'</h1>'+
    (mystery?(data.groups.some(g=>g.soloAvailable)?'<button type="button" class="secondary orders-create" id="solo-jump">Find a solo meal</button>':''):'<a class="btn orders-create" href="#create"><span aria-hidden="true">+</span> Start a group</a>')+
    (mystery?'<p class="muted">We pick the dish. Join a group or get a solo surprise.</p>':'')+'</header>'+
    '<section class="orders-results" aria-labelledby="orders-results-title"><div class="orders-filters">'+placeSearch(mystery||nearbyPoint?"":filters.query||"","Search a place")+
    '<div class="orders-time"><label class="sr-only" for="slot">Lunch time</label><select id="slot"><option value="">Any time</option>'+options(config.windows)+'</select></div>'+locationPanel()+'</div>'+
    '<div class="orders-results-title"><h2 id="orders-results-title" tabindex="-1">Open groups</h2><span id="results-count" aria-hidden="true"></span></div>'+
    '<div id="groups" aria-live="polite"></div></section>'+(mystery?soloTiles(data):yourGroups(data));
  const input=root.querySelector("#place"),slot=root.querySelector("#slot");
  slot.value=mystery?"":filters.slot||"";
  function filter(){
    const q=input.value.trim().toLowerCase();
    if(!mystery)saveFilters(input.value,slot.value);
    const open=data.groups.filter(g=>g.state==="open"&&!g.joined&&g.count<g.capacity&&
      (mystery?g.mode==="official":g.mode!=="official")&&(!slot.value||g.slot===slot.value)&&
      (!nearbyPoint||groupDistance(g)<=5)&&(!q||[g.pickup,g.neighbourhood,config.zones[g.zone],g.restaurant?.name].some(v=>String(v||"").toLowerCase().includes(q))));
    const filtered=Boolean(q||slot.value||nearbyPoint);
    const title=q?"No matching groups":nearbyPoint?"No groups nearby":slot.value?"No groups at this time":mystery?"No mystery groups yet":"No open groups yet";
    const detail=filtered?"Try a different area or time.":mystery?"Check back for the next lunch.":"Start a group and invite someone to lunch.";
    if(nearbyPoint)open.sort((a,b)=>groupDistance(a)-groupDistance(b));
    const display=groups(open)||'<div class="orders-empty"><img src="/empty.png" width="65" height="56" alt=""><div><h3>'+title+'</h3><p>'+detail+'</p></div>'+
      (filtered?'<button class="secondary" type="button" id="reset-orders">'+(nearbyPoint&&!q&&!slot.value?'Show all areas':'Reset filters')+'</button>':'')+'</div>';
    const target=root.querySelector("#groups");
    root.querySelector("#results-count").textContent=open.length===1?"1 available":open.length+" available";
    if(target.innerHTML!==display)target.innerHTML=display;
    const reset=target.querySelector("#reset-orders");
    if(reset)reset.onclick=()=>{input.value="";slot.value="";if(nearbyPoint)root.querySelector("#clear-location").click();else filter();root.querySelector("#orders-results-title").focus();};
  }
  root.querySelector("#place-form").onsubmit=e=>{e.preventDefault();filter();};
  input.oninput=()=>{if(nearbyPoint){nearbyPoint=null;root.querySelector("#clear-location").hidden=true;root.querySelector("#location-status").textContent="";}filter();};
  slot.onchange=filter;
  const soloJump=root.querySelector("#solo-jump");if(soloJump)soloJump.onclick=()=>{const list=root.querySelector("#solo-options");list.focus({preventScroll:true});list.scrollIntoView({block:"start"});};
  bindLocation(()=>{input.value="";filter();},filter);filter();
}

function soloTiles(data){
  const available=data.groups.filter(g=>g.soloAvailable);
  if(!available.length)return '';
  return '<section class="stack gap" id="solo-options" tabindex="-1"><h2>Eating solo?</h2><p class="hint">Get a dish recommendation without joining a group.</p>'+
    available.map(g=>'<a class="btn secondary" href="#solo/'+g.id+'">Solo surprise · '+esc(g.pickup)+'</a>').join("")+'</section>';
}
function dishCard(dish,restaurant){
  return '<article class="card choice"><p class="tag">Your mystery meal</p><h2>'+esc(dish.name)+'</h2><p>'+esc(restaurant)+' · estimated RM'+dish.price+' before fees</p><p class="hint">Confirm the exact item, current price and any ingredients with the restaurant. This does not guarantee allergy safety.</p></article>';
}
function showSolo(id,menu){
  root.dataset.page="orders";clearLocationButton();
  root.innerHTML='<a class="back" href="#mystery">← Mystery lunch</a><section class="hero page-heading"><h1>Solo surprise</h1><p class="muted">One dish, no group and no waiting.</p><p class="hint">Menu for '+esc(menu.pickup)+'. No pickup is arranged here.</p></section>'+
    '<form class="card stack" id="solo">'+prefs()+errorBox+'<div><button>Reveal my dish</button></div></form><div class="stack gap" id="solo-result" aria-live="polite"></div>';
  const form=root.querySelector("#solo"),result=root.querySelector("#solo-result");
  form.onsubmit=e=>{e.preventDefault();result.innerHTML="";submit(e,async()=>{
    const recipe=await api("solo",{group:id,...budget(new FormData(form))});
    result.innerHTML=dishCard(recipe.dish,recipe.restaurant)+(recipe.restaurantLink?'<a class="btn" rel="noopener noreferrer" target="_blank" href="'+esc(recipe.restaurantLink)+'">Open restaurant in Grab</a><p class="hint">Add the dish shown above. Nothing has been placed or paid for here.</p>':'<p class="hint">Grab checkout is unavailable.</p>');
    result.scrollIntoView({block:"nearest"});
  });};
}
function showOrganizer(){
  clearLocationButton();root.dataset.page="create";
  root.innerHTML=back+'<section class="hero page-heading"><h1>Host a mystery lunch</h1><p class="muted">Organizer only. Use one restaurant and manually verified dishes.</p></section>'+
    '<form class="card stack" id="organizer"><label>Organizer key<input required type="password" name="key" autocomplete="off"></label><label>Restaurant<input required maxlength="80" name="restaurant"></label>'+
    '<label>Restaurant page in Grab<input required type="url" name="restaurantLink"></label><label>Public pickup point<input required maxlength="100" name="pickup"></label><label>Neighbourhood<input required maxlength="80" name="neighbourhood"></label>'+
    '<label>Lunch window<select name="slot">'+options(config.windows)+'</select></label><div class="controls">'+amount("minutes","Minutes to join",1,120,20)+amount("capacity","Group size",2,10,6)+'</div>'+
    '<label>Verified dishes, one per line<textarea name="dishes" required rows="5" placeholder="Chicken rice | 16 | soy"></textarea></label><p class="hint">Use dish name | whole RM price | comma-separated tags. Enter none if none of the listed tags applies. Tags: '+esc(config.tags.join(", "))+'.</p>'+
    '<label class="check"><input required type="checkbox" name="checked">I checked prices and ingredient information for all these dishes.</label>'+
    '<div class="controls"><label>Pickup latitude (optional)<input type="number" min="-90" max="90" step="any" name="lat"></label><label>Pickup longitude (optional)<input type="number" min="-180" max="180" step="any" name="lon"></label></div>'+errorBox+'<button>Publish mystery lunch</button></form>';
  const form=root.querySelector("#organizer");
  form.onsubmit=e=>{e.preventDefault();submit(e,async()=>{
    const f=new FormData(form);
    const dishes=f.get("dishes").split(/\r?\n/).filter(line=>line.trim()).map(line=>{
      const v=line.split("|").map(s=>s.trim());
      if(v.length!==3||!v[2])throw new Error("Each dish needs a name, price and tags (or none).");
      return {name:v[0],price:Number(v[1]),contains:v[2].toLowerCase()==="none"?[]:v[2].toLowerCase().split(",").map(t=>t.trim()),checked:f.has("checked")};
    });
    const out=await api("official",{key:f.get("key"),restaurant:f.get("restaurant"),restaurantLink:f.get("restaurantLink"),pickup:f.get("pickup"),neighbourhood:f.get("neighbourhood"),slot:f.get("slot"),minutes:+f.get("minutes"),capacity:+f.get("capacity"),point:publicPin(f),dishes});
    go("group/"+out.id);
  });};
}

function getFilters(){try{return JSON.parse(sessionStorage.getItem("lm_filter"))||{}}catch{return {}}}
function optionCard(i) {
  return '<fieldset class="stack restaurant-option"><legend>Restaurant '+i+'</legend><label>Name<input required maxlength="80" name="restaurant" placeholder="Restaurant on GrabFood"></label>'+
    amount("price","Estimated meal price (RM, before fees)",5,200,18)+
    '</fieldset>';
}
function showCreate(){
  root.dataset.page="create";
  root.innerHTML=back+'<section class="hero page-heading"><h1>Start a lunch group</h1><p class="muted">Set a pickup point and choose where your group could eat.</p></section><form id="create" class="stack lunch-form"><section class="form-section stack"><h2>When and where</h2>'+
    '<label>Lunch window<select name="slot">'+options(config.windows)+'</select></label>'+
    '<label>Public pickup point<input required maxlength="100" name="pickup" placeholder="E.g. Library main entrance"></label><p class="hint">Use a public place, not a home address.</p><label>Neighbourhood<input required name="neighbourhood" maxlength="80" placeholder="E.g. SS15, Subang Jaya"></label>'+
    '<details class="pickup-pin"><summary>Show this group in nearby search</summary><p class="hint">Set an approximate map point for the public pickup spot above. The area will be public.</p><div class="controls"><label>Latitude<input name="lat" type="number" min="-90" max="90" step="any" inputmode="decimal"></label><label>Longitude<input name="lon" type="number" min="-180" max="180" step="any" inputmode="decimal"></label></div><button class="secondary" type="button" id="public-pin">Use my location for this public pickup</button><p id="pin-status" class="hint" role="status"></p></details>'+
    '<div class="controls">'+amount("minutes","Minutes to join",5,120,20)+amount("capacity","Group size",2,10,4)+'</div></section><section class="form-section stack"><h2>Your preferences</h2>'+prefs()+'</section>'+
    '<section class="form-section stack"><h2>Choose the restaurant</h2><p class="hint">Everyone can see this restaurant before joining.</p><div class="stack" id="choices">'+optionCard(1)+'</div></section><div class="form-footer">'+errorBox+'<button>Start group</button></div></form>';
  const form = document.querySelector("#create"), filter=getFilters();
  clearLocationButton();
  bindPublicPin(form);
  if(filter.slot) form.elements.slot.value=filter.slot;
  form.elements.minutes.value=20;
  form.elements.capacity.value=4;

  form.onsubmit=e=>{e.preventDefault();const f=new FormData(form);submit(e,()=>api("groups",{
    mode:"regular",neighbourhood:f.get("neighbourhood"),point:publicPin(f),slot:f.get("slot"),pickup:f.get("pickup"),minutes:+f.get("minutes"),capacity:+f.get("capacity"),
    ...budget(f),options:f.getAll("restaurant").map((name,n)=>({name,price:+f.getAll("price")[n],
      checked:false,contains:[]}))
  }).then(g=>go("group/"+g.id)));};
}
const budget = f=>({budget:+f.get("budget"),avoid:f.getAll("avoid")});
const btn=(action,label,cls="")=>'<button type="button" class="'+cls+'" data-action="'+action+'">'+label+'</button>';
function showGroup(g){
  root.dataset.page="group";
  clearLocationButton();
  let body="";
  const regular=g.mode==="regular", official=g.mode==="official", canLink=(regular&&g.count>=2&&(g.state==="open"||g.state==="closed"))||g.state==="matched"||g.state==="handoff";
  if(regular&&g.restaurant)body+='<article class="card"><h2>'+esc(g.restaurant.name)+'</h2><p class="hint">Estimated RM'+g.restaurant.price+' per person, before Grab fees.</p></article>';
  if(official&&g.meal&&g.state!=="finished")body+=dishCard(g.meal,g.restaurant?.name);
  if(official&&g.state==="not_formed")body+='<p class="notice">Not enough people with a matching dish. No group order was placed.</p>';
  if(official&&g.soloAvailable&&(g.state==="not_formed"||!g.joined&&!g.host||g.state==="matched"&&!g.meal&&!g.host))body+='<div><a class="btn secondary" href="#solo/'+g.id+'">Get a solo surprise instead</a></div>';
  if((g.joined||g.host) && g.state==="open") {
    body+='<section class="card invite-card"><div><h2>Invite classmates</h2><p class="hint">Share the link so they can join.</p></div><button type="button" id="copy" class="secondary">Copy link</button><span id="copied" role="status"></span></section>';
  }
  if(!g.joined && !g.host && g.state==="open" && g.count<g.capacity){
    body+='<form class="card stack" id="join"><h2>Join this group</h2>'+(official?'<p class="hint">At least two people are needed. Your dish is revealed at the deadline. Joining does not place an order.</p>':'')+''+(regular?amount("budget","Your meal budget (RM)",5,200,"e.g. 20"):prefs())+'<div><button>Join group</button></div></form>';
  } else if(!g.joined && !g.host && g.state==="open") {
    body+='<p class="notice">'+(g.state==="open"?"This group is full.":"This group is no longer accepting members.")+'</p>';
  } else if(!regular&&!official&&(g.state==="open" || g.state==="closed")){

    body+='<div class="card stack"><h2>Restaurant match</h2><p>'+g.fits+' of '+g.optionCount+' option'+(g.optionCount===1?'':'s')+' fit the group’s current preferences. Estimates exclude Grab fees.</p>'+
      (g.count<2?'<p class="hint">At least two people are needed before the reveal.</p>':g.fits===0?'<p class="hint">No common option. The host can close this group and start one with different restaurants.</p>':'')+
      '<div class="actions">'+(g.host?(g.count>=2&&g.fits>0?btn("reveal","Reveal restaurant"):"")+btn("cancel","Close group","secondary danger"):(g.state==="open"?btn("leave","Leave group","secondary"):""))+'</div></div>';
  }
  if(official&&g.joined&&g.state==="open"&&g.myPreferences){
    const p=g.myPreferences;
    body+='<section class="card stack"><h2>Your preferences</h2><p class="hint">RM'+p.budget+' meal budget · '+(p.avoid.length?'Avoid: '+esc(p.avoid.join(", ")):'No ingredients flagged')+'</p><details><summary>Edit preferences</summary><form id="edit-pref" class="stack gap">'+prefs()+'<button>Save preferences</button></form></details></section>';
  }
  if((regular||official)&&(g.joined||g.host)&&(g.state==="open"||g.state==="closed")&&(!regular||!canLink||g.host)){
    body+='<section class="card stack"><h2>'+(official?"Dishes reveal at the deadline":canLink?"Group ready":"Waiting for the group")+'</h2><p class="hint">'+(official?"At least two people are needed. We pick your dish at the deadline, then the host shares the Grab link. Nothing has been ordered yet.":canLink?"There are enough people. The Grab link is the next step.":"The host can share the Grab link once there are two people.")+'</p><div class="actions">'+
      (g.host?btn("cancel","Close group","secondary danger"):g.state==="open"?btn("leave","Leave group","secondary"):"")+'</div></section>';
  }
  if(official&&g.state==="matched"&&!g.meal&&!g.host&&g.joined)body+='<p class="notice">No dish was assigned to you. You were not included in this group order.</p>';
  if(g.choice && g.state!=="finished"){
    body+='<article class="card choice"><p class="tag">Your restaurant</p><h2>'+esc(g.choice.name)+'</h2><p>Estimated RM'+g.choice.price+' per meal, before fees.</p><p class="hint">Check actual prices, availability and ingredient information in Grab or with the restaurant. This is not an allergy-safety guarantee.</p></article>';
  }
  if(regular&&canLink&&g.joined&&!g.host&&g.state==="open")body+='<div class="actions">'+btn("leave","Leave group","secondary")+'</div>';
  if(canLink&&(g.host||g.joined&&(!official||g.meal))) {
    body+='<section class="card stack"><h2>Order together in Grab</h2>'+
      (g.state==="handoff"&&config.demo?'<p class="notice">Group link saved.</p>':g.link?'<div><a class="btn" rel="noopener noreferrer" target="_blank" href="'+esc(g.link)+'">Open group order in Grab</a></div>':
      '<p class="muted">Waiting for the host to share their GrabFood Group Order link.</p>')+
      '<p class="hint">'+(official?"Add the dish shown above and check the final price in Grab.":"Choose your items and payment option inside Grab.")+' LunchMatch can’t see whether anyone paid or received food.</p>'+
      (g.host?'<form id="link" class="stack"><label>GrabFood Group Order link<input required type="url" maxlength="1000" name="link" placeholder="Paste the share link from Grab"></label><div class="actions"><button>'+(g.link?'Replace link':'Share Grab link')+'</button>'+
      (g.link?btn("finish","End lunch","secondary"):btn("cancel","Close group","secondary danger"))+'</div></form>':'')+'</section>';
  }
  if(g.joined && g.state==="finished") {
    body+=g.feedbackSent?'<p class="notice">Feedback saved. Thanks for trying LunchMatch.</p>':g.completedLunch?
      '<form id="feedback" class="card stack"><h2>How did lunch go?</h2><div class="controls">'+amount("minutes","Wait time (min)",0,240,15)+amount("saved","Amount saved (RM)",-100,200,0)+'</div><p class="hint">Enter 0 if you didn’t save, or a negative amount if ordering together cost more.</p><label>Would you use LunchMatch again?<select name="again"><option value="yes">Yes</option><option value="no">No</option></select></label><div><button>Save feedback</button></div></form>':'<p class="notice">The host closed this group.</p>';
  }
  const details=[
    ["Pickup", (g.lunchDate?dateLabel(g.lunchDate)+" · ":"")+config.windows[g.slot]+" MYT"], ["People",g.count+" / "+g.capacity],
    ...(g.state==="open"?[["Join by",cutoffLabel(g.closes)]]:[])
  ];
  root.innerHTML=back+'<section class="hero page-heading"><p class="tag group-status" data-state="'+g.state+'">'+(g.joined&&!g.host&&g.state==="open"?(official?"Joined · waiting for reveal":"You’re in"):statusNames[g.state])+'</p><h1>'+esc(g.pickup)+'</h1>'+ (config.zones[g.zone]?'<p class="muted">'+esc(config.zones[g.zone])+'</p>':'')+'<dl class="group-facts">'+details.map(([k,v])=>'<div><dt>'+k+'</dt><dd>'+esc(v)+'</dd></div>').join("")+'</dl></section><div class="stack">'+errorBox+body+'</div>';
  const action=(kind,data={})=>api("groups/"+g.id+"/"+kind,data).then(async()=>{await refresh(true);if(kind==="join"&&!g.joined)window.scrollTo(0,0);});
  root.querySelectorAll("[data-action]").forEach(el=>el.onclick=e=>submit(e,()=>action(el.dataset.action)));
  for(const [id,handler] of [["join",f=>budget(f)],["link",f=>({link:f.get("link")})],["feedback",f=>({minutes:+f.get("minutes"),saved:+f.get("saved"),again:f.get("again")==="yes"})]]){
    const form=document.querySelector("#"+id); if(form)form.onsubmit=e=>{e.preventDefault();submit(e,()=>action(id,handler(new FormData(form))));};
  }
  const edit=root.querySelector("#edit-pref");
  if(edit){
    edit.elements.budget.value=g.myPreferences.budget;
    edit.querySelectorAll('input[name="avoid"]').forEach(el=>{el.checked=g.myPreferences.avoid.includes(el.value);});
    edit.onsubmit=e=>{e.preventDefault();submit(e,()=>action("join",budget(new FormData(edit))));};
  }
  const c=document.querySelector("#copy"); if(c)c.onclick=async()=>{const s=document.querySelector("#copied");try{await navigator.clipboard.writeText(location.href);s.textContent="Copied.";}catch{s.textContent="Copy the address from your browser to share."; }};
}
async function submit(e, fn){
  if(busy)return;
  const button=e.submitter||e.currentTarget, err=document.querySelector("#error");
  busy=true; button.disabled=true; if(err)err.hidden=true;
  try{await fn();}catch(error){if(err){err.textContent=error.message;err.hidden=false;err.scrollIntoView({block:"nearest"});}}finally{busy=false;button.disabled=false;}
}
function updateDock(route,group){
  const current=route==="create"||route==="organize"?"create":
    route==="mystery"||route.startsWith("solo/")||group?.mode==="official"?"mystery":
    route==="orders"||route.startsWith("group/")?"orders":"home";
  for(const link of document.querySelectorAll(".bottom-dock a")){
    if(link.dataset.nav===current)link.setAttribute("aria-current","page");
    else link.removeAttribute("aria-current");
  }
}
async function refresh(force=false){
  const route=hash();
  if(force)updateDock(route);
  try{
    if(!config){config=await api("config");document.body.classList.toggle("demo",config.demo===true);}
    if(!force && (busy || locating || root.contains(document.activeElement) && /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName))) return;
    if(route==="create"){if(force)showCreate();return;}
    if(route==="organize"){if(force)showOrganizer();return;}
    if(/^solo\/[A-Za-z0-9_-]{12}$/.test(route)){if(force){const id=route.slice(5),menu=await api("groups/"+id);if(hash()===route)showSolo(id,menu);}return;}
    const detail=/^group\/[A-Za-z0-9_-]{12}$/.test(route);
    const data=await api(detail?"groups/"+route.slice(6):"groups");
    if(hash()!==route)return;
    const next=route+JSON.stringify(data);
    if(force || revision!==next){revision=next;if(detail){updateDock(route,data);showGroup(data);}else if(route==="orders"||route==="mystery")showOrders(data,route==="mystery");else showList(data);}
  }catch(error){if(force&&hash()===route){clearLocationButton();root.innerHTML=back+'<p class="error" role="alert">'+esc(error.message)+'</p>';}}
}
addEventListener("hashchange",()=>refresh(true));
refresh(true);
setInterval(()=>{if(document.visibilityState==="visible" && hash()!=="create")refresh(false);},5000);
