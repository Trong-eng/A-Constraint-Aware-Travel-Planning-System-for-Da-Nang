// Real React form -> HTTP -> Open-Meteo -> CP-SAT -> React results.
// Only the DOM is in memory. No fixture, request interceptor or generated weather is used.
import { strict as assert } from 'node:assert'
import { JSDOM } from 'jsdom'
import { flushSync } from 'react-dom'
import { createRoot } from 'react-dom/client'
import { type Catalog, type Trip, type Result, defaults, lookup, loadJson, minutes } from '../src/model'
import { TripForm } from '../src/TripForm'
import { Itinerary } from '../src/Itinerary'
import { HourlyRain } from '../src/Weather'

const dom = new JSDOM('<div id="root"></div>')
Object.assign(globalThis, {window:dom.window, document:dom.window.document})
const host=document.getElementById('root')!
const root=createRoot(host)
const noop=()=>{}
const base='http://127.0.0.1:'+(process.env.PORT||'8765')
const catalog=await loadJson<Catalog>(base+'/api/catalog')
const entries=catalog.places.filter(p=>!p.origin_only)
assert.equal(entries.length,100)
async function exercise(trip:Trip) {
  const date=trip.visit_date
  let response: Promise<Result>|undefined
  const submit=(request:Trip)=>{
    assert.deepEqual(request,trip)
    response=loadJson<Result>(base+'/api/plan',request)
  }
  flushSync(()=>root.render(<TripForm trip={trip} catalog={catalog} busy={false} error="" preset=""
    solve={submit} change={noop} preview={noop} chooseOrigin={noop} choosePreset={noop} hasPlan={false} help={noop}/>))
  assert.equal(host.querySelector<HTMLInputElement>('input[type=date]')!.value,date)
  assert.ok(host.textContent!.includes('Tránh mưa theo giờ'))
  host.querySelector<HTMLButtonElement>('button[type=submit]')!.click()
  assert.ok(response,'Form did not submit')
  const result=await response
  assert.deepEqual(result.request,trip)
  const weather=result.weather!
  assert.equal(weather.provider,'Open-Meteo')
  assert.equal(weather.threshold,50)
  assert.equal(weather.timezone,'Asia/Ho_Chi_Minh')
  assert.equal(weather.historical,date<catalog.today)
  assert.ok(Date.now()-Date.parse(weather.fetched_at)<16*60000)
  assert.equal(Object.keys(weather.hourly_by_id).length,100)
  for(const p of entries){
    assert.ok(['indoor','outdoor','mixed'].includes(p.environment!))
    const hourly=weather.hourly_by_id[p.id]
    assert.equal(hourly.length,24)
    assert.ok(hourly.every(v=>Number.isInteger(v)&&v>=0&&v<=100))
    if (p.environment==='indoor') assert.ok(!weather.affected_ids.includes(p.id))
  }
  assert.equal(result.candidate_count,weather.time_eligible_count-weather.excluded_ids.length)
  assert.ok(weather.excluded_ids.every(id=>weather.affected_ids.includes(id)))
  assert.equal(result.status,'ok')
  assert.equal(result.validation.valid,true)
  assert.ok(result.stops.length>0 && result.return_time<=trip.end)
  flushSync(()=>root.render(<Itinerary result={result} catalog={catalog} edit={noop} compare={noop} details={noop} select={noop}/>))
  assert.equal(host.querySelector('.weather-source a')?.getAttribute('href'),'https://open-meteo.com/')
  const cards=host.querySelectorAll<HTMLDetailsElement>('.rain-hours')
  assert.equal(cards.length,result.stops.length)
  console.log(date,weather.fetched_at,'venues',weather.original_count,'fit',weather.time_eligible_count,
    'restricted',weather.affected_ids.length,'excluded',weather.excluded_ids.length,'left',result.candidate_count,result.solver.status)
  for (const [i,s] of result.stops.entries()){
    const place=lookup(catalog,s.place_id)
    assert.equal(s.environment,place.environment)
    assert.ok(!weather.excluded_ids.includes(place.id))
    // Independently scan each minute, including partial hours, excluding the exact end.
    const hours=new Set<number>()
    for(let m=minutes(s.start);m<minutes(s.end);m++) hours.add(Math.floor(m/60))
    const values=[...hours].map(h=>weather.hourly_by_id[place.id][h])
    assert.equal(s.rain_probability,Math.max(...values))
    if(place.environment!=='indoor') assert.ok(values.every(v=>v<=50),s.name)
    const card=cards[i]
    card.querySelector('summary')!.click()
    assert.equal(card.open,true)
    assert.deepEqual([...card.querySelectorAll('li strong')].map(el=>el.textContent),values.map(v=>v+'%'))
    console.log(' ',s.start,s.end,s.name,s.environment,values.join('/'))
  }
  const excluded=weather.excluded_ids[0]
  if(excluded){
    const place=lookup(catalog,excluded)
    flushSync(()=>root.render(<HourlyRain result={result} place={place} onMap/>))
    assert.ok(host.querySelector('.rain-hours[open] .rain-blocked'))
    assert.ok(host.textContent!.includes('Không còn khung giờ'))
  }
  return result
}

const dates=process.argv.length>2 ? process.argv.slice(2) : [catalog.default_date]
for(const date of dates){
  const trip:Trip={
    ...defaults(catalog), visit_date:date, start:'08:00', end:'11:30', visit_minutes:45,
    max_travel_minutes:60, interests:['beach','outdoors','nature'],
  }
  const result=await exercise(trip)
  // If the actual forecast contains an isolated hour at exactly 50%, verify both
  // the accepted 60-minute interval and the rejected 61-minute interval in the UI.
  const beach=entries.find(p=>p.name==='Biển Phạm Văn Đồng')!
  const hours=result.weather!.hourly_by_id[beach.id]
  const h=hours.findIndex((value,i)=>i>=9&&i<=16&&value===50&&hours[i-1]>50&&hours[i+1]>50)
  if(h!==-1){
    const window={...trip,start:String(h-1).padStart(2,'0')+':45',end:String(h+1).padStart(2,'0')+':20'}
    const fits=await exercise({...window,visit_minutes:60})
    const longer=await exercise({...window,visit_minutes:61})
    assert.ok(fits.weather!.affected_ids.includes(beach.id))
    assert.ok(!fits.weather!.excluded_ids.includes(beach.id))
    assert.ok(longer.weather!.excluded_ids.includes(beach.id))
    console.log('OK · 60/61 phút tại',beach.name,hours.slice(h-1,h+2))
  }
}
root.unmount()
dom.window.close()
