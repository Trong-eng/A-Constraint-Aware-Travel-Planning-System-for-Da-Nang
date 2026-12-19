import { useEffect, useRef, useState } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import L from 'leaflet'
import { Landmark, ShoppingBag, Trees, Waves, FerrisWheel, TrainFront, MapPin, Plus, Minus, Scan, LocateFixed, X, Route, Layers, Search, Flag, type LucideIcon, Clock3, Ticket, Map as MapIcon, Maximize2, Minimize2 } from 'lucide-react'
import { type Catalog, type Place, type Result, lookup, money, formatDate, interests } from './model'
import { addBase } from './basemap'
import { PlaceGuide } from './PlaceGuide'
import { Environment, HourlyRain } from './Weather'

const kind = (p:Place):[LucideIcon,string] => {
  if(p.origin_only) return [TrainFront,'#264d88']
  if(p.tags.includes('beach')) return [Waves,'#058fcb']
  if(p.tags.includes('food')||p.tags.includes('shopping')) return [ShoppingBag,'#ec8728']
  if(p.tags.includes('entertainment')||p.tags.includes('nightlife')) return [FerrisWheel,'#df5681']
  if(p.tags.includes('nature')&&!p.tags.includes('culture')) return [Trees,'#169d78']
  return [Landmark,'#7860d8']
}
const coords = (p:Place):L.LatLngTuple=>[p.lat,p.lng]
const namePriority=['Ga Đà Nẵng','Biển Mỹ Khê','Chợ Hàn','Cầu Rồng','Công viên APEC','Chợ Cồn','Cầu Trần Thị Lý','Cầu Thuận Phước','Bảo tàng Đà Nẵng','Cầu quay Sông Hàn','Biển Phạm Văn Đồng','Biển Non Nước','Đô thị cổ Hội An']
function pinHtml(p:Place,isOrigin:boolean,number?:number,small=false,withLabel=false){
  const [Icon,color]=kind(p)
  return renderToStaticMarkup(<div className={'pin '+(isOrigin?'origin-pin':number?'stop-pin':small?'small-pin':'explore-pin')} style={{backgroundColor:isOrigin?'#f35c44':number?'#225be6':color}}>
    {isOrigin?<Flag size={18} fill="currentColor"/>:number||(!small&&<Icon size={17} strokeWidth={2.4}/>)}
    {withLabel&&<span>{p.name}</span>}
  </div>)
}
function focus(map:L.Map,origin:Place,stops:Place[]){
  if(stops.length)map.fitBounds(L.latLngBounds([origin,...stops].map(coords)),{paddingTopLeft:[62,100],paddingBottomRight:[70,85],maxZoom:15,animate:false})
  else map.setView(coords(origin),13,{animate:false})
}

type MapProps = {catalog:Catalog; origin:Place;result?:Result;active?:Place;mobileVisible:boolean;select:(p?:Place)=>void;onChoose:(p:Place)=>void;openPlaces:()=>void}
export function TripMap({catalog,origin,result,active,select,onChoose,openPlaces,mobileVisible}:MapProps){
  const el=useRef<HTMLDivElement>(null)
  const preview=useRef<HTMLDivElement>(null)
  const mapRef=useRef<L.Map|null>(null)
  const pick=useRef(select)
  pick.current=select
  const [full,setFull]=useState(false)
  const [showPoints,setShowPoints]=useState(true)
  const [offline,setOffline]=useState(true)
  const route=result?.status==='ok'?result:undefined
  const stop=route?.stops.find(s=>s.place_id===active?.id)
  const stops=()=>route?.stops.map(s=>lookup(catalog,s.place_id))||[]
  useEffect(()=>{
    const map=L.map(el.current!,{zoomControl:false,attributionControl:false,minZoom:7,maxZoom:18,zoomSnap:.5,zoomDelta:1,scrollWheelZoom:true,preferCanvas:true})
    mapRef.current=map
    map.setView(coords(origin),13)
    const removeBase=addBase(map,setOffline)
    map.on('click',()=>pick.current(undefined))
    const observer=new ResizeObserver(()=>map.invalidateSize({pan:false}))
    observer.observe(el.current!)
    const esc=(e:KeyboardEvent)=>{if(e.key==='Escape'&&!document.querySelector('dialog[open]')){setFull(false);pick.current(undefined)}}
    document.addEventListener('keydown',esc)
    return ()=>{observer.disconnect();removeBase();map.remove();mapRef.current=null;document.removeEventListener('keydown',esc)}
  },[])
  useEffect(()=>{
    const map=mapRef.current!
    map.invalidateSize()
    if(!el.current?.clientWidth)return
    if(active){
      const z=Math.max(map.getZoom(),route?15.5:14.5)
      // Keep the selected pin in view above the card on narrower maps.
      const size=map.getSize()
      const card=preview.current
      const offset=card && card.offsetLeft+card.offsetWidth+26>size.x/2
        ? Math.max(0, (size.y-card.offsetTop-76)/2) : 0
      const point=map.project(coords(active),z).add([0,offset])
      map.setView(map.unproject(point,z),z,{animate:false})
    }else focus(map,origin,stops())
  },[origin,route,active,mobileVisible,full])
  useEffect(()=>{
    const map=mapRef.current!
    const pins=L.layerGroup().addTo(map)
    const routeLayer=L.layerGroup().addTo(map)
    const visit=stops()
    if(route){
      const path=[origin,...visit,origin].map(coords)
      L.polyline(path,{color:'white',weight:7,opacity:.94,interactive:false}).addTo(routeLayer)
      L.polyline(path,{color:'#2158de',weight:4,opacity:.95,dashArray:'8 7',interactive:false}).addTo(routeLayer)
    }
    function add(p:Place,num?:number,small=false,withLabel=false){
      const first=p.id===origin.id
      const size=first?41:num?33:small?12:33
      const marker=L.marker(coords(p),{
        icon:L.divIcon({className:active?.id===p.id?'map-marker focused-pin':'map-marker',html:pinHtml(p,first,num,small,withLabel),iconSize:[size,size],iconAnchor:[size/2,first?size: size/2]}),
        title:p.name,keyboard:true,riseOnHover:true,zIndexOffset:active?.id===p.id?3000:first?2000:num?1000:small?0:400,
      }).addTo(pins)
      const tip=document.createElement('span')
      tip.textContent=(num?num+'. ':'')+p.name
      if(!withLabel)marker.bindTooltip(tip,{direction:'top',offset:[0,-size/2-2]})
      marker.on('click',()=>pick.current(p))
      marker.getElement()?.setAttribute('aria-label',p.name)
    }
    const draw=()=>{
      pins.clearLayers()
      add(origin,undefined,false,!active)
      const loc=(p:Place)=>map.latLngToLayerPoint(coords(p))
      const placed=[loc(origin)]
      visit.forEach((p,i)=>{add(p,i+1);placed.push(loc(p))})
      if(active&&active.id!==origin.id&&!visit.some(p=>p.id===active.id)){
        add(active);placed.push(loc(active))
      }
      if(!showPoints||route)return
      const byPriority=(p:Place)=>{const i=namePriority.indexOf(p.name);return i===-1?999:i}
      for(const p of [...catalog.places].sort((a,b)=>byPriority(a)-byPriority(b))){
        if(p.id===origin.id||p.id===active?.id)continue
        const point=loc(p)
        const distance=Math.min(...placed.map(q=>point.distanceTo(q)))
        const small=distance<48
        if(!small)placed.push(point)
        const label=!small&&distance>76&&['Ga Đà Nẵng','Biển Mỹ Khê','Chợ Cồn','Cầu Thuận Phước','Cầu Trần Thị Lý','Cầu Rồng','Đô thị cổ Hội An'].includes(p.name)
        add(p,undefined,small,label)
      }
    }
    draw()
    map.on('zoomend',draw)
    return ()=>{map.off('zoomend',draw);pins.remove();routeLayer.remove()}
  },[origin,route,active,catalog,showPoints])
  const reset=()=>{select(undefined);focus(mapRef.current!,origin,stops())}
  const choose=(p:Place)=>{setFull(false);onChoose(p)}
  return <section className={'map-wrap '+(full?'fullscreen':'')} aria-label="Bản đồ Đà Nẵng">
    <div className="map-surface" ref={el}/>
    <div className="map-top">
      <button className="map-search" onClick={openPlaces}><Search size={19}/><span>Tìm trong {catalog.places.length} địa điểm</span></button>
      <button className="map-control" onClick={()=>setFull(!full)} title={full?'Thu nhỏ':'Mở rộng bản đồ'} aria-label={full?'Thu nhỏ':'Mở rộng bản đồ'}>
        {full?<Minimize2 size={19}/>:<Maximize2 size={19}/>}
      </button>
    </div>
    <div className="map-controls">
      {!route&&<button className={'map-control '+(showPoints?'on':'')} aria-pressed={showPoints} aria-label="Hiện địa điểm" title="Ẩn hoặc hiện địa điểm" onClick={()=>setShowPoints(!showPoints)}><Layers size={19}/></button>}
      <button className="map-control" title={route?'Xem toàn tuyến':'Về điểm xuất phát'} aria-label={route?'Xem toàn tuyến':'Về điểm xuất phát'} onClick={reset}>
        {route?<Scan size={20}/>:<LocateFixed size={20}/>}
      </button>
      <div className="zoom-pair">
        <button className="map-control" title="Phóng to" aria-label="Phóng to" onClick={()=>mapRef.current!.zoomIn()}><Plus size={20}/></button>
        <button className="map-control" title="Thu nhỏ bản đồ" aria-label="Thu nhỏ bản đồ" onClick={()=>mapRef.current!.zoomOut()}><Minus size={20}/></button>
      </div>
    </div>
    {!active&&(route||showPoints)&&<div className="map-legend">
      {route?<><Route size={17}/>Đường nối minh họa thứ tự ghé</>:<><i className="legend-origin"/><span>Điểm xuất phát</span><i className="legend-spot"/><span>Điểm tham quan</span></>}
    </div>}
    {active&&<div className="place-preview" ref={preview} key={active.id}>
      <div className="preview-heading">
        <h3>{active.name}</h3><button aria-label="Đóng thông tin địa điểm" className="icon" onClick={()=>select(undefined)}><X size={18}/></button>
      </div>
      <p className="place-area"><MapPin size={15}/>{active.area||'Đà Nẵng'} · {active.origin_only?'Nhà ga':active.tags.map(t=>interests[t]?.[0]).filter(Boolean).join(', ')}</p>
      <Environment place={active}/>
      {active.id===origin.id?<p className="datum"><Flag size={16}/>Điểm xuất phát và quay về</p>:active.origin_only?
        <p className="datum"><TrainFront size={16}/>Chỉ dùng làm điểm đi và về</p>:stop?<>
        <p className="datum"><Clock3 size={16}/>Đến {stop.arrival} · Ghé {stop.start} – {stop.end}</p>
        <p className="datum"><Ticket size={16}/>{money(stop.ticket_vnd)} · +{stop.reward} điểm thưởng</p>
      </>:<>
        <p className="datum"><Clock3 size={16}/>{active.access_mode==='fixed_start'?'Suất diễn ':' '}{active.windows.map(w=>w.join('–')).join(' · ')}</p>
        <p className="datum"><Ticket size={16}/>{active.ticket_vnd?money(active.ticket_vnd):'Miễn phí'} · Dữ liệu {formatDate(catalog.visit_date)}</p>
      </>}
      {result&&active.id!==origin.id&&<HourlyRain result={result} place={active} stop={stop} onMap/>}
      <PlaceGuide place={active}/>
      {active.id!==origin.id&&<button className="secondary" onClick={()=>choose(active)}><MapIcon size={16}/>Chọn làm điểm xuất phát</button>}
    </div>}
    <div className="map-credit">{offline?'Sơ đồ minh họa · ':''}<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap contributors</a></div>
  </section>
}
