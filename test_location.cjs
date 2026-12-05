const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source=fs.readFileSync("web/app.js","utf8");
const stop=source.indexOf('addEventListener("hashchange"');
assert.ok(stop>0);
const controls={"#locate":{}, "#location-status":{}, "#clear-location":{}};
const root={querySelector:n=>controls[n], contains:n=>n===controls["#location-status"]};
const mount={firstElementChild:controls["#locate"]};
const ctx=vm.createContext({
 document:{querySelector:n=>n==="#top-location"?mount:root},
 window:{isSecureContext:true},navigator:{geolocation:{}}
});
const run=s=>vm.runInContext(s,ctx);
run(source.slice(0,stop));
ctx.point={latitude:5.42,longitude:100.33,accuracy:20};
assert.equal(run("devicePoint(point).lat"),5.42);
ctx.navigate=0;ctx.cleared=0;
run("bindLocation(()=>navigate++,()=>cleared++)");
ctx.navigator.geolocation.getCurrentPosition=ok=>ok({coords:ctx.point});
controls["#locate"].onclick();
assert.equal(ctx.navigate,1);
assert.match(controls["#location-status"].textContent,/5 km/);
assert.ok(run("groupDistance({areaPoint:{lat:5.43,lon:100.33}})")<2);
assert.ok(run("groupDistance({zone:'lakeside'})")>5);
assert.equal(run("groupDistance({zone:'public'})"),Infinity);
assert.ok(run("distanceKm({lat:0,lon:179.99},{lat:0,lon:-179.99})")<3);
controls["#clear-location"].onclick();
assert.equal(ctx.cleared,1);
assert.equal(run("nearbyPoint"),null);
ctx.navigator.geolocation.getCurrentPosition=(ok,fail)=>fail({code:1});
controls["#locate"].onclick();
assert.match(controls["#location-status"].textContent,/permission is off/);
ctx.point.accuracy=3000;
assert.equal(run("devicePoint(point)"),null);
ctx.window.isSecureContext=false;
controls["#locate"].onclick();
assert.match(controls["#location-status"].textContent,/Search by place/);
console.log("GPS: non-campus result, distance, no pin, clear, denial, low accuracy and insecure context pass.");
