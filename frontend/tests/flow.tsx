// Component + ASGI contract test. Runs without a browser, external tiles or a listening port.
import { strict as assert } from 'node:assert'
import { execFileSync } from 'node:child_process'
import { JSDOM } from 'jsdom'
import { renderToStaticMarkup } from 'react-dom/server'
import { type Catalog, type Result, type Trip, defaults, presets, searchPlaces, interests, visitTime, waitTime, minutes } from '../src/model'
import { TripForm } from '../src/TripForm'
import { PlaceGuide, PlaceList } from '../src/PlaceGuide'
import { Comparison, Details, Itinerary, JsonView } from '../src/Itinerary'

function api(body?: Trip) {
  const python = String.raw`
import asyncio, httpx, json, sys
from demo.api import app
from tests.weather_reference import reference_day
async def exercise():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        body = json.load(sys.stdin)
        r = await client.get("/api/catalog") if body is None else await client.post("/api/plan",json=body)
        assert r.status_code == 200, r.text
        print(r.text)
with reference_day():
    asyncio.run(exercise())
`
  return JSON.parse(execFileSync('.venv/bin/python', ['-B', '-c', python], {
    cwd:'..', input:JSON.stringify(body??null),encoding:'utf8',timeout:30000,
  }))
}

const catalog:Catalog=api()
const defaultTrip=defaults(catalog)
const market=searchPlaces(catalog,'cho han')[0]
assert.equal(market.name,'Chợ Hàn')
assert.equal(catalog.places.length,101)
assert.equal(catalog.places.filter(p=>!p.origin_only).length,100)
assert.equal(defaultTrip.origin_id,'origin-ga-da-nang')
assert.equal(searchPlaces(catalog,'')[0].id,defaultTrip.origin_id)
assert.equal(searchPlaces(catalog,'ga da nang')[0].id,defaultTrip.origin_id)
const bridge=searchPlaces(catalog,'cau rong')[0]
assert.equal(bridge.name,'Cầu Rồng')
assert.deepEqual(Object.keys(catalog.tags).sort(),Object.keys(interests).sort())
const noop=()=>{}
const listing=renderToStaticMarkup(<PlaceList catalog={catalog} mode="catalog" origin={bridge} onChoose={noop}/>)
assert.equal((listing.match(/class="guide-toggle"/g)||[]).length,100)
assert.ok(listing.includes('Giới thiệu về Cầu Rồng'))
assert.ok(!listing.includes('Giới thiệu về Ga Đà Nẵng'))
for (const place of catalog.places) {
  const card=renderToStaticMarkup(<PlaceGuide place={place}/>)
  if (place.origin_only) {
    assert.equal(card,'')
    continue
  }
  assert.ok(place.guide)
  assert.ok(card.includes(renderToStaticMarkup(<p>{place.guide.description}</p>)))
  assert.ok(card.includes('href="'+place.guide.url.replaceAll('&','&amp;')+'"'))
  assert.match(card,/target="_blank" rel="noopener noreferrer"/)
}
console.log('OK · 100 thẻ giới thiệu, 100 liên kết riêng và nguồn bài viết')
const {name,...sample}=presets.find(p=>p.name==='Hai giờ buổi sáng')!
const first={...defaultTrip,...sample,visit_date:catalog.visit_date,origin_id:bridge.id}
const second={...first,origin_id:market.id, budget_vnd:0, end:'09:30',time_limit_seconds:2}
const station={...defaultTrip,...sample,visit_date:catalog.visit_date}
const results=[first,second,station].map((trip,i)=>{
  const origin=['Cầu Rồng','Chợ Hàn','Ga Đà Nẵng'][i]
  const form=renderToStaticMarkup(<TripForm trip={trip} catalog={catalog} busy={false} error="" preset={i?'':name}
    solve={noop} change={noop} preview={noop} chooseOrigin={noop} choosePreset={noop} hasPlan={i>0} help={noop}/>)
  assert.ok(form.includes(origin))
  assert.ok(form.includes("Tránh mưa theo giờ"))
  assert.ok(form.includes(i?'Lập lại lịch trình':'Lập lịch trình'))
  const limit=JSDOM.fragment(form).querySelector<HTMLInputElement>('input[name="time_limit_seconds"]')
  assert.ok(limit,'Missing solver time limit in trip form')
  assert.equal(limit.valueAsNumber,i===1?2:10)
  for(const raw of ['', '-1', '0', '1', '2.5', '2', '60']){
    limit.value=raw
    assert.equal(limit.checkValidity(),raw==='2'||raw==='60',`Time limit "${raw}"`)
  }
  const result:Result=api(trip)
  assert.deepEqual(result.request,trip)
  assert.equal(result.status,'ok')
  assert.equal(result.validation.valid,true)
  assert.equal(result.weather?.original_count,i===2?100:99)
  assert.ok(result.weather)
  assert.equal(result.candidate_count,result.weather.time_eligible_count-result.weather.excluded_ids.length)
  assert.ok(result.stops.every(s=>s.place_id!=='origin-ga-da-nang'))
  assert.ok(result.stops.every(s=>s.place_id!==trip.origin_id))
  assert.ok(result.total_cost_vnd<=trip.budget_vnd)
  assert.equal(visitTime(result)+waitTime(result)+result.total_travel_minutes,minutes(result.return_time)-minutes(trip.start))
  const timeline=renderToStaticMarkup(<Itinerary result={result} catalog={catalog} edit={noop} compare={noop} details={noop} select={noop}/>)
  assert.ok(timeline.includes(result.return_time))
  assert.ok(timeline.includes('Xác suất mưa theo giờ'))
  assert.equal((timeline.match(/class="rain-hours"/g)||[]).length,result.stops.length)
  assert.ok(timeline.includes(origin))
  assert.ok(timeline.includes(result.stops[0].name))
  assert.equal((timeline.match(/<details class="stop-guide"/g)||[]).length,result.stops.length)
  for (const stop of result.stops) {
    const place=catalog.places.find(p=>p.id===stop.place_id)!
    assert.ok(timeline.includes(renderToStaticMarkup(<PlaceGuide place={place}/>)))
  }
  const details=renderToStaticMarkup(<Details request={trip} result={result}/>)
  assert.ok(details.includes(result.solver.status))
  assert.ok(details.includes(i===1?'<dd>2 giây</dd>':'<dd>10 giây</dd>'))
  assert.ok(renderToStaticMarkup(<JsonView data={result}/>).includes(trip.origin_id))
  console.log('OK', origin,result.solver.status,result.stops.length,'điểm',result.return_time)
  return result
})
const comparison=renderToStaticMarkup(<Comparison cur={results[1]} prev={results[0]} catalog={catalog}/>)
assert.ok(comparison.includes('Chợ Hàn') && comparison.includes('Cầu Rồng'))
assert.ok(comparison.includes('10 giây') && comparison.includes('2 giây'))
const unknown:Result={...results[1],status:'unknown',stops:[]}
const timeout=renderToStaticMarkup(<Itinerary result={unknown} catalog={catalog} edit={noop} compare={noop} details={noop} select={noop}/>)
assert.match(timeout,/2 giây/)
assert.doesNotMatch(timeout,/10 giây/)
const empty:Result=api({...second,end:'08:01'})
assert.equal(empty.status,'no_feasible_plan')
assert.match(renderToStaticMarkup(<Itinerary result={empty} catalog={catalog} edit={noop} compare={noop} details={noop} select={noop}/>),/Không có lịch phù hợp/)
console.log('OK · So sánh, JSON, kiểm tra giới hạn và trường hợp không có lịch')
