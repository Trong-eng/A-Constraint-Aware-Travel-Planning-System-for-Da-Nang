import { useState } from 'react'
import { Environment } from './Weather'
import { ArrowUpRight, BookOpen, Check, ChevronDown, ChevronRight, MapPin, Search, TrainFront } from 'lucide-react'
import { type Catalog, type Place, searchPlaces } from './model'

export function PlaceGuide({place}:{place:Place}) {
  const guide = place.guide
  if (!guide) return null
  const source = new URL(guide.url).hostname.replace(/^www\./, '')
  return <div className="place-guide">
    <p>{guide.description}</p>
    <a href={guide.url} target="_blank" rel="noopener noreferrer"
      aria-label={`Đọc bài giới thiệu về ${place.name} trên ${source} (mở tab mới)`}>
      <span><BookOpen size={16}/>Đọc bài giới thiệu<ArrowUpRight size={16}/></span>
      <small>{source}</small>
    </a>
  </div>
}

export function StopGuide({place}:{place:Place}) {
  if (!place.guide) return null
  return <details className="stop-guide">
    <summary aria-label={`Giới thiệu về ${place.name}`}><BookOpen size={15}/>Giới thiệu<ChevronDown size={15}/></summary>
    <PlaceGuide place={place}/>
  </details>
}

type ListProps = {catalog:Catalog;origin:Place;onChoose:(p:Place)=>void;mode:'origin'|'catalog'}
export function PlaceList({catalog,origin,onChoose,mode}:ListProps){
  const [query,setQuery]=useState('')
  const [expanded,setExpanded]=useState<string>()
  const matches=searchPlaces(catalog,query)
  return <div className="places-list">
    <div className="searchrow">
      <label className="control"><Search size={18}/><input value={query} onChange={e=>{setQuery(e.target.value);setExpanded(undefined)}}
        onKeyDown={e=>{if(e.key==='Enter'&&matches[0])onChoose(matches[0])}} placeholder="Tìm theo tên hoặc khu vực…" aria-label="Tìm địa điểm"/>
      </label>
      <span>{matches.length} địa điểm · {mode==='origin'?'Lịch sẽ về lại điểm đã chọn':'Chọn tên để xem trên bản đồ'}</span>
    </div>
    {matches.map(p=>{
      const open = expanded===p.id
      return <div className="catalog-entry" key={p.id}>
        <button className="place-row" onClick={()=>onChoose(p)}>
          <i>{p.origin_only?<TrainFront size={19}/>:<MapPin size={18}/>}</i>
          <span><b>{p.name}</b><small>{p.origin_only?'Chỉ dùng làm điểm đi và về':p.area||'Đà Nẵng'}</small><Environment place={p}/></span>
          {p.id===origin.id?<Check size={18} color="#245beb"/>:<ChevronRight size={17}/>}
        </button>
        {p.guide&&<button className="guide-toggle" aria-expanded={open} aria-label={`Giới thiệu về ${p.name}`}
          onClick={()=>setExpanded(open?undefined:p.id)}>
          <BookOpen size={16}/><span>Giới thiệu</span><ChevronDown size={14}/>
        </button>}
        {open&&<PlaceGuide place={p}/>}
      </div>
    })}
    {!matches.length&&<p className="empty">Không tìm thấy địa điểm. Thử nhập tên ngắn hơn.</p>}
  </div>
}
