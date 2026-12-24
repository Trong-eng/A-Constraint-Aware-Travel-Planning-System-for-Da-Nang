import { useState } from 'react'
import { StopGuide } from './PlaceGuide'
import { Environment, HourlyRain, WeatherReport } from './Weather'
import { MapPin, Clock3, CarFront, Flag, Compass, Calendar, Route, CircleCheck, Code2, Coins, GitCompareArrows, Pencil, ListChecks, Hourglass, CalendarClock, ChartNoAxesColumnIncreasing, Check, Copy } from 'lucide-react'
import { type Catalog, type Trip, type Result, type Place, money, duration, minutes, visitTime, waitTime, lookup, formatDate, interests, validTimeLimit } from './model'

export function JsonView({data}:{data:unknown}) {
  const [copied,setCopied] = useState('')
  const value = JSON.stringify(data,null,2)
  return <div className="json">
    <button className="secondary" onClick={async()=>{
      try { await navigator.clipboard.writeText(value); setCopied('Đã sao chép') } catch {setCopied('Hãy chọn và sao chép văn bản bên dưới')}
    }}>{copied?<Check size={16}/>:<Copy size={16}/>}{copied||'Sao chép JSON'}</button>
    <pre tabIndex={0}>{value}</pre>
  </div>
}
export function Details({result,request}:{result?:Result;request:Trip}){
  const [tab,setTab]=useState('stats')
  const solver=result?.solver
  return <>
    <div className="subnav">{[['stats','Tổng quan'],['input','JSON đầu vào'],...(result?[['output','JSON kết quả']]:[])].map(([k,n])=>
      <button key={k} aria-pressed={tab===k} onClick={()=>setTab(k)}>{n}</button>)}</div>
    {tab==='stats' ? <>
      <div className="about-solver"><ChartNoAxesColumnIncreasing size={23}/><div><strong>OR-Tools CP-SAT</strong><p>Bộ giải ưu tiên tổng điểm thưởng cao nhất. Nếu hai lịch bằng điểm, lịch ít phút đi đường hơn được ưu tiên.</p></div></div>
      <dl className="key-values">
        <div><dt>Thời gian di chuyển</dt><dd>Ma trận OSRM · Ô tô</dd></div>
        <div><dt>Thời gian giải tối đa</dt><dd>{validTimeLimit(request.time_limit_seconds)?request.time_limit_seconds+' giây':'Chưa hợp lệ'}</dd></div>
        <div><dt>Khởi tạo</dt><dd>Gợi ý Greedy</dd></div>
        {result&&solver&&<>
          {result.weather&&<>
            <div><dt>Có dữ liệu trong ngày</dt><dd>{result.weather.original_count}</dd></div>
            <div><dt>Đủ giờ ghé trước khi xét mưa</dt><dd>{result.weather.time_eligible_count}</dd></div>
            <div><dt>Không còn giờ ghé do mưa</dt><dd>{result.weather.excluded_ids.length}</dd></div>
          </>}
          <div><dt>Địa điểm ứng viên</dt><dd>{result.candidate_count}</dd></div>
          <div><dt>Trạng thái CP-SAT</dt><dd>{solver.status}</dd></div>
          <div><dt>Thời gian giải</dt><dd>{solver.wall_time_seconds.toLocaleString('vi-VN',{maximumFractionDigits:4})} giây</dd></div>
          <div><dt>Điểm thưởng U</dt><dd>{solver.total_utility??'—'}</dd></div>
          <div><dt>Di chuyển T</dt><dd>{result.status==='ok'?result.total_travel_minutes+' phút':'—'}</dd></div>
          <div><dt>Điểm xếp lịch Z</dt><dd>{solver.objective_value??'—'}</dd></div>
          <div><dt>Cận trên</dt><dd>{solver.best_objective_bound??'—'}</dd></div>
          <div><dt>Khoảng cách tới cận trên (gap)</dt><dd>{solver.gap_percent==null?'—':solver.gap_percent.toLocaleString('vi-VN',{maximumFractionDigits:2})+'%'}</dd></div>
          <div><dt>Kiểm tra ràng buộc</dt><dd>{result.validation.valid?'Hợp lệ · 0 lỗi':'Chưa có lịch để kiểm'}</dd></div>
        </>}
      </dl>
      {result&&solver&&<p className="muted">{result.status!=='ok'?result.reason:solver.optimal?'Đã chứng minh không có lịch nào tốt hơn theo hàm mục tiêu.':`Đã có lịch hợp lệ. Trong giới hạn ${request.time_limit_seconds} giây, bộ giải chưa chứng minh được đây là lịch tốt nhất.`} {result.status==='ok'&&<>Điểm xếp lịch Z = {solver.utility_weight} × U − T. Gap chỉ cho biết khoảng cách tới cận trên, mức cải thiện thực tế có thể thấp hơn.</>}</p>}
      {!result&&<p className="muted">Sau khi lập lịch, mở lại mục này để xem điểm số, trạng thái tối ưu và kết quả kiểm tra.</p>}
    </> : <JsonView key={tab} data={tab==='input'?request:result}/>}
  </>
}

function compareData(r:Result, catalog: Catalog) {
  return [
    lookup(catalog,r.request.origin_id).name,formatDate(r.request.visit_date),
    r.request.start+' – '+r.request.end,money(r.request.budget_vnd),
    duration(r.request.visit_minutes),r.request.max_travel_minutes==null?'Không giới hạn':duration(r.request.max_travel_minutes),
    r.request.time_limit_seconds+' giây',
    r.request.interests.map(t=>interests[t][0]).join(', ')||'Không chọn sở thích',
    r.weather?r.weather.excluded_ids.length+' điểm':'Chưa xét',
    String(r.stops.length),money(r.total_cost_vnd),duration(r.total_travel_minutes),
    r.return_time,String(r.solver.total_utility),r.stops.map(s=>s.name).join(' → '),
  ]
}
export function Comparison({prev,cur,catalog}:{prev:Result;cur:Result;catalog:Catalog}) {
  const before=compareData(prev,catalog),after=compareData(cur,catalog)
  return <table className="comparison">
    <thead><tr><th>Thông tin</th><th>Lần trước</th><th>Lần này</th></tr></thead>
    <tbody>{['Đi và về','Ngày','Khung giờ','Ngân sách vé','Mỗi điểm','Đi đường tối đa','Thời gian giải tối đa','Sở thích','Loại do mưa','Số điểm ghé','Tổng tiền vé','Đi đường','Về lúc','Điểm thưởng','Thứ tự ghé'].map((label,i)=>
      <tr key={i}><th>{label}</th><td>{before[i]}</td><td className={before[i]!==after[i]?'different':''}>{after[i]}</td></tr>)}</tbody>
  </table>
}

type ResultProps={result:Result;catalog:Catalog;previous?:Result;select:(place:Place)=>void;active?:Place;edit:()=>void;details:()=>void;compare:()=>void}
export function Itinerary({result:r,catalog,previous,edit,details,compare,select,active}:ResultProps){
  const origin=lookup(catalog,r.request.origin_id)
  const valid=r.status==='ok'
  return <div className="trip-form">
    <div className="panel-scroller">
      <div className="itinerary">
        <div className="section-top"><h1>{valid?'Lịch trình của bạn':'Kết quả lập lịch'}</h1>
          <button className="icon" title="Chi tiết bộ giải" aria-label="Chi tiết bộ giải" onClick={details}><Code2 size={20}/></button>
        </div>
        <div className="trip-date"><Calendar size={15}/>{formatDate(r.request.visit_date)}<span>·</span>{r.request.start} – {r.request.end}</div>
        <WeatherReport result={r} catalog={catalog} select={select}/>
        {!valid ? <div className="no-route">
          {r.status==='unknown'?<Hourglass size={34}/>:<CalendarClock size={34}/>}
          <h2>{r.status==='unknown'?`Chưa tìm được lịch trong ${r.request.time_limit_seconds} giây`:'Không có lịch phù hợp'}</h2>
          <p>{r.status==='unknown'?'Chọn “Chỉnh sửa chuyến đi”, tăng thời gian giải tối đa rồi thử lại.':'Bạn không thể ghé trọn vẹn một điểm rồi quay về đúng hạn. Thử kéo dài chuyến đi, giảm thời gian ghé mỗi nơi hoặc nới ngân sách vé.'}</p>
          <button className="secondary" onClick={details}>Xem kết quả bộ giải</button>
        </div>:<>
          <button className="solved" onClick={details}><CircleCheck size={17}/>{r.solver.optimal?'Đã chứng minh tối ưu':'Lịch hợp lệ · Chưa chứng minh tối ưu'}</button>
          <div className="stats">
            {([
              [MapPin,r.stops.length+' điểm','Tham quan'],[Coins,money(r.total_cost_vnd),'Tổng tiền vé'],
              [CarFront,duration(r.total_travel_minutes),'Đi đường'],[Clock3,r.return_time,'Quay về lúc'],
            ] as const).map(([Icon,value,label])=><div key={label}><span><Icon size={15}/>{label}</span><b>{value}</b></div>)}
          </div>
          <div className="budget-bar"><i style={{width:(r.request.budget_vnd?100*r.total_cost_vnd/r.request.budget_vnd:0)+'%'}}/></div>
          <div className="budget-spent"><span>Ngân sách còn lại</span><b>{money(r.request.budget_vnd-r.total_cost_vnd)}</b></div>
          <div className="time-breakdown">Tham quan {duration(visitTime(r))} · Chờ {duration(waitTime(r))} · {r.solver.total_utility} điểm thưởng</div>
          {previous&&<button className="secondary w-full" onClick={compare}><GitCompareArrows size={17}/>So sánh với lịch trước</button>}
          <div className="timeline-title"><h2>Chi tiết hành trình</h2><Route size={20}/></div>
          <div className="timeline">
            <button className="endpoint" onClick={()=>select(origin)}><i><Compass size={16}/></i><span><small>{r.request.start} · Xuất phát</small>{origin.name}</span></button>
            {r.stops.map((s,i)=>{
              const p=lookup(catalog,s.place_id)
              const match=p.tags.filter(t=>r.request.interests.includes(t)).map(t=>interests[t][0])
              const shared=s.ticket_group&&r.stops.slice(0,i).some(t=>t.ticket_group===s.ticket_group)
              return <div key={s.place_id} id={'stop-'+s.place_id}>
                <div className="leg"><CarFront size={15}/>{s.travel_minutes} phút di chuyển</div>
                <button className={'timeline-stop '+(active?.id===s.place_id?'selected':'')} onClick={()=>select(p)}>
                  <i>{i+1}</i>
                  <span className="stop-body">
                    <small>{s.start} – {s.end} · {duration(minutes(s.end)-minutes(s.start))}</small>
                    <b>{s.name}</b>
                    <Environment place={p}/>
                    {s.start!==s.arrival&&<span className="wait">Đến {s.arrival} · Chờ {minutes(s.start)-minutes(s.arrival)} phút</span>}
                    {s.access_mode==='fixed_start'&&<span className="wait">Suất diễn cố định</span>}
                    <span>{shared?'Đã dùng vé chung':s.ticket_vnd?money(s.ticket_vnd)+(s.ticket_group?' · Vé chung':''):'Miễn phí'} · +{s.reward} điểm</span>
                    {match.length>0&&<em>{match.join(' · ')}</em>}
                  </span>
                </button>
                <HourlyRain result={r} place={p} stop={s}/>
                <StopGuide place={p}/>
              </div>
            })}
            <div className="leg"><CarFront size={15}/>{r.return_travel_minutes} phút di chuyển</div>
            <button className="endpoint" onClick={()=>select(origin)}><i><Flag size={15}/></i><span><small>{r.return_time} · Quay về</small>{origin.name}</span></button>
          </div>
          <button className="secondary w-full" onClick={details}><ListChecks size={18}/>Chi tiết bộ giải và JSON</button>
        </>}
      </div>
    </div>
    <div className="form-foot"><button className="primary" onClick={edit}><Pencil size={18}/>Chỉnh sửa chuyến đi</button></div>
  </div>
}
