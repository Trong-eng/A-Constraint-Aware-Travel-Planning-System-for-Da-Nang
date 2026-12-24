import {
  Landmark, Waves, Trees, Church, History, Utensils, ShoppingBag, Drama,
  FerrisWheel, Moon, HeartPulse, Footprints, Building2, Users, type LucideIcon,
} from 'lucide-react'

export type EnvironmentType = 'indoor' | 'outdoor' | 'mixed'
export type Weather = {
  provider: 'Open-Meteo'; fetched_at: string; threshold: 50; timezone: 'Asia/Ho_Chi_Minh'; historical: boolean
  original_count: number; time_eligible_count: number; affected_ids: string[]; excluded_ids: string[]; hourly_by_id: Record<string, number[]>
}
export type Place = {
  environment?: EnvironmentType
  id: string; name: string; origin_only: boolean; lat: number; lng: number; tags: string[]; area: string
  guide?: { description: string; url: string }
  ticket_vnd: number; windows: string[][]; access_mode: string; ticket_group: string | null
}
export type Catalog = {
  places: Place[]; visit_date: string; tags: Record<string, string>
  today: string; default_date: string; min_date: string; max_date: string
}
export type Trip = {
  origin_id: string; visit_date: string; start: string; end: string; budget_vnd: number
  visit_minutes: number; max_travel_minutes?: number; interests: string[]; time_limit_seconds: number
}
export type Stop = {
  environment?: EnvironmentType; rain_probability?: number
  place_id: string; name: string; arrival: string; start: string; end: string
  travel_minutes: number; ticket_vnd: number; reward: number
  access_mode: string; ticket_group: string | null
}
export type Result = {
  weather?: Weather
  request: Trip; candidate_count: number; status: 'ok' | 'unknown' | 'no_feasible_plan'
  reason?: string; stops: Stop[]; return_time: string; total_cost_vnd: number
  return_travel_minutes: number; total_travel_minutes: number
  validation: { valid: boolean | null; errors: string[] }
  solver: {
    name: string; status: string; optimal: boolean; objective_value: number | null
    total_utility: number | null; best_objective_bound: number | null
    gap_percent: number | null; wall_time_seconds: number; utility_weight: number
  }
}
export const interests: Record<string, [string, LucideIcon]> = {
  culture: ['Văn hóa', Landmark], nature: ['Thiên nhiên', Trees], beach: ['Biển', Waves],
  food: ['Ẩm thực', Utensils], history: ['Lịch sử', History], entertainment: ['Giải trí', FerrisWheel],
  shopping: ['Mua sắm', ShoppingBag], art: ['Nghệ thuật', Drama], outdoors: ['Ngoài trời', Footprints],
  architecture: ['Kiến trúc', Building2], family: ['Gia đình', Users], spirituality: ['Tâm linh', Church],
  nightlife: ['Về đêm', Moon], wellness: ['Nghỉ dưỡng', HeartPulse],
}
export const presets = [
  { name: 'Cả ngày thong thả', start: '08:00', end: '18:00', budget_vnd: 700000, visit_minutes: 30, max_travel_minutes: undefined, interests: [] },
  { name: 'Tiết kiệm chi phí', start: '08:00', end: '17:00', budget_vnd: 50000, visit_minutes: 45, max_travel_minutes: 60, interests: ['food','culture'] },
  { name: 'Hai giờ buổi sáng', start: '08:00', end: '10:00', budget_vnd: 100000, visit_minutes: 45, max_travel_minutes: 30, interests: [] },
  { name: 'Khám phá văn hóa', start: '08:00', end: '17:00', budget_vnd: 300000, visit_minutes: 45, max_travel_minutes: 90, interests: ['culture','history'] },
  { name: 'Chiều tối ven biển', start: '14:00', end: '20:00', budget_vnd: 150000, visit_minutes: 60, max_travel_minutes: 90, interests: ['nature','beach'] },
]
export const DEFAULT_TIME_LIMIT_SECONDS = 10
export const validTimeLimit = (seconds: number) => Number.isSafeInteger(seconds) && seconds > 1
export const defaults = (catalog: Catalog): Trip => ({
  origin_id: (catalog.places.find(p => p.origin_only) ?? catalog.places[0]).id,
  visit_date: catalog.default_date, start: '08:00', end: '17:00', budget_vnd: 500000,
  visit_minutes: 45, max_travel_minutes: 90, interests: ['culture', 'nature'],
  time_limit_seconds: DEFAULT_TIME_LIMIT_SECONDS,
})
export const money = (value: number) => value.toLocaleString('vi-VN') + ' đ'
export const formatDate = (value: string) => value.split('-').reverse().join('/')
export const normalize = (value: string) => value.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replaceAll('đ','d').trim()
export const minutes = (hhmm: string) => Number(hhmm.slice(0,2))*60 + Number(hhmm.slice(3))
export const visitTime = (plan: Result) => plan.stops.reduce((n,s) => n + minutes(s.end) - minutes(s.start), 0)
export const waitTime = (plan: Result) => plan.stops.reduce((n,s) => n + minutes(s.start) - minutes(s.arrival), 0)
export const duration = (n: number) => n < 60 ? n + ' phút' : Math.floor(n/60) + ' giờ' + (n%60 ? ' ' + n%60 + ' phút' : '')
export const lookup = (c: Catalog, id: string) => c.places.find(p => p.id === id)!
export const searchPlaces = (c: Catalog, q: string) => {
  const key = normalize(q)
  return c.places.filter(p => normalize(p.name + ' ' + p.area).includes(key))
    .sort((a,b) => Number(normalize(b.name).startsWith(key)) - Number(normalize(a.name).startsWith(key))
      || Number(b.origin_only) - Number(a.origin_only) || a.name.localeCompare(b.name,'vi'))
}

export async function loadJson<T>(path: string, body?: Trip): Promise<T> {
  // Allow time for weather and network requests in addition to CP-SAT's search.
  const timeoutMs = 45_000 + (body?.time_limit_seconds ?? 0) * 1000
  const res = await fetch(path, {
    ...(body ? {method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body)} : {}),
    // Larger delays can overflow a signed 32-bit browser timer and fire immediately.
    signal: timeoutMs <= 2_147_483_647 ? AbortSignal.timeout(timeoutMs) : undefined,
  })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'Không nhận được kết quả từ máy chủ. Hãy thử lại.')
  }
  return res.json()
}
