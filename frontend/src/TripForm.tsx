import {useState, type FormEvent} from 'react'
import { WeatherRule } from './Weather'
import { CalendarDays, ChevronDown, Clock3, CircleHelp, Hourglass, MapPin, RotateCcw, Route, SlidersHorizontal, Wallet, CarFront, Timer, Check, LoaderCircle, ChevronUp } from 'lucide-react'
import { type Trip, type Catalog, DEFAULT_TIME_LIMIT_SECONDS, defaults, lookup, formatDate, interests, validTimeLimit } from './model'

const limitError = 'Thời gian giải tối đa phải là số nguyên từ 2 giây trở lên.'

type FormProps = {
  catalog: Catalog; trip: Trip; change: (next: Trip) => void; solve: (next: Trip) => void
  chooseOrigin: () => void; choosePreset: () => void; preview: () => void; help: () => void
  preset: string; busy: boolean; hasPlan: boolean; error: string
}
export function TripForm({catalog,trip,change,solve,chooseOrigin,choosePreset,preview,help,preset,busy,hasPlan,error}:FormProps) {
  const [expanded,setExpanded] = useState(false)
  const [invalid,setInvalid] = useState('')
  const update = (patch: Partial<Trip>) => {setInvalid(''); change({...trip,...patch})}
  const origin = lookup(catalog,trip.origin_id)
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (busy) return
    if (trip.start >= trip.end) {setInvalid('Giờ về phải sau giờ đi trong cùng một ngày.'); return}
    if (!Number.isSafeInteger(trip.budget_vnd)) {setInvalid('Vui lòng nhập ngân sách vé.'); return}
    if (!validTimeLimit(trip.time_limit_seconds)) {setInvalid(limitError); return}
    setInvalid('')
    solve(trip)
  }
  return <form className="trip-form" onSubmit={submit}>
    <div className="panel-scroller">
      <div className="cover">
        <h1>Khám phá<br/><strong>Đà Nẵng</strong></h1>
      </div>
      <fieldset className="form-content" disabled={busy}>
        <div className="section-top">
          <h2>Thiết lập chuyến đi</h2>
          <button type="button" className="reset" aria-label="Đặt lại form" title="Đặt lại form" onClick={()=>{change(defaults(catalog));setExpanded(false);setInvalid('')}}><RotateCcw size={17}/></button>
        </div>
        <button type="button" className="preset-trigger" onClick={()=>{setInvalid('');choosePreset()}}>
          <SlidersHorizontal size={17}/><span>{preset || 'Chọn kịch bản mẫu'}</span><ChevronDown size={16}/>
        </button>
        <div className="field">
          <div className="field-name">Điểm xuất phát và quay về</div>
          <button type="button" className="control" onClick={chooseOrigin} aria-label={'Chọn điểm xuất phát và quay về, ' + origin.name}>
            <MapPin size={18} className="primary-icon"/><span className="truncate">{origin.name}</span><ChevronDown size={17} className="ml-auto"/>
          </button>
        </div>
        <label className="field">
          <span className="field-name">Ngày tham quan</span>
          <span className="control date-control">
            <CalendarDays size={17}/><span>{formatDate(trip.visit_date) || 'Chọn ngày'}</span><ChevronDown size={17} className="ml-auto"/>
            <input type="date" aria-label="Ngày tham quan" required value={trip.visit_date} min={catalog.min_date} max={catalog.max_date}
              onChange={e=>update({visit_date:e.target.value})} onClick={e=>{try { e.currentTarget.showPicker() } catch { /* Native picker on mobile. */ }}}/>
          </span>
        </label>
        <WeatherRule catalog={catalog} date={trip.visit_date}/>
        <div className="form-grid">
          {(['start','end'] as const).map(key=><label className="field" key={key}>
            <span className="field-name">{key==='start'?'Giờ xuất phát':'Hạn quay về'}</span>
            <span className="control time-control">
              <Clock3 size={17}/>
              <input aria-label={key==='start'?'Giờ xuất phát':'Hạn quay về'} lang="vi" type="time" required value={trip[key]} onChange={e=>update({[key]:e.target.value})}/>
            </span>
          </label>)}
        </div>
        <label className="field">
          <span className="field-name">Ngân sách vé</span>
          <span className="control"><Wallet size={17}/>
            <input aria-label="Ngân sách vé" required inputMode="numeric" maxLength={15} placeholder="0"
              value={Number.isNaN(trip.budget_vnd)?'':trip.budget_vnd.toLocaleString('vi-VN')}
              onChange={e=>{const raw=e.target.value.replace(/\D/g,'');update({budget_vnd:raw===''?NaN:Number(raw)})}}/>
            <span className="suffix">VNĐ</span>
          </span>
        </label>
        <div className="form-grid">
          <div className="field">
            <div className="field-name">Ghé mỗi điểm <button type="button" aria-label="Giải thích thời lượng" onClick={help}><CircleHelp size={14}/></button></div>
            <label className="control"><Timer size={17}/>
              <input type="number" min={1} max={1440} required aria-label="Số phút ghé mỗi điểm" value={Number.isNaN(trip.visit_minutes)?'':trip.visit_minutes} onChange={e=>update({visit_minutes:e.target.valueAsNumber})}/>
              <span className="suffix">phút</span>
            </label>
          </div>
          <div className="field">
            <div className="field-name">Đi đường tối đa <button type="button" aria-label="Giải thích giới hạn đi đường" onClick={help}><CircleHelp size={14}/></button></div>
            <label className="control"><CarFront size={18}/>
              <input type="number" min={0} aria-label="Tổng số phút đi đường tối đa" placeholder="Không giới hạn" value={trip.max_travel_minutes??''} onChange={e=>update({max_travel_minutes:e.target.value===''?undefined:e.target.valueAsNumber})}/>
              {trip.max_travel_minutes !== undefined && <span className="suffix">phút</span>}
            </label>
          </div>
        </div>
        <label className="field">
          <span className="field-name">Thời gian giải tối đa <span className="optional ml-auto">Mặc định {DEFAULT_TIME_LIMIT_SECONDS} giây</span></span>
          <span className="control"><Hourglass size={17}/>
            <input type="number" name="time_limit_seconds" aria-label="Thời gian giải tối đa (giây)"
              inputMode="numeric" min={2} step={1} required aria-invalid={invalid===limitError}
              value={Number.isNaN(trip.time_limit_seconds)?'':trip.time_limit_seconds}
              onInvalid={e=>{e.preventDefault();e.currentTarget.focus();setInvalid(limitError)}}
              onChange={e=>update({time_limit_seconds:e.target.valueAsNumber})}/>
            <span className="suffix">giây</span>
          </span>
        </label>
        <div className="field">
          <div className="field-name">Sở thích <span className="optional">Tùy chọn</span>
            {trip.interests.length>0&&<button className="clear-tags" type="button" onClick={()=>update({interests:[]})}>Bỏ chọn</button>}
          </div>
          <div className="tags">
            {Object.entries(interests).filter(([tag],i)=>expanded || i<5 || trip.interests.includes(tag)).map(([tag,[label,Icon]])=>{
              const active = trip.interests.includes(tag)
              return <button type="button" title={catalog.tags[tag]} key={tag} aria-pressed={active} onClick={()=>update({
                interests: active ? trip.interests.filter(v=>v!==tag) : [...trip.interests,tag],
              })}><Icon size={15}/>{label}{active&&<Check size={13} strokeWidth={3}/>}</button>
            })}
            <button className="more" aria-expanded={expanded} type="button" onClick={()=>setExpanded(!expanded)}>{expanded?<><ChevronUp size={15}/>Thu gọn</>:<>Thêm <ChevronDown size={15}/></>}</button>
          </div>
        </div>
        <button type="button" className="json-link" onClick={preview}>Xem yêu cầu JSON</button>
      </fieldset>
    </div>
    <div className="form-foot">
      {(invalid||error)&&<div className="notice" role="alert">{invalid||error}</div>}
      <button className="primary" type="submit" disabled={busy}>{busy?<><LoaderCircle className="animate-spin" size={20}/>Đang lập lịch…</>:<><Route size={20}/>{hasPlan?'Lập lại lịch trình':'Lập lịch trình'}</>}</button>
    </div>
  </form>
}
