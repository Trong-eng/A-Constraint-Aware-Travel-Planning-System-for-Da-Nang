import { useEffect, useRef, useState, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { MapPin, X, Route, History, Map as MapIcon, CircleHelp, CalendarDays, ChevronRight, Compass, ChevronDown, LoaderCircle, Landmark, AlarmClock, Wallet, Sunset, Sun, type LucideIcon } from 'lucide-react'
import '@fontsource/be-vietnam-pro/400.css'
import '@fontsource/be-vietnam-pro/500.css'
import '@fontsource/be-vietnam-pro/600.css'
import '@fontsource/be-vietnam-pro/700.css'
import '@fontsource/be-vietnam-pro/800.css'
import 'leaflet/dist/leaflet.css'
import './style.css'
import { type Trip, type Catalog, type Result, type Place, DEFAULT_TIME_LIMIT_SECONDS, defaults, loadJson, lookup, money, formatDate, presets } from './model'
import { TripForm } from './TripForm'
import { Itinerary, Comparison, Details, JsonView } from './Itinerary'
import { TripMap } from './TripMap'
import { PlaceList } from './PlaceGuide'

type Overlay='origin'|'presets'|'help'|'history'|'details'|'compare'|'json'|'catalog'
const historyKey='dananggo:plans:v1'
const titles:Record<Overlay,string>={
  origin:'Chọn điểm xuất phát',presets:'Kịch bản mẫu',help:'Hướng dẫn sử dụng',history:'Lịch sử chuyến đi',
  details:'Thông tin bộ giải',compare:'So sánh lịch trình',json:'Yêu cầu gửi đến bộ giải',catalog:'Khám phá địa điểm',
}
function Modal({title,children,close,wide}:{title:string;children:ReactNode;close:()=>void;wide?:boolean}){
  const ref=useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    const dialog=ref.current!
    dialog.showModal()
    dialog.querySelector('input')?.focus()
    return ()=>dialog.close()
  },[])
  return <dialog ref={ref} className={wide?'wide':''} aria-label={title} onCancel={close} onClick={e=>{if(e.target===e.currentTarget)close()}}>
    <div className="modal-wrap">
      <div className="modal-header"><h2>{title}</h2><button className="icon" onClick={close} aria-label="Đóng"><X size={20}/></button></div>
      <div className="modal-content">{children}</div>
    </div>
  </dialog>
}

const presetIcons:LucideIcon[]=[Sun,Wallet,AlarmClock,Landmark,Sunset]
function Help({catalog}:{catalog:Catalog}){
  return <div className="guide">
    <h3>Chọn nơi bắt đầu và kết thúc</h3>
    <p>Chọn Ga Đà Nẵng hoặc một trong 100 địa điểm tham quan trên biểu mẫu hay bản đồ. Lịch quay về chính nơi này. Đây là điểm hẹn, không tính lượt tham quan, tiền vé hay điểm thưởng.</p>
    <h3>Tìm hiểu điểm đến</h3>
    <p>Bấm ghim trên bản đồ hoặc chọn “Giới thiệu” trong danh sách địa điểm và lịch trình để xem ở đó có gì. Mô tả có sẵn trên máy. “Đọc bài giới thiệu” mở trang nguồn trong tab mới và cần kết nối mạng.</p>
    <h3>Tránh mưa theo giờ</h3>
    <p>Khi bạn lập lịch, ứng dụng lấy xác suất mưa từ Open-Meteo theo ngày và tọa độ từng điểm. Nếu chỉ một phần lượt ghé trùng giờ có xác suất mưa trên 50%, bộ giải sẽ bỏ khung giờ đó tại điểm ngoài trời và điểm kết hợp. Mức 50% vẫn được phép. Điểm trong nhà, thời gian chờ và di chuyển không chịu giới hạn này.</p>
    <p>Chọn ngày từ {formatDate(catalog.min_date)} đến {formatDate(catalog.max_date)}. Với ngày đã qua, ứng dụng dùng dự báo lưu trữ. Mở thông tin mưa dưới từng điểm trong lịch để xem xác suất theo giờ Việt Nam.</p>
    <h3>Nhập yêu cầu hoặc thử một kịch bản mẫu</h3>
    <p>Ngày {formatDate(catalog.visit_date)}, trước khi xét mưa, bộ giải có 100 điểm tham quan nếu đi từ ga. Nếu đi từ một điểm du lịch, bộ giải xét 99 điểm còn lại. Những ngày khác có thể có ít điểm hơn do giờ mở cửa hoặc thông tin vé. Giờ mở cửa và giá vé trên bản đồ lấy từ ngày tham chiếu.</p>
    <p>Ngân sách chỉ tính tiền vé. Thời gian ghé áp dụng cho từng nơi thông thường. Suất diễn luôn theo giờ bắt đầu và kết thúc của chương trình. Các điểm dùng chung một vé chỉ tính tiền một lần.</p>
    <p>Giới hạn đi đường tính tổng số phút trên ô tô, gồm cả lượt về. Xóa giá trị nếu không muốn đặt giới hạn. Mỗi nơi ghé được 1 điểm, cộng thêm 1 cho mỗi sở thích trùng khớp.</p>
    <h3>Lập lịch và so sánh</h3>
    <p>“Thời gian giải tối đa” mặc định là {DEFAULT_TIME_LIMIT_SECONDS} giây. Bạn có thể nhập số nguyên từ 2 trở lên. Giới hạn này chỉ áp dụng cho bước tìm lịch của CP-SAT. Thời gian lấy dự báo và kiểm tra kết quả được tính riêng.</p>
    <p>Nhấn “Lập lịch trình” để bắt đầu. Chọn một điểm trong lịch để tìm trên bản đồ. Thay đổi yêu cầu và lập lại để so sánh hai kết quả.</p>
    <p>Đường nối các ghim minh họa thứ tự ghé. Thời gian ô tô lấy từ ma trận OSRM đã lưu theo từng chiều. Giờ đi thực tế có thể khác do giao thông.</p>
  </div>
}
function loadHistory(catalog:Catalog):Result[]{
  try{
    const saved:Result[]=JSON.parse(localStorage.getItem(historyKey)||'[]')
    const plans=saved.filter(r=>r.status==='ok'&&r.validation.valid&&lookup(catalog,r.request.origin_id)&&r.stops.every(s=>lookup(catalog,s.place_id))).slice(0,10)
    // Earlier versions used a fixed search limit and did not save it.
    for (const plan of plans) plan.request.time_limit_seconds ??= DEFAULT_TIME_LIMIT_SECONDS
    return plans
  }catch{return []}
}

function Planner({catalog}:{catalog:Catalog}){
  const [trip,setTrip]=useState(()=>defaults(catalog))
  const [history,setHistory]=useState(()=>loadHistory(catalog))
  const [preset,setPreset]=useState('')
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [result,setResult]=useState<Result>()
  const [previous,setPrevious]=useState<Result>()
  const [overlay,setOverlay]=useState<Overlay>()
  const [active,setActive]=useState<Place>()
  const [mapVisible,setMapVisible]=useState(false)
  const [elapsed,setElapsed]=useState(0)
  const [last,setLast]=useState<Result>()
  const origin = lookup(catalog,result?.request.origin_id ?? trip.origin_id)
  useEffect(()=>{
    if(!busy) return
    const start=Date.now()
    const interval=setInterval(()=>setElapsed(Math.floor((Date.now()-start)/1000)),300)
    return ()=>clearInterval(interval)
  },[busy])
  const change=(next:Trip)=>{
    setTrip(next);setPreset('');setError('')
    if(next.origin_id!==trip.origin_id)setActive(undefined)
  }
  const close=()=>setOverlay(undefined)
  const chooseOrigin=(place:Place)=>{
    change({...trip,origin_id:place.id});close();setResult(undefined);setActive(undefined);setMapVisible(false)
  }
  const showMapPlace=(place:Place)=>{
    setActive({...place}); setMapVisible(true);close()
  }
  const selectPin=(p?:Place)=>{
    setActive(p)
    if(p&&result)document.getElementById('stop-'+p.id)?.scrollIntoView({block:'nearest',behavior:'smooth'})
  }
  const solve=async (req:Trip)=>{
    if(busy)return
    setBusy(true); setElapsed(0);setError('');setActive(undefined)
    try{
      const next=await loadJson<Result>('/api/plan',req)
      setResult(next);setMapVisible(false);setOverlay(undefined)
      if(next.status==='ok'){
        setPrevious(last||history[0])
        setLast(next)
        const updated=[next,...history].slice(0,10)
        setHistory(updated)
        try{ localStorage.setItem(historyKey,JSON.stringify(updated)) }catch{ /* Session history still works. */ }
      }
    }catch(e){
      setError(e instanceof Error&&e.name==='Error'?e.message:'Không thể kết nối bộ giải. Kiểm tra máy chủ rồi thử lại.')
    }finally{setBusy(false)}
  }
  const edit=()=>{setResult(undefined);setMapVisible(false);setActive(undefined)}
  const togglePlan=()=>{
    setMapVisible(false)
    setActive(undefined)
    if(result) edit()
    else if(last) setResult(last)
    else document.querySelector('.panel-scroller')?.scrollTo({top:0,behavior:'smooth'})
  }
  const restore=(r:Result,i:number)=>{
    setTrip(r.request);setResult(r);setLast(r);setPrevious(history[i+1]||history[i-1])
    setActive(undefined);setPreset('');setMapVisible(false);close();setError('')
  }
  return <main>
    <header className="navbar">
      <div className="brand"><img src="/mark.svg" alt=""/><span>Danang<b>Go</b></span></div>
      <nav>
        <button className="nav-active" disabled={busy} onClick={togglePlan}>
          <Route size={18}/><span>{result?'Chỉnh lịch':last?'Xem lịch':'Lập lịch trình'}</span>
        </button>
        <button disabled={busy} onClick={()=>setOverlay('catalog')} aria-label="Địa điểm"><MapPin size={18}/><span>Địa điểm</span></button>
        <button disabled={busy} onClick={()=>setOverlay('history')} aria-label="Lịch sử"><History size={18}/><span>Lịch sử</span></button>
      </nav>
      <div className="nav-right">
        <button className="help" onClick={()=>setOverlay('help')} aria-label="Hướng dẫn"><CircleHelp size={18}/><span>Hướng dẫn</span></button>
        <button className="solver-status" onClick={()=>setOverlay('details')} aria-label="Thông tin bộ giải"><i className={busy?'working':''}/>CP-SAT<ChevronDown size={15}/></button>
      </div>
    </header>
    <div className="mobile-toggle">
      <button className={!mapVisible?'on':''} onClick={()=>setMapVisible(false)}><Route size={16}/>{result?'Lịch trình':'Thiết lập'}</button>
      <button className={mapVisible?'on':''} onClick={()=>setMapVisible(true)}><MapIcon size={16}/>Bản đồ</button>
    </div>
    <div className={'workspace '+(mapVisible?'see-map':'')}>
      <aside aria-label="Chuyến đi">
        {result?<Itinerary result={result} catalog={catalog} previous={previous} edit={edit} active={active} select={showMapPlace} details={()=>setOverlay('details')} compare={()=>setOverlay('compare')}/>:
          <TripForm catalog={catalog} trip={trip} change={change} solve={solve} error={error} chooseOrigin={()=>setOverlay('origin')} choosePreset={()=>setOverlay('presets')} preview={()=>setOverlay('json')} help={()=>setOverlay('help')} preset={preset} busy={busy} hasPlan={!!last}/>}
      </aside>
      <TripMap origin={origin} catalog={catalog} onChoose={chooseOrigin} active={active} select={selectPin}
        result={result} openPlaces={()=>setOverlay('catalog')} mobileVisible={mapVisible}/>
      {busy&&<div className="solving" role="status"><div><LoaderCircle size={27} className="animate-spin"/>
        <div><strong>Đang sắp xếp hành trình</strong><p>Kiểm tra dự báo mưa và tính lộ trình phù hợp…</p></div>
        <span>{elapsed}s</span></div></div>}
    </div>
    {overlay&&<Modal close={close} title={titles[overlay]} wide={overlay==='compare'} key={overlay}>
      {(overlay==='origin'||overlay==='catalog')&&<PlaceList mode={overlay} catalog={catalog} origin={origin} onChoose={overlay==='origin'?chooseOrigin:showMapPlace}/>}
      {overlay==='help'&&<Help catalog={catalog}/>}
      {overlay==='presets'&&<>
        <p className="muted">Kịch bản mẫu giữ nguyên ngày, điểm xuất phát và thời gian giải tối đa của bạn.</p>
        {presets.map(({name,...settings},i)=>{const Icon=presetIcons[i];return <button className="place-row" key={name} onClick={()=>{change({...trip,...settings});setPreset(name);close()}}>
          <i><Icon size={20}/></i><span><b>{name}</b><small>{settings.start} – {settings.end} · {money(settings.budget_vnd)} · {settings.visit_minutes} phút/điểm</small></span><ChevronRight size={17}/>
        </button>})}</>}
      {overlay==='history'&&<>
        {!history.length?<div className="empty"><Compass size={36}/><h3>Chưa có lịch trình</h3><p>Những chuyến đi đã lập thành công sẽ xuất hiện ở đây.</p></div>:<>
          <p className="muted">Tối đa 10 lịch gần nhất được lưu trên trình duyệt này.</p>
          {history.map((r,i)=><button className="place-row" key={i} onClick={()=>restore(r,i)}>
            <i><CalendarDays size={19}/></i><span><b>{lookup(catalog,r.request.origin_id).name} · {r.stops.length} điểm ghé</b>
              <small>{formatDate(r.request.visit_date)} · {r.request.start} – {r.return_time} · {money(r.total_cost_vnd)}</small></span><ChevronRight size={17}/></button>)}
        </>}
      </>}
      {overlay==='compare'&&previous&&result&&<Comparison catalog={catalog} prev={previous} cur={result}/>}
      {overlay==='details'&&<Details result={result} request={result?.request??trip}/>}
      {overlay==='json'&&<JsonView data={trip}/>}
    </Modal>}
  </main>
}
function App(){
  const [catalog,setCatalog]=useState<Catalog>()
  const [error,setError]=useState(false)
  useEffect(()=>{loadJson<Catalog>('/api/catalog').then(setCatalog).catch(()=>setError(true))},[])
  if(!catalog)return <div className="boot"><img src="/mark.svg" alt=""/>{error?<><h2>Không tải được danh sách địa điểm</h2><p>Kiểm tra máy chủ demo rồi tải lại trang.</p><button className="secondary" onClick={()=>location.reload()}>Thử lại</button></>:<p>Đang mở bản đồ Đà Nẵng…</p>}</div>
  return <Planner catalog={catalog}/>
}
createRoot(document.getElementById('root')!).render(<App/>)
