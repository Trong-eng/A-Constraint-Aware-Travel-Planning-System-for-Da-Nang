import { Building2, ChevronDown, CloudRain, MapPin, Trees, Umbrella } from 'lucide-react'
import { type Catalog, type Place, type Result, type Stop, type Weather, formatDate, lookup, minutes } from './model'

const environmentLabels = {
  indoor: 'Trong nhà',
  outdoor: 'Ngoài trời',
  mixed: 'Kết hợp',
}

export function Environment({place}:{place:Place}) {
  if (!place.environment) return null
  const Icon = place.environment === 'indoor' ? Building2 : place.environment === 'mixed' ? Umbrella : Trees
  return <span className="environment"><Icon size={14}/>{environmentLabels[place.environment]}</span>
}

export function WeatherRule({catalog,date}:{catalog:Catalog;date:string}) {
  const past = Boolean(date) && date < catalog.today
  return <div className="weather-rule">
    <Umbrella size={18}/>
    <div>
      <strong>Tránh mưa theo giờ</strong>
      <p>Chỉ ghé điểm ngoài trời hoặc kết hợp khi xác suất mưa từng giờ trong suốt lượt ghé không quá 50%.</p>
      <small>{past&&'Dùng dự báo lưu trữ · '}Dự báo đến {formatDate(catalog.max_date)}</small>
    </div>
  </div>
}

function WeatherSource({weather}:{weather:Weather}) {
  const [day, time] = weather.fetched_at.split('T')
  return <div className="weather-source">
    <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">{weather.provider}</a>
    <time dateTime={weather.fetched_at}>Lấy lúc {time.slice(0,5)} · {formatDate(day)}</time>
  </div>
}

type WeatherReportProps = {result:Result; catalog:Catalog; select:(p:Place)=>void}
export function WeatherReport({result,catalog,select}:WeatherReportProps) {
  const w=result.weather
  if (!w) return <p className="weather-legacy">Lịch đã lưu này chưa xét thời tiết. Hãy lập lại để kiểm tra mưa.</p>
  const excluded=new Set(w.excluded_ids)
  const partial=w.affected_ids.filter(id=>!excluded.has(id))
  return <section className="weather-report">
    <details>
      <summary>
        <CloudRain size={19}/>
        <span><strong>Xác suất mưa theo giờ</strong>
          <span>{w.historical?'Dự báo lưu trữ · ':''}{w.affected_ids.length
            ? `${partial.length} điểm bị giới hạn giờ · ${excluded.size} điểm bị loại`
            : 'Không có điểm nào bị giới hạn giờ do mưa'}</span>
        </span>
        <ChevronDown size={16}/>
      </summary>
      <p>Có {w.time_eligible_count} điểm đủ giờ ghé trước khi xét mưa. Sau khi bỏ các khung trên {w.threshold}% ở điểm ngoài trời và kết hợp, còn {result.candidate_count} điểm để bộ giải lựa chọn. Mưa không giới hạn điểm trong nhà.</p>
      {w.affected_ids.length>0&&<div className="weather-places">
        {[...excluded,...partial].map(id=>{
          const place=lookup(catalog,id)
          return <button key={id} type="button" onClick={()=>select(place)}>
            <MapPin size={14}/><span>{place.name}</span><small>{excluded.has(id)?'Hết giờ phù hợp':'Hạn chế giờ'}</small>
          </button>
        })}
      </div>}
    </details>
    <WeatherSource weather={w}/>
  </section>
}

// The API gives the probability for each [hour, hour + 1) in local Vietnamese time.
const clock = (value:number) => String(Math.floor(value/60)).padStart(2,'0')+':'+String(value%60).padStart(2,'0')

export function HourlyRain({result,place,stop,onMap=false}:{result:Result;place:Place;stop?:Stop;onMap?:boolean}) {
  const w=result.weather
  const hours=w?.hourly_by_id[place.id]
  if (!w || !hours || !place.environment) return null
  const start=minutes(stop?.start??result.request.start)
  const end=minutes(stop?.end??result.request.end)
  const first=Math.floor(start/60)
  const readings=hours.slice(first,Math.ceil(end/60))
  const indoor=place.environment==='indoor'
  const excluded=w.excluded_ids.includes(place.id)
  const restricted=w.affected_ids.includes(place.id)
  const peak=stop?.rain_probability??Math.max(...readings)
  return <details className="rain-hours" open={onMap&&excluded}>
    <summary aria-label={`Xác suất mưa theo giờ tại ${place.name}, cao nhất ${peak}%`}>
      <CloudRain size={15}/>Xác suất mưa · Cao nhất {peak}%<ChevronDown size={15}/>
    </summary>
    <div>
      {onMap&&excluded&&<p className="rain-blocked">Không còn khung giờ nào đủ để ghé trọn lượt sau khi tránh mưa.</p>}
      <p>{stop?'Trong thời gian ghé':'Trong khung giờ chuyến đi'} · {formatDate(result.request.visit_date)}</p>
      <ul>{readings.map((probability,i)=>{
        const from=(first+i)*60
        const blocked=!indoor&&probability>w.threshold
        return <li className={blocked?'rain-blocked':''} key={from}>
          <time>{clock(Math.max(start,from))} – {clock(Math.min(end,from+60))}</time>
          <span className="rain-bar"><i style={{width:probability+'%'}}/></span>
          <strong>{probability}%</strong>
        </li>
      })}</ul>
      <p>{indoor?'Trong nhà nên không bị giới hạn bởi mưa.':restricted?
        'Các giờ có xác suất mưa trên 50% đã bị loại khi xếp lịch.':
        'Chỉ ghé khi xác suất mưa từng giờ không quá 50%.'}</p>
      {onMap&&<WeatherSource weather={w}/>}
    </div>
  </details>
}
