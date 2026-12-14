import { useState } from 'react'
import { ChartNoAxesCombined, Download } from 'lucide-react'

export type Profile = {
  filename: string
  preview: { headers: string[], rows: string[][] }
  rows: number
  columns_count: number
  truncated_to_rows: number | null
  numeric_columns: string[]
  duplicate_rows: number
  method: string
  columns: any[]
  top_correlations: any[]
}

const colors = ['#ffca54','#51daca','#9baaff','#ff8da1','#cda3ff','#7dd3fc','#bef264','#ffa977','#e879f9','#a3b5c8']
const number = (n: number) => n.toLocaleString('en-US',{maximumSignificantDigits:6})
export const initialView = { kind:'Line', metric:'', start:0, size:60, threshold:90 }
export type ChartView = typeof initialView

export function metrics(profile: Profile) {
  return profile.preview.headers.flatMap((name,i) => {
    if (!profile.numeric_columns.includes(name)) return []
    const points = profile.preview.rows.map(row => {
      const n = Number(row[i])
      return row[i]?.trim() && Number.isFinite(n) ? n : null
    })
    const values = points.filter((n): n is number => n !== null)
    if (!values.length) return []
    const mean = values.reduce((a,b)=>a+b,0)/values.length
    return [{name,points,values,min:Math.min(...values),max:Math.max(...values),mean,
      std: Math.sqrt(values.reduce((s,n)=>s+(n-mean)**2,0)/values.length)}]
  })
}

export async function snapshotChart() {
  const svg = document.querySelector<SVGSVGElement>('svg[data-dataset-plot]')
  if (!svg) throw new Error('Choose a valid chart before exporting.')
  const image = new Image()
  image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(new XMLSerializer().serializeToString(svg))
  await image.decode()
  const canvas = document.createElement('canvas')
  canvas.width = 1600
  canvas.height = 840
  canvas.getContext('2d')!.drawImage(image,0,0,1600,840)
  return canvas.toDataURL('image/png').split(',')[1]
}

export function DatasetChart({profile,view,change,report}:{
  profile:Profile,view:ChartView,change:(v:ChartView)=>void,report:()=>void
}) {
  const [hover,setHover] = useState<number|null>(null)
  const channels = metrics(profile)
  if (!channels.length) return <p role="status" className="p-4 text-sm text-amber-200">No numeric series available. Use a header row and at least two numeric readings per column.</p>
  const {kind,metric,start,size,threshold} = view
  const {headers,rows} = profile.preview
  const pie = kind==='Pie'
  const visible = rows.slice(start,start+(pie?10:size))
  const count = visible.length
  const labelIndex = headers.findIndex(h=>!profile.numeric_columns.includes(h))
  const labels = visible.map((row,i)=>row[labelIndex] || String(start+i+1))
  const selected = channels.find(c=>c.name===metric) ?? channels[0]
  const multi = !metric && kind==='Line' && channels.length>1
  const series = (multi?channels.slice(0,4):[selected]).map((c,k)=>({
    ...c,color:colors[k],points:c.points.slice(start,start+count)
  }))
  const vals = series[0].points.filter((v): v is number=>v!==null)
  const total = vals.reduce((a,b)=>a+b,0)
  const invalid = pie ? vals.some(v=>v<0)||total<=0 : !series.some(c=>c.points.some(n=>n!==null))
  const low = multi?0:Math.min(...vals,kind==='Line'?Infinity:0)
  const high = multi?100:Math.max(...vals,kind==='Line'?-Infinity:0)
  const span = high-low || 1
  const x = (i:number)=>85+(i+.5)*680/count
  const y = (n:number)=>327-(n-low)/span*222
  const percent = (n:number,c:typeof selected)=>(n-c.min)/(c.max-c.min||1)*100
  const update = (props:Partial<ChartView>)=>{setHover(null);change({...view,...props})}
  const control = 'rounded-lg border border-white/15 bg-[#171d25] px-2 py-2 text-xs text-white max-w-full'
  let arc = 0
  return <section className="min-w-0 rounded-2xl border border-white/10 bg-[#11161d] p-4 text-sm text-white" aria-label="Interactive dataset chart">
    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
      <h3 className="flex min-w-0 items-center gap-2 font-semibold"><ChartNoAxesCombined size={18} color={colors[0]}/><span className="truncate">{profile.filename}</span></h3>
      <button disabled={invalid} className="flex items-center gap-2 rounded-lg bg-amber-300 px-3 py-2 text-xs font-semibold text-black disabled:opacity-40" onClick={report}><Download size={14}/>Export chart report</button>
    </div>
    <div className="flex flex-wrap gap-2">
      {['Line','Bar','Area','Pie'].map(k=><button key={k} aria-pressed={kind===k} onClick={()=>update({kind:k})}
        className={control+' aria-pressed:border-amber-300 aria-pressed:text-amber-200'}>{k}</button>)}
      <select className={control} aria-label="Chart metric" value={multi?'':selected.name} onChange={e=>update({metric:e.target.value})}>
        {kind==='Line' && channels.length>1 && <option value="">Compare first {Math.min(4,channels.length)} · normalized</option>}
        {channels.map(c=><option key={c.name}>{c.name}</option>)}
      </select>
      {!pie && <select className={control} aria-label="Window size" value={size} onChange={e=>update({size:Number(e.target.value),start:0})}>
        {[10,30,60,120].map(n=><option key={n} value={n}>{n} rows</option>)}
      </select>}
    </div>
    {(profile.rows>rows.length || profile.columns_count>headers.length || profile.truncated_to_rows) &&
      <p className="mt-2 text-xs text-amber-200">Chart preview limited to first {rows.length} rows and {headers.length} columns. {profile.truncated_to_rows && 'Profile limited to first 200,000 rows.'}</p>}
    {invalid ? <p role="alert" className="py-6 text-amber-200">{pie?'Pie requires nonnegative amounts with a positive sum. Choose a different metric or chart.':'No measurements in this window.'}</p> :
    <div className="overflow-x-auto">
      <svg data-dataset-plot="" role="img" aria-label={kind+' chart of '+profile.filename} width="800" height="420" viewBox="0 0 800 420" className="h-auto w-full min-w-[540px]" fontFamily="Arial, sans-serif" fontSize="14" fill="#b6c4d4"
        onMouseLeave={()=>setHover(null)}>
        <rect width="800" height="420" fill="#11161d"/>
        <text x="24" y="32" fontSize="18" fontWeight="bold" fill="#fff">{profile.filename.slice(0,46)} · {kind}</text>
        <text x="24" y="58">Rows {start+1}–{start+count} · {headers[labelIndex] || 'Row'} · {multi?'% of each preview range':pie?'Share of visible total': 'Measured values'}</text>
        {series.map((c,i)=><text key={c.name} x={24+i*194} y="83" fill={c.color}>{c.name.slice(0,multi?22:80)}</text>)}
        {pie ? series[0].points.map((v,i)=>{
          if(v===null) return null
          const amount=v/total*100
          const offset=arc
          arc+=amount
          return <g key={i} onMouseEnter={()=>setHover(i)}>
            <circle cx="204" cy="240" r="100" fill="none" stroke={colors[i]} strokeWidth="60" pathLength="100" strokeDasharray={amount+' '+(100-amount)} strokeDashoffset={-offset} transform="rotate(-90 204 240)"/>
            <text x="385" y={115+i*27} fill={colors[i]}>{labels[i].slice(0,18)} · {number(v)} · {amount.toFixed(1)}%</text>
          </g>
        }) : <>
          {[0,1,2,3,4].map(i=><g key={i}>
            <line x1={85} x2={765} y1={327-i*55.5} y2={327-i*55.5} stroke="#303b47"/>
            <text x={76} y={332-i*55.5} textAnchor="end">{number(low+span*i/4)}</text>
          </g>)}
          {multi && <line x1="85" x2="765" y1={y(threshold)} y2={y(threshold)} stroke="#ff9393" strokeDasharray="6 6"/>}
          {series.map(c=>{
            const coords=c.points.map((v,i)=>v===null?null:[x(i),y(multi?percent(v,c):v)])
            const paths:number[][][]=[[]]
            coords.forEach(pt=>pt?paths[paths.length-1].push(pt):paths.push([]))
            return <g key={c.name} fill={c.color}>
              {kind!=='Bar' && paths.filter(group=>group.length).map((group,i)=><g key={i}>
                {kind==='Area' && <polygon points={[[group[0][0],y(0)],...group,[group[group.length-1][0],y(0)]].join(' ')} fillOpacity=".23"/>}
                <polyline points={group.join(' ')} stroke={c.color} strokeWidth="3" fill="none" strokeLinejoin="round"/>
              </g>)}
              {coords.map((pt,i)=>pt && (kind==='Bar'?<rect key={i} x={pt[0]-225/count} y={Math.min(pt[1],y(0))} width={450/count} height={Math.abs(pt[1]-y(0))} rx="2"/>:
                <circle key={i} cx={pt[0]} cy={pt[1]} r={count>40?2:4}/>))}
            </g>
          })}
          {labels.map((label,i)=><g key={i}>
            {i%Math.ceil(count/6)===0 && <text x={x(i)} y="355" textAnchor="middle">{label.slice(0,11)}</text>}
            <rect x={x(i)-340/count} y="100" width={680/count} height="245" fill="transparent" onMouseEnter={()=>setHover(i)} onClick={()=>setHover(i)}/>
          </g>)}
        </>}
        <text x="24" y="402">{pie?'Total '+number(total):multi?'Dashed line at '+threshold+'% of range':'Min '+number(Math.min(...vals))+'     Mean '+number(total/vals.length)+'     Max '+number(Math.max(...vals))} · Missing values omitted</text>
      </svg>
    </div>}
    <div className="flex flex-wrap gap-3 text-xs text-neutral-300" aria-live="polite">
      <strong>{labels[hover??count-1]}</strong>{series.map(c=><span key={c.name} style={{color:c.color}}>{c.name} · {c.points[hover??count-1]??'—'}</span>)}
    </div>
    <div className="mt-4 flex flex-wrap items-center gap-3 text-xs text-neutral-300">
      {rows.length>(pie?10:size) && <label>First row {start+1} <input aria-label="First row" type="range" min={0} max={rows.length-1} value={start} onChange={e=>update({start:Number(e.target.value)})}/></label>}
      {multi && <label>Peak line {threshold}% <input aria-label="Peak line" type="range" min="50" max="100" value={threshold} onChange={e=>update({threshold:Number(e.target.value)})}/></label>}
      <button className="ml-auto text-amber-200" onClick={()=>update(initialView)}>Reset view</button>
    </div>
  </section>
}
