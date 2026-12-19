import L from 'leaflet'

// Simplified visual landmarks only, never used for travel times or directions.
// The shore follows the project's coastal POIs and the river follows the bridge pins.
// This layer sits BELOW online tiles, so the map still has context if the connection drops.
function localSketch(map:L.Map) {
  const pane = map.createPane('sketch')
  pane.style.zIndex='150'
  pane.style.pointerEvents='none'
  const layers=L.layerGroup().addTo(map)
  const renderer=L.svg({pane:'sketch'}).addTo(layers)
  const shore:L.LatLngTuple[]=[
    [16.6,107.72],[16.35,107.97],[16.18,108.165],[16.154,108.125],
    [16.12,108.13],[16.099,108.15],[16.082,108.184],[16.081,108.198],
    [16.093,108.209],[16.096,108.222],[16.115,108.224],[16.12,108.238],
    [16.16,108.253],[16.146,108.3],[16.113,108.341],[16.1,108.31],
    [16.099,108.301],[16.106,108.293],[16.101,108.279],[16.098,108.271],
    [16.092,108.26],[16.085,108.249],[16.071,108.246],[16.0617,108.247],
    [16.052,108.249],[16.02,108.261],[15.996,108.274],[15.927,108.323],
    [15.914,108.341],[15.902,108.36],[15.778,108.431],[15.588,108.555],
    [15.548,108.588],[15.37,108.79],[15.15,108.98],[14.5,109.1],
    [14.5,112],[16.6,112],
  ]
  const shape=(points:L.LatLngTuple[],color:string)=>L.polygon(points,{
    renderer,stroke:false,interactive:false,fillColor:color,fillOpacity:1,
  }).addTo(layers)
  shape(shore,'#bce4f6')
  shape([[16.098,108.21],[16.082,108.218],[16.075,108.224],[16.066,108.225],
    [16.052,108.226],[16.042,108.22],[16.027,108.207],[16.022,108.19],
    [16.021,108.191],[16.025,108.21],[16.038,108.223],[16.037,108.24],
    [16.028,108.245],[16.04,108.242],[16.045,108.234],[16.053,108.232],
    [16.062,108.23],[16.076,108.228],[16.086,108.221],[16.099,108.219]],'#bce4f6')
  shape([[16.11,108.255],[16.14,108.256],[16.134,108.292],[16.115,108.325],
    [16.105,108.308],[16.109,108.29],[16.101,108.269]],'#bfdfc6')
  const labels:[number,number,string][]=[
    [16.065,108.202,'Hải Châu'],[16.085,108.239,'Sơn Trà'],[16.053,108.264,'Biển Mỹ Khê'],
    [16.039,108.195,'Đà Nẵng'],[16.107,108.175,'Vịnh Đà Nẵng'],[16.012,108.245,'Ngũ Hành Sơn'],
    [15.869,108.307,'Hội An'],[15.565,108.46,'Tam Kỳ'],[16.025,108.044,'Bà Nà'],
  ]
  labels.forEach(([lat,lng,name])=>L.marker([lat,lng],{
    pane:'sketch',interactive:false,keyboard:false,
    icon:L.divIcon({className:'sketch-label',html:name,iconSize:[120,20],iconAnchor:[60,10]}),
  }).addTo(layers))
  return layers
}

export function addBase(map:L.Map, setOffline:(value:boolean)=>void) {
  const sketch=localSketch(map)
  const base=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
    maxZoom:18, updateWhenIdle:true, keepBuffer:2, referrerPolicy: 'strict-origin-when-cross-origin',
  })
  let failed=false
  base.on('loading',()=>{failed=false})
  base.on('tileerror',()=>{failed=true; setOffline(true)})
  base.on('load',()=>setOffline(failed))
  base.addTo(map)
  const retry=()=>base.redraw()
  window.addEventListener('online',retry)
  return ()=>{window.removeEventListener('online',retry);base.off();base.remove();sketch.remove()}
}
