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
const mealLabel = g => g.meetAt ? clock(g.meetAt) : config.windows[g.slot] || "Time not set";
const mealPeriod = g => {
  if(g.slot==="unscheduled") return "unscheduled";
  const hour=g.meetAt ? (new Date(g.meetAt*1000).getUTCHours()+8)%24 : Number(config.windows[g.slot]?.slice(0,2));
  return hour<12?"morning":hour<17?"afternoon":"evening";
};
const mealSchedule = () => '<div class="create-pair meal-schedule"><label>Date (MYT)<input name="mealDate" type="date" required></label><label>Time (MYT)<input name="mealTime" type="time" required></label></div>';
const fillMealDate = form => {
  const today=new Date(Date.now()+8*3600000).toISOString().slice(0,10);
  form.elements.mealDate.min=today;
  form.elements.mealDate.value=today;
};
const meeting = f => f.get("mealDate")+"T"+f.get("mealTime");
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
const avoidFields = () => '<fieldset><legend>Ingredients to avoid</legend>'+checks("avoid")+'</fieldset>';
const errorBox = '<p class="error" id="error" role="alert" hidden></p>';
const back = '<a class="back" href="#">← Group orders</a>';
const pickupDirectionsLink = g => {
  const pin = g.pickupPin;
  if (!pin || !Number.isFinite(pin.lat) || !Number.isFinite(pin.lon) ||
      Math.abs(pin.lat)>90 || Math.abs(pin.lon)>180) return "";
  const dest = encodeURIComponent(pin.lat+","+pin.lon);
  return '<a class="btn secondary map-action pickup-directions" aria-label="Directions in Google Maps" href="https://www.google.com/maps/dir/?api=1&amp;destination='+dest+'" target="_blank" rel="noopener noreferrer">'+artwork.pin+'<span>Directions</span></a>';
};
const groups = rows => rows.map(g => '<article class="card group"><div><p class="tag">'+(g.endReason==='cancelled'?'Cancelled':statusNames[g.state])+'</p><h2>'+esc(g.mode==="regular"?g.restaurant?.name||g.pickup:g.pickup)+'</h2><p class="muted">'+(g.mode==="regular"?esc(g.pickup)+' · ':'')+(g.lunchDate?dateLabel(g.lunchDate)+' · ':'')+esc(mealLabel(g))+' · '+g.count+'/'+g.capacity+' people'+(g.state==="open"?' · join by '+cutoffLabel(g.closes):'')+'</p>'+(g.mode==="regular"&&g.restaurant?.price!=null?'<p class="hint">Est. RM'+g.restaurant.price+' per person before fees</p>':'')+'</div><div class="group-card-actions">'+pickupDirectionsLink(g)+'<a class="btn secondary" href="'+href(g)+'">'+(g.joined?'Open':'View')+'</a></div></article>').join("");
function dishCard(dish, restaurant){
  return '<article class="card choice"><p class="tag">Your mystery meal</p><h2>'+esc(dish.name)+'</h2><p>'+esc(restaurant)+' &middot; Estimated RM'+esc(dish.price)+' before fees</p><p class="hint">Confirm the item, price and ingredients in Grab or with the restaurant.</p></article>';
}
const artwork = {
  shared:'<img class="mode-art" src="/shared-meals.png" alt="" draggable="false">',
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
  const pickup=g.pickupPin||g.areaPoint||legacyPickup[g.zone];
  return nearbyPoint&&pickup?distanceKm(nearbyPoint,pickup):Infinity;
}
function locationPanel(){
  return '<div class="location-panel"><button type="button" class="location-clear" id="clear-location" aria-label="Clear location" title="Clear location" '+(nearbyPoint?'':'hidden')+
   '><svg viewBox="0 0 20 20" aria-hidden="true"><path d="m6 6 8 8m0-8-8 8"/></svg></button><p class="location-status muted" id="location-status" role="status">'+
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

function placeSearch(value="", placeholder="Search an area") {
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
  root.innerHTML = '<section class="discover-hero"><div class="discover-lead"><h1>What are we eating?</h1><p>Find a group nearby or try a mystery meal.</p></div>'+placeSearch(nearbyPoint?"":filters.query||"")+locationPanel()+'</section>'+
    '<nav class="discover-modes" aria-label="Lunch options"><a class="mode-tile" href="#orders"><span class="mode-title">Group orders</span>'+artwork.bowl+'</a><a class="mode-tile" href="#mystery"><span class="mode-title">Mystery meal</span>'+artwork.box+'</a></nav>'+
    yourGroups(data);
  const input=root.querySelector("#place");
  root.querySelector("#place-form").onsubmit=e=>{e.preventDefault();nearbyPoint=null;saveFilters(input.value,"");go("orders");};
  bindLocation(()=>{saveFilters("","");go("orders");},()=>{});
}
function showMysteryHome(){
  root.dataset.page="orders";
  clearLocationButton();
  root.innerHTML='<header class="orders-heading mystery-heading"><h1>Mystery meal</h1></header>'+
    '<nav class="discover-modes mystery-choices" aria-label="Mystery meal options">'+
    '<a class="mode-tile" href="#mystery/group"><span class="mode-title">Group</span><span class="mode-badge">Join a meal group</span>'+artwork.shared+'</a>'+
    '<a class="mode-tile" href="#mystery/solo"><span class="mode-title">Solo</span><span class="mode-badge">Get one dish picked for you</span>'+artwork.bowl+'</a></nav>'+
    (config.boxPilot?'<section class="pilot-teaser"><div><p class="eyebrow">PILOT PREVIEW</p><h2>A real Mystery Box</h2><p>See the fixed-price box flow. Orders open only after our team verifies a restaurant and pickup point.</p></div><a class="btn secondary" href="#mystery/pilot">See how it works</a></section>':"");
  const groupArt=root.querySelector('a[href="#mystery/group"] img');
  const restoreArt=()=>{groupArt.src="/mystery.png";};
  groupArt.addEventListener("error",restoreArt,{once:true});
  if(groupArt.complete&&!groupArt.naturalWidth)restoreArt();
}

async function showMysteryPilot(){
  clearLocationButton();
  root.dataset.page="orders";
  const data=await api("pilot");
  if(hash()!=="mystery/pilot")return;
  const o=data.offer, order=data.order;
  const summary=o?'<div class="pilot-offer"><p class="eyebrow">ONE CAMPUS · ONE RESTAURANT</p><h2>'+esc(o.category)+' · RM'+(o.priceCents/100).toFixed(2)+'</h2><p>'+esc(o.portion)+'</p><dl class="pilot-facts"><div><dt>Platform</dt><dd>'+esc(o.platform)+'</dd></div><div><dt>Restaurant</dt><dd>'+esc(o.restaurant)+'</dd></div><div><dt>Pickup</dt><dd>'+esc(o.pickup)+'</dd></div><div><dt>Pickup time</dt><dd>'+cutoffLabel(o.pickupAt)+'</dd></div><div><dt>Booking closes</dt><dd>'+cutoffLabel(o.closes)+'</dd></div><div><dt>Boxes left</dt><dd>'+o.remaining+'</dd></div></dl><p class="hint">Known ingredient labels: '+(o.ingredients.length?esc(o.ingredients.join(", ")):"No verified labels")+'. The exact dish is hidden until handover.</p></div>':'<div class="pilot-offer"><h2>First box is being prepared</h2><p>We are checking a restaurant, the full delivered price and a staffed campus pickup point. No payment is being taken yet.</p></div>';
  const orderText=order?'<section class="card pilot-status"><h2>Your box</h2><p>Order '+esc(order.id)+' · '+esc(order.state.replace("_"," "))+'</p><p class="hint">Payment is confirmed only after the payment provider reports success. If you need help, use the contact shown in the offer.</p></section>':"";
  const checkout=o&&o.checkoutReady&&o.remaining>0&&!order?
    '<form id="pilot-checkout" class="pilot-checkout"><fieldset><legend>Food restrictions</legend>'+checks("avoid")+'</fieldset><p class="hint">This first pilot cannot safely serve anyone who needs an ingredient exclusion. Select any restriction to see the eligibility message before paying.</p><label class="check"><input type="checkbox" name="agree" required>I agree to the fixed price, pickup time and cancellation policy shown above.</label><p id="pilot-error" class="error" role="alert" hidden></p><button>Continue to secure test checkout</button></form>':"";
  root.innerHTML='<a class="back" href="#mystery">← Mystery meal</a><section class="hero page-heading"><p class="eyebrow">LIMITED PILOT · TEST PAYMENTS ONLY</p><h1>Mystery Box</h1><p class="muted">You know the boundaries before paying. The dish is revealed at pickup.</p></section>'+
    summary+orderText+(o?'<section class="pilot-policy card"><h2>Before you decide</h2><p>'+esc(o.policy)+'</p><p class="hint">Questions or a problem? '+esc(o.contact)+'</p></section>':'')+
    checkout+'<section class="pilot-steps"><article class="card"><span class="pilot-number">01</span><h2>Check the boundaries</h2><p>See the full fixed price, portion, pickup time, ingredient information and cancellation rules.</p></article><article class="card"><span class="pilot-number">02</span><h2>Pay through a hosted checkout</h2><p>Only the test checkout is wired up now. No live orders open until the restaurant, price, pickup permission and refund process are verified.</p></article><article class="card"><span class="pilot-number">03</span><h2>We buy and hand over</h2><p>Our operator orders from the selected restaurant and checks each box at the campus pickup point. If unavailable, we ask before replacing it or refund.</p></article></section>';
  const form=root.querySelector("#pilot-checkout");
  if(form)form.onsubmit=async e=>{
    e.preventDefault();
    const button=form.querySelector("button"), error=form.querySelector("#pilot-error");
    button.disabled=true;error.hidden=true;
    try{
      const f=new FormData(form);
      const result=await api("pilot/checkout",{avoid:f.getAll("avoid"),agree:f.has("agree")});
      location.assign(result.url);
    }catch(exc){error.textContent=exc.message;error.hidden=false;button.disabled=false;}
  };
}

let soloQuery="";
function showMysterySolo(data){
  root.dataset.page="orders";
  root.innerHTML='<header class="orders-heading mystery-heading solo-heading"><h1>Solo mystery meal</h1><p class="hint">We pick the dish. You order in Grab.</p></header>'+
    '<section class="solo-discovery" aria-label="Find solo menus">'+placeSearch(soloQuery,"Search an area")+locationPanel()+
    '<div id="solo-menus" aria-live="polite"></div></section>';
  const input=root.querySelector("#place"), result=root.querySelector("#solo-menus");
  const searchButton=root.querySelector("#place-form button");
  searchButton.setAttribute("aria-label","Search solo menus");
  searchButton.title="Search solo menus";
  const filter=()=>{
    soloQuery=input.value;
    const query=soloQuery.trim().toLowerCase();
    const items=data.groups.filter(g=>g.soloAvailable&&(!nearbyPoint||groupDistance(g)<=5)&&
      (!query||[g.pickup,g.neighbourhood,config.zones[g.zone]].some(v=>String(v||"").toLowerCase().includes(query))));
    if(nearbyPoint)items.sort((a,b)=>groupDistance(a)-groupDistance(b));
    const display=soloTiles(items,input.value.trim(),Boolean(nearbyPoint));
    if(result.innerHTML!==display)result.innerHTML=display;
  };
  root.querySelector("#place-form").onsubmit=e=>{e.preventDefault();filter();};
  input.oninput=filter;
  result.onclick=e=>{
    if(!e.target.closest("#clear-solo-search"))return;
    input.value="";
    filter();
    input.focus();
  };
  bindLocation(filter,filter);
  filter();
}

async function showOrders(data,mystery){
  root.dataset.page="orders";
  const filters=getFilters();
  root.innerHTML=(mystery?
    '<header class="orders-heading mystery-heading"><h1>Group mystery meal</h1></header>':
    '<header class="orders-heading"><h1>Group orders</h1><a class="btn orders-create" href="#create"><span aria-hidden="true">+</span> Start a group</a></header>')+
    '<section class="orders-results" aria-labelledby="orders-results-title"><div class="orders-filters">'+placeSearch(mystery||nearbyPoint?"":filters.query||"","Search")+
    '<div class="orders-time"><label class="sr-only" for="slot">Meal time</label><select id="slot"><option value="">Any time</option><option value="morning">Morning</option><option value="afternoon">Afternoon</option><option value="evening">Evening</option>'+(mystery?'':'<option value="unscheduled">Time not set</option>')+'</select></div>'+locationPanel()+'</div>'+
    '<div class="orders-results-title"><h2 id="orders-results-title" tabindex="-1">Open groups</h2><span id="results-count" aria-hidden="true"></span></div>'+
    '<div id="groups" aria-live="polite"></div></section>'+(mystery?yourGroups({groups:data.groups.filter(g=>g.mode==="official")}):yourGroups(data));
  const input=root.querySelector("#place"),slot=root.querySelector("#slot");
  if(!mystery&&config.lunchIntent) {
    const intent=await api("intent");
    const section=document.createElement("section");
    section.className="intent-section";
    section.innerHTML='<h2>Looking for lunch?</h2><p class="muted">No group yet? Leave your lunch preferences for two hours. You can change your mind anytime.</p>'+
      (intent.intent?'<div class="intent-saved"><p><strong>Saved for '+esc(config.zones[intent.intent.zone])+'</strong> · '+esc(config.windows[intent.intent.slot])+' · up to RM'+intent.intent.budget+'</p><p class="hint">'+intent.similarCount+' other student'+(intent.similarCount===1?'':'s')+' in the same campus area and time window. Budget and ingredient preferences still need checking before forming a group.</p><button type="button" class="secondary" id="remove-intent">Remove intent</button></div>':
      '<form id="intent-form" class="intent-form"><label>Campus area<select name="zone">'+options(config.zones)+'</select></label><label>Lunch time<select name="slot">'+options(config.windows)+'</select></label>'+amount("budget","Maximum meal budget (RM)",5,200,"25")+avoidFields()+'<p class="hint">Ingredient labels are preferences, not an allergy safety guarantee. No order will be placed automatically.</p><p class="error" id="intent-error" role="alert" hidden></p><button>Leave lunch intent</button></form>');
    root.querySelector(".orders-results").after(section);
    const form=section.querySelector("#intent-form");
    if(form)form.onsubmit=async e=>{e.preventDefault();const button=form.querySelector("button");button.disabled=true;try{const f=new FormData(form);await api("intent",{zone:f.get("zone"),slot:f.get("slot"),budget:+f.get("budget"),avoid:f.getAll("avoid")});refresh(true);}catch(error){const box=form.querySelector("#intent-error");box.textContent=error.message;box.hidden=false;button.disabled=false;}};
    const remove=section.querySelector("#remove-intent");
    if(remove)remove.onclick=async()=>{remove.disabled=true;try{const response=await fetch("/api/intent",{method:"DELETE"});if(!response.ok)throw new Error("Could not remove intent.");refresh(true);}catch{remove.disabled=false;}};
  }
  slot.value=!mystery&&["morning","afternoon","evening","unscheduled"].includes(filters.slot)?filters.slot:"";
  function filter(){
    const q=input.value.trim().toLowerCase();
    if(!mystery)saveFilters(input.value,slot.value);
    const open=data.groups.filter(g=>g.state==="open"&&!g.joined&&g.count<g.capacity&&
      (mystery?g.mode==="official":g.mode!=="official")&&(!slot.value||mealPeriod(g)===slot.value)&&
      (!nearbyPoint||groupDistance(g)<=5)&&(!q||[g.pickup,g.neighbourhood,config.zones[g.zone],g.restaurant?.name].some(v=>String(v||"").toLowerCase().includes(q))));
    const filtered=Boolean(q||slot.value||nearbyPoint);
    const title=q?"No matching groups":nearbyPoint?"No groups nearby":slot.value?"No groups at this time":mystery?"No mystery groups yet":"No open groups yet";
    const detail=nearbyPoint&&!q&&!slot.value?"Turn off the 5 km filter to see all areas.":filtered?"Try a different area or time.":mystery?"Check back for the next meal.":"Be the first to start one.";
    if(nearbyPoint)open.sort((a,b)=>groupDistance(a)-groupDistance(b));
    const display=groups(open)||'<div class="orders-empty orders-empty-groups"><img src="/empty.png" width="48" height="42" alt=""><div><h3>'+title+'</h3><p>'+detail+'</p></div>'+
      ((q||slot.value)?'<button class="secondary" type="button" id="reset-orders">Reset filters</button>':'')+'</div>';
    const target=root.querySelector("#groups");
    root.querySelector("#results-count").textContent=open.length?String(open.length):"";
    if(target.innerHTML!==display)target.innerHTML=display;
    const reset=target.querySelector("#reset-orders");
    if(reset)reset.onclick=()=>{input.value="";slot.value="";if(nearbyPoint)root.querySelector("#clear-location").click();else filter();root.querySelector("#orders-results-title").focus();};
  }
  root.querySelector("#place-form").onsubmit=e=>{e.preventDefault();filter();};
  input.oninput=()=>{if(nearbyPoint){nearbyPoint=null;root.querySelector("#clear-location").hidden=true;root.querySelector("#location-status").textContent="";}filter();};
  slot.onchange=filter;
  bindLocation(()=>{input.value="";filter();},filter);filter();
}

function soloTiles(available, query, nearby){
  const filtered=Boolean(query||nearby);
  const scope=[query?'&ldquo;'+esc(query)+'&rdquo;':'',nearby?'Within 5 km':''].filter(Boolean).join(' &middot; ');
  const count=available.length===1?'1 menu':available.length+' menus';
  const summary=filtered?'<div class="solo-results-head"><div><h2 id="solo-title">Search results</h2><p>'+scope+'</p></div><span class="solo-result-count">'+count+'</span></div>':'<h2 class="sr-only" id="solo-title">Solo menus</h2>';
  const arrow='<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m7 5 5 5-5 5"/></svg>';
  return '<section class="mystery-solo" id="solo-options" aria-labelledby="solo-title">'+summary+
    (available.length?'<div class="solo-list">'+available.map(g=>{
      const distance=groupDistance(g);
      const area=g.neighbourhood&&g.neighbourhood!==g.pickup?g.neighbourhood:"";
      const when=[dateLabel(g.lunchDate),mealLabel(g)].filter(Boolean).join(" ");
      const details=[area,when,Number.isFinite(distance)?distance.toFixed(1)+" km":""].filter(Boolean).join(" / ");
      return '<a class="btn secondary solo-row" href="#solo/'+g.id+'"><span>'+esc(g.pickup)+'<br><small>'+esc(details)+'</small></span>'+arrow+'</a>';
    }).join("")+'</div>':'<div class="orders-empty"><img src="/empty.png" width="65" height="56" alt=""><div><h3>'+
    (query?'No menus match this search':nearby?'No solo menus nearby':'No solo menus yet')+'</h3><p>'+
    (query?'Try another area.':nearby?'Clear your location to see all areas.':'Check back when a menu is added.')+'</p></div>'+
    (query?'<button class="secondary solo-clear-search" type="button" id="clear-solo-search">Clear search</button>':'')+'</div>')+'</section>';
}

function showSolo(id,menu){
  root.dataset.page="orders";clearLocationButton();
  if(!menu.soloAvailable){root.innerHTML='<section class="hero page-heading"><h1>Menu no longer available</h1><p class="muted">Choose another solo menu.</p><a class="btn secondary" href="#mystery/solo">See solo menus</a></section>';return;}
  root.innerHTML='<section class="hero page-heading"><h1>Solo surprise</h1><p class="muted">One dish, no group and no waiting.</p><p class="hint">Menu for '+esc(menu.pickup)+'. No pickup is arranged here.</p></section>'+
    '<form class="card stack" id="solo">'+avoidFields()+errorBox+'<div><button>Reveal my dish</button></div></form><div class="stack gap" id="solo-result" aria-live="polite"></div>';
  const form=root.querySelector("#solo"),result=root.querySelector("#solo-result");
  form.onsubmit=e=>{e.preventDefault();result.innerHTML="";submit(e,async()=>{
    const recipe=await api("solo",{group:id,...budget(new FormData(form))});
    result.innerHTML=dishCard(recipe.dish,recipe.restaurant)+(recipe.restaurantLink?'<a class="btn" rel="noopener noreferrer" target="_blank" href="'+esc(recipe.restaurantLink)+'">Open restaurant in Grab</a><p class="hint">Add the dish shown above. Nothing has been placed or paid for here.</p>':'<p class="hint">Grab checkout is unavailable.</p>');
    result.scrollIntoView({block:"nearest"});
  });};
}
function showOrganizer(){
  clearLocationButton();root.dataset.page="create";
  root.innerHTML=back+'<section class="hero page-heading"><h1>Host a mystery meal</h1><p class="muted">Organizer only. Use one restaurant and manually verified dishes.</p></section>'+
    '<form class="card stack" id="organizer"><label>Organizer key<input required type="password" name="key" autocomplete="off"></label><label>Restaurant<input required maxlength="80" name="restaurant"></label>'+
    '<label>Restaurant page in Grab<input required type="url" name="restaurantLink"></label><label>Public pickup point<input required maxlength="100" name="pickup"></label><label>Neighbourhood<input required maxlength="80" name="neighbourhood"></label>'+
    ''+mealSchedule()+'<div class="controls">'+amount("minutes","Minutes to join",config.demo?1:5,120,20)+amount("capacity","Group size",2,10,6)+'</div>'+
    '<label>Verified dishes, one per line<textarea name="dishes" required rows="5" placeholder="Chicken rice | 16 | soy"></textarea></label><p class="hint">Use dish name | whole RM price | comma-separated tags. Enter none if none of the listed tags applies. Tags: '+esc(config.tags.join(", "))+'.</p>'+
    '<label class="check"><input required type="checkbox" name="checked">I checked prices and ingredient information for all these dishes.</label>'+
    '<div class="controls"><label>Pickup latitude (optional)<input type="number" min="-90" max="90" step="any" name="lat"></label><label>Pickup longitude (optional)<input type="number" min="-180" max="180" step="any" name="lon"></label></div>'+errorBox+'<button>Publish mystery meal</button></form>';
  const form=root.querySelector("#organizer");
  fillMealDate(form);
  form.onsubmit=e=>{e.preventDefault();submit(e,async()=>{
    const f=new FormData(form);
    const dishes=f.get("dishes").split(/\r?\n/).filter(line=>line.trim()).map(line=>{
      const v=line.split("|").map(s=>s.trim());
      if(v.length!==3||!v[2])throw new Error("Each dish needs a name, price and tags (or none).");
      return {name:v[0],price:Number(v[1]),contains:v[2].toLowerCase()==="none"?[]:v[2].toLowerCase().split(",").map(t=>t.trim()),checked:f.has("checked")};
    });
    const out=await api("official",{key:f.get("key"),restaurant:f.get("restaurant"),restaurantLink:f.get("restaurantLink"),pickup:f.get("pickup"),neighbourhood:f.get("neighbourhood"),meetAt:meeting(f),minutes:+f.get("minutes"),capacity:+f.get("capacity"),point:publicPin(f),dishes});
    go("group/"+out.id);
  });};
}

function getFilters(){try{return JSON.parse(sessionStorage.getItem("lm_filter"))||{}}catch{return {}}}
function parseGrabInvite(text){
  const urls=text.match(/https:\/\/[^\s<>"\u201c\u201d]+/gi)||[];
  if(urls.length!==1)return null;
  const link=urls[0].replace(/[.,!?;)\]]+$/,"");
  let url;
  try{url=new URL(link);}catch{return null;}
  const legacy=["r.grab.com","food.grab.com","grb.to","grab.onelink.me"];
  if(link.length>1000||link.includes("\\")||url.username||url.password||url.port||
     !(url.hostname==="app.grab.com"?/^\/s\/[\w-]+\/?$/.test(url.pathname):legacy.includes(url.hostname)&&url.pathname!=="/"))return null;
  const name=(text.split(link)[0].match(/(?:^|\n)\s*Join the Group Order from (.+?)(?:!\s*(?:Add your favourites\b|$)|\s*$)/i)?.[1]||"").trim();
  return {link,restaurant:name.length<=120?name:""};
}
function showCreate(){
  root.dataset.page="create";
  root.innerHTML='<header class="page-heading create-heading"><h1>Start a group</h1><div class="create-progress" data-step="1"><span id="create-progress-label" role="status">Step 1 of 2</span><span class="create-progress-track" aria-hidden="true"><i></i><i></i></span></div></header>'+
    '<form id="create" class="lunch-form create-flow create-wizard" novalidate>'+
    '<section class="create-block" data-create-step="1" aria-labelledby="create-invite"><h2 id="create-invite" tabindex="-1">Paste your Grab invite</h2>'+
    '<textarea required rows="3" maxlength="2400" name="invite" aria-label="Grab Group Order invite" placeholder="Grab message or link"></textarea>'+
    '</section>'+
    '<section class="create-block" data-create-step="2" aria-labelledby="create-pickup" hidden><h2 id="create-pickup" tabindex="-1">Confirm details</h2>'+
    '<label>Restaurant<textarea class="restaurant-name" required maxlength="120" rows="2" name="restaurant" placeholder="Restaurant and branch on Grab"></textarea></label>'+
    '<div class="create-field"><label for="pickup-search">Public pickup point</label><div class="place-picker"><input id="pickup-search" name="pickup" autocomplete="off" maxlength="180" placeholder="Search a venue or street" aria-describedby="pickup-help">'+
    '<div id="pickup-results" class="pickup-results" hidden></div></div><p id="pickup-status" class="hint" role="status"></p>'+
    '<p class="hint" id="pickup-help">Search by <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a>.</p>'+
    '<details id="pickup-manual"><summary>Can’t find your pickup point?</summary><div class="stack">'+
    '<label>Full public address<input name="pickupAddress" maxlength="180" placeholder="Venue, street and town"></label>'+
    '<label>Map pin link<input name="pickupMap" type="url" maxlength="1800" placeholder="Full Google Maps or Waze URL"></label>'+
    '<p class="hint">Select the exact public pin on the map and copy the full URL, not a shortened share link.</p></div></details></div>'+
    '<fieldset class="create-schedule"><legend>Meal schedule <span>Optional</span></legend><div class="create-pair meal-schedule"><label>Date<input name="mealDate" type="date"></label>'+
    '<label>Time (MYT)<input name="mealTime" type="time"></label></div></fieldset></section>'+
    '<div class="form-footer">'+errorBox+'<div class="create-actions"><button type="button" class="secondary" id="create-back" hidden>Back</button><button id="create-next" type="submit">Continue</button></div></div></form>';

  const form = root.querySelector("#create"), next=form.querySelector("#create-next"), previous=form.querySelector("#create-back");
  const panels=[...form.querySelectorAll("[data-create-step]")], progress=root.querySelector(".create-progress");
  const err=form.querySelector("#error");
  let step=0, imported=null;
  function setStep(index){
    step=index;
    panels.forEach((panel,i)=>panel.hidden=i!==index);
    progress.dataset.step=String(index+1);
    progress.querySelector("#create-progress-label").textContent="Step "+(index+1)+" of "+panels.length;
    previous.hidden=index===0;
    next.textContent=index===0?"Continue":"Start group";
    err.hidden=true;
    window.scrollTo(0,0);
    panels[index].querySelector("h2").focus({preventScroll:true});
  }
  function validate(index){
    for(const field of panels[index].querySelectorAll("input,select,textarea")){
      if(field.checkValidity())continue;
      const detail=field.closest("details");
      if(detail)detail.open=true;
      field.reportValidity();
      return false;
    }
    return true;
  }
  clearLocationButton();
  const search=form.elements.pickup, results=form.querySelector("#pickup-results"), pickupStatus=form.querySelector("#pickup-status");
  const manual=form.querySelector("#pickup-manual"), address=form.elements.pickupAddress, map=form.elements.pickupMap;
  form.elements.mealDate.min=new Date(Date.now()+8*3600000).toISOString().slice(0,10);
  [address,map].forEach(field=>field.disabled=true);
  manual.addEventListener("toggle",()=>{[address,map].forEach(field=>field.disabled=!manual.open);});
  let selected=null,pickupTimer,pickupQuery=0;
  search.addEventListener("input",()=>{
    selected=null;
    clearTimeout(pickupTimer);
    const serial=++pickupQuery, query=search.value.trim();
    results.hidden=true;results.replaceChildren();pickupStatus.textContent="";
    if(query.length<3)return;
    pickupTimer=setTimeout(async()=>{
      pickupStatus.textContent="Finding places...";
      try{
        const found=await api("places",{query:query.slice(0,100)});
        if(!form.isConnected||pickupQuery!==serial||step!==1)return;
        pickupStatus.textContent=found.places.length?"":"No matching public places. Try the venue name and town.";
        for(const place of found.places){
          const choice=document.createElement("button");
          choice.type="button";choice.className="secondary pickup-option";
          const name=document.createElement("strong"),address=document.createElement("small");
          name.textContent=place.name;address.textContent=place.address;
          const pin=document.createElement("span"),details=document.createElement("span");
          pin.className="pickup-option-pin";pin.setAttribute("aria-hidden","true");pin.innerHTML=artwork.pin;
          details.className="pickup-option-copy";details.append(name,address);
          choice.append(pin,details);
          choice.onclick=()=>{
            selected=place;search.value=place.address;
            results.hidden=true;pickupStatus.textContent="Pickup point selected.";search.focus();
          };
          results.append(choice);
        }
        results.hidden=!found.places.length;
      }catch(error){
        if(form.isConnected&&pickupQuery===serial&&step===1)pickupStatus.textContent=error.message;
      }
    },650);
  });
  search.addEventListener("keydown",event=>{
    if(event.key==="ArrowDown"&&!results.hidden){event.preventDefault();results.firstElementChild?.focus();}
    else if(event.key==="Escape"){results.hidden=true;}
  });
  results.addEventListener("keydown",event=>{
    if(event.key==="Escape"){results.hidden=true;search.focus();}
    if(event.key==="ArrowDown"||event.key==="ArrowUp"){
      event.preventDefault();
      const sibling=event.key==="ArrowDown"?event.target.nextElementSibling:event.target.previousElementSibling;
      (sibling||search).focus();
    }
  });
  previous.onclick=()=>{++pickupQuery;clearTimeout(pickupTimer);pickupStatus.textContent="";setStep(0);};
  form.onsubmit=e=>{
    e.preventDefault();
    err.hidden=true;
    if(!validate(step))return;
    if(step===0){
      const invite=parseGrabInvite(form.elements.invite.value);
      if(!invite){err.textContent="Paste one Grab Group Order invite or link.";err.hidden=false;form.elements.invite.focus();return;}
      if(!imported||invite.link!==imported.link||invite.restaurant!==imported.restaurant)form.elements.restaurant.value=invite.restaurant;
      imported=invite;
      form.elements.restaurant.readOnly=Boolean(invite.restaurant);
      setStep(1);return;
    }
    const f=new FormData(form);
    const manualPickup=manual.open;
    if(manualPickup&&(!address.value.trim()||!map.value.trim())){
      err.textContent="Enter the full public address and a map pin link.";err.hidden=false;
      (!address.value.trim()?address:map).focus();return;
    }
    if(!manualPickup&&!selected){err.textContent="Choose a search result or enter the public address and map pin manually.";err.hidden=false;search.focus();return;}
    const date=f.get("mealDate"), time=f.get("mealTime");
    if(Boolean(date)!==Boolean(time)){
      err.textContent="Enter both the meal date and time, or leave both blank.";err.hidden=false;
      (!date?form.elements.mealDate:form.elements.mealTime).focus();return;
    }
    submit(e,()=>api("groups",{
      mode:"regular",...(manualPickup?{pickup:address.value,pickupMap:map.value}:{pickupPlace:selected.token}),
      ...(date?{meetAt:meeting(f)}:{}),
      grabInvite:imported.link,options:[{name:f.get("restaurant"),checked:false,contains:[]}]
    }).then(g=>go("group/"+g.id)));
  };
}

const budget = f=>({...f.has("budget")&&{budget:+f.get("budget")},avoid:f.getAll("avoid")});
const btn=(action,label,cls="")=>'<button type="button" class="'+cls+'" data-action="'+action+'">'+label+'</button>';
function groupMembers(g){
  if(!g.members)return "";
  return '<section class="card members-card"><h2>Members <span class="hint">'+g.members.length+'</span></h2>'+
    '<ul>'+g.members.map(m=>'<li><span class="member-avatar" aria-hidden="true">'+esc(Array.from(m.name)[0].toUpperCase())+'</span><div><strong>'+esc(m.name)+'</strong>'+
    (m.host||m.you?'<p class="hint">'+[m.host?"Host":"",m.you?"You":""].filter(Boolean).join(" &middot; ")+'</p>':'')+'</div>'+
    (m.chat?'<a class="btn secondary" aria-label="Message '+esc(m.name)+'" href="#group/'+g.id+'/chat/'+m.chat+'">Message</a>':'')+'</li>').join("")+'</ul></section>';
}
function showChat(id,peer,data,force){
  root.dataset.page="group";
  clearLocationButton();
  const selector="#private-messages";
  if(force||!root.querySelector(selector)||root.dataset.chatClosed!==String(data.closed)){
    root.dataset.chatClosed=String(data.closed);
    root.innerHTML='<a class="back" href="#group/'+id+'">Back to group</a><header class="page-heading"><h1>'+esc(data.name)+'</h1><p class="hint">Private chat</p></header>'+
      '<section id="private-messages" class="chat-messages" aria-label="Messages" aria-live="polite"></section>'+
      (data.closed?'<p class="notice">This group has ended.</p>':'<form id="chat-send" class="chat-send"><label class="sr-only" for="chat-text">Message</label><input required maxlength="400" name="message" id="chat-text" placeholder="Write a message" autocomplete="off"><button>Send</button></form>')+
      errorBox;
    const form=root.querySelector("#chat-send");
    if(form)form.onsubmit=e=>{e.preventDefault();const message=form.elements.message.value.trim();if(!message)return;
      submit(e,async()=>{const response=await api("groups/"+id+"/chat/"+peer,{message});if(!form.isConnected)return;form.reset();showChat(id,peer,response,false);form.elements.message.focus();});
    };
  }
  const list=root.querySelector(selector);
  const marker=String(data.messages.at(-1)?.id??0);
  if(list.dataset.last!==marker){
    list.dataset.last=marker;
    list.innerHTML=data.messages.length?data.messages.map(m=>'<article class="chat-message'+(m.you?' mine':'')+'"><p>'+esc(m.text)+'</p><small>'+esc(clock(m.sentAt))+'</small></article>').join(""):'<p class="hint chat-empty">No messages yet.</p>';
    list.scrollTop=list.scrollHeight;
  }
}
const orderStages=[["waiting","Waiting for Grab link"],["ready","Ready to order"],["arrived","Food arrived"]];
function orderProgress(step){
  const current=orderStages.findIndex(([key])=>key===step);
  return '<section aria-label="Order progress" class="order-progress"><ol class="order-stages">'+
    orderStages.map(([key,label],i)=>'<li'+(i===current?' aria-current="step"':'')+(i<current?' class="passed"':'')+
      '><span aria-hidden="true">'+(i<current?'&#10003;':i+1)+'</span>'+label+'</li>').join("")+
    '</ol>'+(step==="arrived"?'<p class="hint">The host marked the food as arrived. Check the pickup point above.</p>':'')+'</section>';
}
function showGroup(g){
  root.dataset.page="group";
  clearLocationButton();
  let body=groupMembers(g);
  const regular=g.mode==="regular", official=g.mode==="official", canLink=(regular&&g.count>=2&&(g.state==="open"||g.state==="closed"))||g.state==="matched"||g.state==="handoff";
  const closesEarly=regular&&g.state==="open"&&g.count<g.capacity;
  const shareLabel=closesEarly?"Close joining and share now":"Share Grab link";
  const earlyHint=closesEarly?'<p class="hint">Sharing now stops people from joining or leaving here before the deadline.</p>':'';
  if(regular&&g.restaurant)body+='<article class="card"><h2>'+esc(g.restaurant.name)+'</h2><p class="hint">'+(g.restaurant.price==null?'Choose items and check prices in Grab.':'Estimated RM'+g.restaurant.price+' per person, before Grab fees.')+'</p></article>';
  if(official&&g.meal&&g.state!=="finished")body+=dishCard(g.meal,g.restaurant?.name);
  if(official&&g.state==="not_formed")body+='<p class="notice">Not enough people with a matching dish. No group order was placed.</p>';
  if(official&&g.soloAvailable&&(g.state==="not_formed"||!g.joined&&!g.host||g.state==="matched"&&!g.meal&&!g.host))body+='<div><a class="btn secondary" href="#solo/'+g.id+'">Get a solo surprise instead</a></div>';
  if((g.joined||g.host) && g.state==="open") {
    body+='<section class="card invite-card"><div><h2>Invite classmates</h2><p class="hint">Share the link so they can join.</p></div><button type="button" id="copy" class="secondary">Copy link</button><span id="copied" role="status"></span></section>';
  }
  if(!g.joined && !g.host && g.state==="open" && g.count<g.capacity){
    body+='<form class="card stack" id="join"><h2>Join this group</h2><label><span class="join-label">Your nickname <span class="hint">(optional)</span></span><input name="nickname" maxlength="32" autocomplete="nickname" placeholder="Shown to this group"></label>'+(official?'<p class="hint">At least two people are needed. Your dish is revealed at the deadline. Joining does not place an order.</p>':'')+(regular?'<p class="hint">Choose your items and check the price in Grab.</p>':avoidFields())+'<div><button>Join group</button></div></form>';
  } else if(!g.joined&&!g.host&&["open","closed","matched","handoff"].includes(g.state)){
    body+='<p class="notice">'+(g.state==="open"?"This group is full.":"This group is no longer accepting members.")+'</p>';
  } else if(!regular&&!official&&(g.state==="open" || g.state==="closed")){

    body+='<div class="card stack"><h2>Restaurant match</h2><p>'+g.fits+' of '+g.optionCount+' option'+(g.optionCount===1?'':'s')+' fit the group’s current preferences. Estimates exclude Grab fees.</p>'+
      (g.count<2?'<p class="hint">At least two people are needed before the reveal.</p>':g.fits===0?'<p class="hint">No common option. The host can close this group and start one with different restaurants.</p>':'')+
      '<div class="actions">'+(g.host?(g.count>=2&&g.fits>0?btn("reveal","Reveal restaurant"):"")+btn("cancel","Close group","secondary danger"):(g.state==="open"?btn("leave","Leave group","secondary"):""))+'</div></div>';
  }
  if(official&&g.joined&&g.state==="open"&&g.myPreferences){
    const p=g.myPreferences;
    body+='<section class="card stack"><h2>Your preferences</h2><p class="hint">'+(p.avoid.length?'Avoid: '+esc(p.avoid.join(", ")):'No ingredients flagged')+'</p><details><summary>Edit preferences</summary><form id="edit-pref" class="stack gap">'+avoidFields()+'<button>Save preferences</button></form></details></section>';
  }
  if((regular||official)&&(g.joined||g.host)&&(g.state==="open"||g.state==="closed")&&(!regular||!canLink||g.host)){
    const didNotFill=regular&&g.state==="closed"&&!canLink;
    body+='<section class="card stack"><h2>'+(official?"Dishes reveal at the deadline":canLink?"Group ready":didNotFill?"Group did not fill":"Waiting for the group")+'</h2><p class="hint">'+(official?"At least two people are needed. We pick your dish at the deadline, then the host shares the Grab link. Nothing has been ordered yet.":canLink?"There are enough people. The Grab link is the next step.":didNotFill?"Joining closed before two people joined. A Grab group link cannot be shared here.":"The host can share the Grab link once there are two people.")+'</p><div class="actions">'+
      (g.host?btn("cancel","Close group","secondary danger"):g.state==="open"?btn("leave","Leave group","secondary"):"")+'</div></section>';
  }
  if(official&&g.state==="matched"&&!g.meal&&!g.host&&g.joined)body+='<p class="notice">No dish was assigned to you. You were not included in this group order.</p>';
  if(g.choice && g.state!=="finished"){
    body+='<article class="card choice"><p class="tag">Your restaurant</p><h2>'+esc(g.choice.name)+'</h2><p>Estimated RM'+g.choice.price+' per meal, before fees.</p><p class="hint">Check actual prices, availability and ingredient information in Grab or with the restaurant. This is not an allergy-safety guarantee.</p></article>';
  }
  if(g.canLeave&&(regular&&canLink||!regular&&!official&&g.state==="matched"))body+='<div class="actions">'+btn("leave","Leave group","secondary")+'</div>';
  const progress=g.orderStep?orderProgress(g.orderStep):"";
  if(canLink&&(g.host||g.joined&&(!official||g.meal))) {
    const handoff=g.state==="handoff", arrived=g.orderStep==="arrived";
    const grab=handoff&&config.demo?'<button type="button" disabled>Open Grab (preview)</button>':
      g.link?'<a class="btn'+(arrived?' secondary':'')+'" rel="noopener noreferrer" target="_blank" href="'+esc(g.link)+'">'+(arrived?'Open Grab':'Order in Grab')+'</a>':"";
    const share=g.host&&!arrived?(g.savedInvite?earlyHint+'<div class="actions">'+btn("link",shareLabel)+'</div>':
      (!handoff||g.link)?'<form id="link" class="stack"><label>GrabFood Group Order link<input required type="url" maxlength="1000" name="link" placeholder="Paste the share link from Grab"></label>'+earlyHint+
      '<div class="actions"><button>'+(handoff?'Replace link':shareLabel)+'</button></div></form>':''):"";
    const controls=g.host&&handoff?'<div class="actions">'+btn("arrival",arrived?"Undo arrival":"Mark food arrived",arrived?"secondary":"")+
      btn("finish","End group","secondary")+'</div>':g.host&&g.state==="matched"?'<div class="actions">'+btn("cancel","Cancel group","secondary danger")+'</div>':"";
    body='<section class="card stack"><h2>Order progress</h2>'+progress+(grab?'<div class="actions">'+grab+'</div>':"")+
      (g.orderStep==="ready"?'<p class="hint">'+(official?"Your assigned dish is on this page. Add it in Grab.":"Choose your items and check the price in Grab.")+'</p>':"")+
      share+controls+'</section>'+body;
  }else if(progress){
    body='<section class="card stack"><h2>Order progress</h2>'+progress+'</section>'+body;
  }
  if(g.state==="finished"){
    body+='<p class="notice">'+(g.endReason==="cancelled"?"The host cancelled this group.":"The host ended the group in MealMatch. Check Grab for actual order updates.")+'</p>';
    if(g.link)body+='<div><a class="btn secondary" rel="noopener noreferrer" target="_blank" href="'+esc(g.link)+'">Open shared Grab link</a></div>';
  }
  if(g.joined && g.endReason==="ended") {
    body+=g.feedbackSent?'<p class="notice">Feedback saved. Thanks for trying MealMatch.</p>':
      '<form id="feedback" class="card stack"><h2>How was your meal?</h2><p class="hint">If you ordered, tell us how it went.</p><div class="controls">'+amount("minutes","Wait time (min)",0,240,15)+amount("saved","Amount saved (RM)",-100,200,0)+'</div><p class="hint">Enter 0 if you didn’t save, or a negative amount if ordering together cost more.</p><label>Would you use MealMatch again?<select name="again"><option value="yes">Yes</option><option value="no">No</option></select></label><div><button>Save feedback</button></div></form>';
  }
  const details=[
    ["Pickup", (g.lunchDate?dateLabel(g.lunchDate)+" · ":"")+mealLabel(g)+(g.slot==="unscheduled"?"":" MYT")], ["People",g.count+" / "+g.capacity],
    ...(g.state==="open"?[["Join by",cutoffLabel(g.closes)]]:[])
  ];
  root.innerHTML='<section class="hero page-heading group-intro"><div class="group-title-row"><h1>'+esc(g.pickup)+'</h1><p class="tag group-status" data-state="'+g.state+'">'+(g.joined&&!g.host&&g.state==="open"?(official?"Joined · waiting for reveal":"You’re in"):(g.endReason==="cancelled"?"Cancelled":statusNames[g.state]))+'</p></div>'+pickupDirectionsLink(g)+(config.zones[g.zone]?'<p class="muted">'+esc(config.zones[g.zone])+'</p>':'')+'<dl class="group-facts">'+details.map(([k,v])=>'<div><dt>'+k+'</dt><dd>'+esc(v)+'</dd></div>').join("")+'</dl></section><div class="stack">'+errorBox+body+'</div>';
  const action=(kind,data={})=>api("groups/"+g.id+"/"+kind,kind==="link"?{...data,closeJoining:closesEarly}:data).then(async()=>{await refresh(true);if(kind==="join"&&!g.joined)window.scrollTo(0,0);});
  root.querySelectorAll("[data-action]").forEach(el=>el.onclick=e=>submit(e,()=>action(el.dataset.action,el.dataset.action==="arrival"?{arrived:g.orderStep!=="arrived"}:{})));
  for(const [id,handler] of [["join",f=>({...budget(f),nickname:f.get("nickname").trim()})],["link",f=>({link:f.get("link")})],["feedback",f=>({minutes:+f.get("minutes"),saved:+f.get("saved"),again:f.get("again")==="yes"})]]){
    const form=document.querySelector("#"+id); if(form)form.onsubmit=e=>{e.preventDefault();submit(e,()=>action(id,handler(new FormData(form))));};
  }
  const edit=root.querySelector("#edit-pref");
  if(edit){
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
    route==="mystery"||route.startsWith("mystery/")||route.startsWith("solo/")||group?.mode==="official"?"mystery":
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
    const chat=route.match(/^group\/([A-Za-z0-9_-]{12})\/chat\/([a-f0-9]{24})$/);
    if(chat){
      if(!force&&busy)return;
      const data=await api("groups/"+chat[1]+"/chat/"+chat[2]);
      if(hash()===route)showChat(chat[1],chat[2],data,force);
      return;
    }
    if(!force && (busy || locating || root.contains(document.activeElement) && /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName))) return;
    if(route==="mystery"){if(force)showMysteryHome();return;}
    if(route==="mystery/pilot"){if(config.boxPilot)await showMysteryPilot();else showMysteryHome();return;}
    if(route==="create"){if(force)showCreate();return;}
    if(route==="organize"){if(force)showOrganizer();return;}
    if(/^solo\/[A-Za-z0-9_-]{12}$/.test(route)){if(force){const id=route.slice(5),menu=await api("groups/"+id);if(hash()===route)showSolo(id,menu);}return;}
    const detail=/^group\/[A-Za-z0-9_-]{12}$/.test(route);
    const data=await api(detail?"groups/"+route.slice(6):"groups");
    if(hash()!==route)return;
    const next=route+JSON.stringify(data);
    if(force || revision!==next){revision=next;if(detail){updateDock(route,data);showGroup(data);}else if(route==="mystery/solo")showMysterySolo(data);else if(route==="orders"||route==="mystery/group")await showOrders(data,route==="mystery/group");else showList(data);}
  }catch(error){if(force&&hash()===route){clearLocationButton();root.innerHTML=back+'<p class="error" role="alert">'+esc(error.message)+'</p>';}}
}
addEventListener("hashchange",()=>refresh(true));
refresh(true);
setInterval(()=>{if(document.visibilityState==="visible" && hash()!=="create")refresh(false);},5000);
