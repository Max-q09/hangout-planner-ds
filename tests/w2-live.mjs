// Runs against a disposable blank local database created by python -m w2.live_check.
import assert from "node:assert/strict";
import {encodeSlots,decodeSlots,slotTime,plannerApi} from "../docs/w2-client.mjs";
const base = process.argv[2];
assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);
assert.equal(encodeSlots([47,47]),2**47);
assert.deepEqual(decodeSlots(encodeSlots([0,31,32,47])),[0,31,32,47]);
assert.equal(slotTime(48),"24:00");
assert.equal(slotTime(45),"22:30");
assert.throws(()=>encodeSlots([48]),RangeError);
const guest = plannerApi(base);
const map = await guest.map();
const homes = map.nodes.filter(n=>n.kind==="home").sort((a,b)=>distance(a.id)-distance(b.id));
function distance(i) { return Math.abs(Math.floor(i/15)-5)+Math.abs(i%15-7); }
const users = [];
for(let i=0;i<4;i++) users.push(await guest.signup("user"+i,"password "+i,homes[i].id));
await assert.rejects(guest.signup("USER0","password 9",homes[0].id),e=>e.status===409&&e.code==="duplicate_username");
await assert.rejects(guest.signIn("user0","password 1"),e=>e.status===401&&e.code==="wrong_login");
const phone = plannerApi(base,(await guest.signIn("user0","password 0")).token);
assert.equal((await phone.me()).id,users[0].id);
await phone.signOut();
await assert.rejects(phone.me(),e=>e.code==="unauthorized");
const api = users.map(u=>plannerApi(base,u.token));
const host = api[0];
const g = (await host.create("Bengaluru weekend")).id;
for(const [i,u] of users.entries()) {
  if (!i) continue;
  assert.equal((await host.ask(u.username,g)).chat,null);
  await api[i].acceptAsk((await api[i].asks())[0].id);
}
assert.equal((await host.asks()).length,0);
assert.equal((await host.group(g)).members.length,4);
assert.equal((await api[1].groups())[0].id,g);
assert.equal((await host.me()).id,users[0].id);
await host.send(g,"Ready?");
await new Promise((resolve,reject)=>{
  const stop=api[1].watchChat(g,page=>{
    stop();
    assert.equal(page.messages.at(-1).text,"Ready?");
    resolve();
  },reject);
});
const p=(await host.start(g,"2027-01-02")).id;
for(const f of api) await f.respond(p,{slots:encodeSlots(Array.from({length:14},(_,i)=>i+24)),
  activities:["cafe","movie","park","food","gaming","shopping"],budgetMax:500});
assert.equal((await host.status(p)).pendingIds.length,0);
const t=performance.now();
assert.deepEqual((await host.close(p)).commonSlots,[[24,38]]);
const {recommendations} = await host.results(p);
const ms=performance.now()-t;
assert.equal(recommendations.length,3);
assert(ms<2000);
for (const rec of recommendations) {
  assert(rec.spot.priceLevel<=500);
  if (map.stub) { assert.equal(rec.stub,true); continue; }
  for(const u of users){
    const route=await host.route(u.homeNodeId,rec.spot.nodeId);
    assert.deepEqual(route.path,rec.perUser[u.id].path);
  }
}
for(const f of api.slice(0,3)) await f.votePlan(p,0);
assert.equal((await host.status(p)).chosen,0);
if (!map.stub) {
const plan=await host.itinerary(p);
const first=plan.stops[0].spotId;
await host.edit(p,[{op:"move",spotId:first,beforeSpotId:null}]);
assert.equal((await api[3].itinerary(p)).stops.at(-1).spotId,first);
}
await api[3].leave(g);
await assert.rejects(api[3].messages(g),e=>e.status===403);
console.log("Live JS passed | close + results",ms.toFixed(2),map.stub ? "ms | W2 stub" : "ms | 12 routes verified");
