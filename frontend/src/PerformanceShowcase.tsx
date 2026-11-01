import {useEffect,useRef,useState} from 'react';
import {Activity,Trophy,X} from 'lucide-react';

export type ScannerPerformance={
  rank:number;name:string;scans:number;quality:number;productivity:number;
  averageSeconds:number;dailyTarget:number;status:'Excellent'|'Strong'|'On Track';photo:number;
};

export const SCANNER_PERFORMANCE:ScannerPerformance[]=[
  {rank:1,name:'Sarah Johnson',scans:1284,quality:99.8,productivity:98,averageSeconds:42,dailyTarget:1200,status:'Excellent',photo:1},
  {rank:2,name:'Michael Brown',scans:1247,quality:99.6,productivity:96,averageSeconds:44,dailyTarget:1200,status:'Excellent',photo:2},
  {rank:3,name:'David Williams',scans:1198,quality:99.4,productivity:95,averageSeconds:45,dailyTarget:1200,status:'Excellent',photo:3},
  {rank:4,name:'Aisha Reed',scans:1162,quality:99.5,productivity:94,averageSeconds:46,dailyTarget:1200,status:'Strong',photo:4},
  {rank:5,name:'Ethan Cole',scans:1137,quality:99.3,productivity:93,averageSeconds:47,dailyTarget:1200,status:'Strong',photo:5},
  {rank:6,name:'Maria Santos',scans:1106,quality:99.3,productivity:92,averageSeconds:48,dailyTarget:1200,status:'Strong',photo:6},
  {rank:7,name:'John Smith',scans:1084,quality:99.2,productivity:91,averageSeconds:49,dailyTarget:1200,status:'On Track',photo:7},
  {rank:8,name:'Sofia Bennett',scans:1051,quality:99.1,productivity:89,averageSeconds:51,dailyTarget:1200,status:'On Track',photo:8},
  {rank:9,name:'Marcus Green',scans:1018,quality:98.9,productivity:87,averageSeconds:52,dailyTarget:1200,status:'On Track',photo:9},
  {rank:10,name:'Elena Brooks',scans:986,quality:98.8,productivity:85,averageSeconds:54,dailyTarget:1200,status:'On Track',photo:10},
];

const STARTS=[[.04,.08],[.55,.04],[.30,.28],[.70,.29],[.04,.46],[.48,.51],[.24,.66],[.72,.67],[.04,.81],[.55,.84]];

export function PerformanceShowcase(){
  const fieldRef=useRef<HTMLDivElement>(null),nodeRefs=useRef<(HTMLButtonElement|null)[]>([]);
  const [selected,setSelected]=useState<ScannerPerformance|null>(null);
  const current=SCANNER_PERFORMANCE.find(x=>x.name==='John Smith')!;

  useEffect(()=>{
    const field=fieldRef.current,nodes=nodeRefs.current;if(!field||nodes.some(x=>!x))return;
    const reduced=matchMedia('(prefers-reduced-motion: reduce)');if(reduced.matches)return;
    const bodies=nodes.map((node,index)=>({node:node!,x:0,y:0,vx:(index%2?1:-1)*(.055+(index%3)*.009),vy:(index%3?1:-1)*(.04+(index%4)*.006),w:node!.offsetWidth,h:node!.offsetHeight}));
    const place=()=>{const box=field.getBoundingClientRect();bodies.forEach((body,index)=>{body.w=body.node.offsetWidth;body.h=body.node.offsetHeight;body.x=Math.max(0,Math.min(box.width-body.w-8,STARTS[index][0]*box.width));body.y=Math.max(0,Math.min(box.height-body.h-8,STARTS[index][1]*box.height))})};
    place();let frame=0,last=performance.now(),active=!document.hidden;
    const visibility=()=>{active=!document.hidden;last=performance.now()};document.addEventListener('visibilitychange',visibility);
    const resize=new ResizeObserver(place);resize.observe(field);
    const tick=(now:number)=>{const dt=Math.min(24,now-last);last=now;if(active){const box=field.getBoundingClientRect();bodies.forEach(body=>body.node.classList.remove('nearNode'));for(const body of bodies){body.x+=body.vx*dt;body.y+=body.vy*dt;if(body.x<=8||body.x+body.w>=box.width-8){body.vx*=-1;body.x=Math.max(8,Math.min(body.x,box.width-body.w-8))}if(body.y<=8||body.y+body.h>=box.height-8){body.vy*=-1;body.y=Math.max(8,Math.min(body.y,box.height-body.h-8))}}
      for(let i=0;i<bodies.length;i++)for(let j=i+1;j<bodies.length;j++){const a=bodies[i],b=bodies[j],dx=a.x+a.w/2-(b.x+b.w/2),dy=a.y+a.h/2-(b.y+b.h/2),overlapX=(a.w+b.w)/2+8-Math.abs(dx),overlapY=(a.h+b.h)/2+8-Math.abs(dy);if(overlapX>0&&overlapY>0){const push=.012;if(overlapX<overlapY){a.vx+=Math.sign(dx||1)*push;b.vx-=Math.sign(dx||1)*push}else{a.vy+=Math.sign(dy||1)*push;b.vy-=Math.sign(dy||1)*push}a.node.classList.add('nearNode');b.node.classList.add('nearNode')}}
      bodies.forEach((body,index)=>{body.vx=Math.max(-.1,Math.min(.1,body.vx));body.vy=Math.max(-.085,Math.min(.085,body.vy));body.node.style.transform=`translate3d(${body.x}px,${body.y}px,0) rotate(${Math.sin(now/3000+index)*.7}deg)`})}frame=requestAnimationFrame(tick)};
    frame=requestAnimationFrame(tick);return()=>{cancelAnimationFrame(frame);resize.disconnect();document.removeEventListener('visibilitychange',visibility)};
  },[]);

  useEffect(()=>{if(!selected)return;const onKey=(e:KeyboardEvent)=>{if(e.key==='Escape')setSelected(null)};document.addEventListener('keydown',onKey);return()=>document.removeEventListener('keydown',onKey)},[selected]);

  return <section className="loginStory performanceStory">
    <header className="performanceBrand"><img src="/assets/adecco-logo.png" alt="Adecco"/><div><b>STATION<em>ASSIST</em></b><small>EMPLOYEE PERFORMANCE</small></div></header>
    <div className="performanceTitle"><div><span className="kicker">TODAY'S TOP SCANNERS</span><h1>Who is performing best today?</h1><p>Performance <i/> Quality <i/> Productivity</p></div><span className="performanceLive"><i/>LIVE PERFORMANCE<small>Demo · live-ready UI</small></span></div>
    <p className="demoDataNote">Demo data — sample names and scores, not live employee records.</p>
    <div className="performanceUniverse" ref={fieldRef} aria-label="Top scanner performance visualization">
      <div className="dataOrbit orbitOne"/><div className="dataOrbit orbitTwo"/><div className="dataPulse pulseOne"/><div className="dataPulse pulseTwo"/>
      {SCANNER_PERFORMANCE.map((scanner,index)=><button type="button" ref={node=>{nodeRefs.current[index]=node}} onClick={()=>setSelected(scanner)} className={`performanceNode nodeRank${scanner.rank} ${scanner.name==='John Smith'?'currentNode':''}`} key={scanner.name} aria-label={`View ${scanner.name}, rank ${scanner.rank}`}><span className="nodeRank">#{scanner.rank}</span><span className={`scannerPhoto photo${scanner.photo}`}/><span className="nodeIdentity"><b>{scanner.name}</b><small>{scanner.status}</small></span><span className="nodeMetric"><b>{scanner.scans.toLocaleString()}</b><small>SCANS</small></span><span className="nodeMetric"><b>{scanner.quality}%</b><small>QUALITY</small></span>{scanner.rank<=3&&<Trophy/>}</button>)}
    </div>
    <p className="yourPerformanceNote">Demo example — this bar shows {current.name} (rank #{current.rank}). Sign in to see your own performance.</p>
    <button type="button" className="yourPerformance" aria-label={`Demo example: ${current.name}, rank ${current.rank} — view performance details`} onClick={()=>setSelected(current)}><span><Activity/><small>YOUR PERFORMANCE</small></span><b>Rank #{current.rank}</b><strong>{current.scans.toLocaleString()} <small>SCANS TODAY</small></strong><strong>{current.quality}% <small>QUALITY</small></strong><strong>{current.productivity}% <small>PRODUCTIVITY</small></strong><strong>6 days <small>STREAK</small></strong></button>
    <footer className="performanceFoot"><i/>Performance updating in demo mode · architecture ready for approved live data<span className="performanceFootInfo">Demo only — sample data, not live employee records. For help, ask your shift lead.</span></footer>
    {selected&&<div className="performanceModal" role="dialog" aria-modal="true" aria-label={`${selected.name} performance details`}><div className="modalBackdrop" onClick={()=>setSelected(null)}/><article><button className="closePerformance" onClick={()=>setSelected(null)} aria-label="Close"><X/></button><div className="modalPerson"><span className={`scannerPhoto photo${selected.photo}`}/><div><small>EMPLOYEE PERFORMANCE</small><h2>{selected.name}</h2><p>Rank #{selected.rank} · {selected.status}</p></div></div><div className="modalMetrics"><Metric label="Scans today" value={selected.scans.toLocaleString()}/><Metric label="Quality" value={`${selected.quality}%`}/><Metric label="Productivity" value={`${selected.productivity}%`}/><Metric label="Avg. processing" value={`${selected.averageSeconds} sec`}/><Metric label="Daily target" value={selected.dailyTarget.toLocaleString()}/><Metric label="Target completion" value={`${Math.round(selected.scans/selected.dailyTarget*100)}%`}/></div><span className={`performanceStatus ${selected.status.replace(' ','').toLowerCase()}`}>{selected.status.toUpperCase()}</span></article></div>}
  </section>
}

function Metric({label,value}:{label:string;value:string}){return <div><small>{label}</small><b>{value}</b></div>}
