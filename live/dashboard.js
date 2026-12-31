import {Quaternion,Euler,Vector3} from './vendor/three.js';
import {board} from './board.js';
const $=id=>document.getElementById(id), colors=['#53e8cd','#ffac66','#9594ff'], rad=Math.PI/180;
let render;
try{render=board($('scene'))}catch(e){$('hint').textContent='3D 需要浏览器硬件加速，请启用 WebGL 后刷新';console.error(e)}
let replay=false,paused=false,online=false,history=[],last=0,cursor=0,meta={},sample=[],replayStart=0,offset=0,generation=0;
let q=new Quaternion(),display=new Quaternion(),zero=new Quaternion(),bias=[0,0,0],cal=[],calStart=null,calMessage='',auto=true;
const g=new Vector3(0,0,1),v=new Vector3(),pred=new Vector3(),err=new Vector3(),spin=new Vector3(),dq=new Quaternion(),inv=new Quaternion();
const fmt=(n,p)=>Math.abs(n)<.5*10**(-p)?(0).toFixed(p):n.toFixed(p);
function calibrate(){cal=[];calStart=null;auto=true;calMessage='请保持开发板静止 2 秒'}
function process(r){
 let dt=(r.t-last)/1000;last=r.t;history.push(r);
 if(r.status){cal=[];return}
 v.fromArray(r.accel_mg);let norm=v.length();if(!norm)return;v.normalize();
 if(dt>.3||history.length===1){
  q.setFromUnitVectors(v,g);zero.identity();dt=0;cal=[];calStart=null;
 }
 if(auto){
  if(calStart==null)calStart=r.t;
  let still=Math.abs(norm-1000)<160&&Math.hypot(...r.gyro_mdps)<5000;
  if(still)cal.push(r);else cal=[];
  if(cal.length>=35&&r.t-cal[0].t>=1850){
   const mean=k=>[0,1,2].map(i=>cal.reduce((a,b)=>a+b[k][i],0)/cal.length);
   const mg=mean('accel_mg'),md=mean('gyro_mdps');
   if(cal.every(a=>Math.hypot(...mg.map((x,i)=>a.accel_mg[i]-x))<55&&Math.hypot(...md.map((x,i)=>a.gyro_mdps[i]-x))<1500)){
    bias=md;q.setFromUnitVectors(new Vector3(...mg).normalize(),g);zero.copy(q).invert();auto=false;calMessage='校准完成';cal=[];
   }else cal=[];
  }
  if(auto&&r.t-calStart>6500){auto=false;calMessage='静止不足，请重新校准'}
 }
 spin.fromArray(r.gyro_mdps.map((x,i)=>(x-bias[i])*rad/1000));
 pred.copy(g).applyQuaternion(inv.copy(q).invert());
 err.crossVectors(v,pred);
 spin.addScaledVector(err,2.6*Math.max(0,1-Math.abs(norm-1040)/220));
 const rate=spin.length();
 if(rate>0&&dt>0)q.multiply(dq.setFromAxisAngle(spin.normalize(),rate*dt)).normalize();
}
function accept(rows){
 for(const r of rows)process(r);
 while(history.length&&last-history[0].t>60000)history.shift();
}
function reset(){
 generation++;history=[];cursor=0;last=0;online=false;offset=0;meta={};q.identity();zero.identity();bias=[0,0,0];calibrate();paused=false;display.identity();syncButtons()
}
function syncButtons(){
 $('pause').innerHTML=paused?'▶　继续':'<svg viewBox="0 0 20 20"><path d="M7 4v12M13 4v12" stroke-width="3"/></svg>暂停';
 $('live').classList.toggle('active',!replay);$('demo').classList.toggle('active',replay)
}
$('pause').onclick=()=>{paused=!paused;generation++;if(!paused){if(replay)replayStart=performance.now()-(last||0);else{cursor=0;history=[];last=0;calibrate()}}syncButtons()};
$('live').onclick=()=>{replay=false;reset()};
$('demo').onclick=async()=>{if(!sample.length)sample=await fetch('/sample.json').then(r=>r.json());replay=true;reset();auto=false;bias=[0,1,2].map(i=>sample.slice(600,840).reduce((sum,r)=>sum+r.gyro_mdps[i],0)/240);calMessage='历史实测';replayStart=performance.now()};
$('zero').onclick=calibrate;
$('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
document.addEventListener('keydown',e=>{if(e.code==='Space'&&e.target===document.body){e.preventDefault();$('pause').click()}});
$('csv').onclick=()=>{
 const lines=['elapsed_ms,seq,clock,status,attempts,address,ax_mg,ay_mg,az_mg,gx_mdps,gy_mdps,gz_mdps,temp_centi_c'];
 for(let r of history)lines.push([Math.round(r.t-history[0].t),r.seq,r.clock,r.status,r.attempts,r.address,...(r.accel_mg||['','','']),...(r.gyro_mdps||['','','']),r.temperature_centi_c].join(','));
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/csv'}));a.download='DriveBridge-'+(replay?'replay':'COM')+'-'+Date.now()+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
};
async function poll(){
 const gen=generation;
 try{
  let d=await fetch('/data?after='+cursor,{signal:AbortSignal.timeout(1500)}).then(r=>r.json());
  if(gen===generation&&!paused&&!replay){
   if(d.count<cursor){reset()}else{
    if(d.rows.length){if(cursor===0&&d.rows.length>8)d.rows=d.rows.slice(-8);accept(d.rows);cursor=d.count}
    meta=d;online=d.connected&&history.length>0&&d.now-last<800
   }
  }else if(replay||paused)cursor=d.count;
 }catch(e){if(!replay&&!paused){online=false;meta.error='本地服务未连接'}}
 setTimeout(poll,paused||replay?500:20)
}
const plots=[];
for(const [name,key,unit,range,digits] of [['三轴加速度','accel_mg','g',1.5,3],['三轴角速度','gyro_mdps','°/s',5,2]]){
 const el=$('plot').content.firstElementChild.cloneNode(true);document.querySelector('.plots').append(el);
 el.querySelector('h2 span').textContent=name;el.querySelector('small').textContent=unit;
 const c=el.querySelector('canvas'),ctx=c.getContext('2d'),legend=el.querySelector('.legend'),hidden=[false,false,false],spans=[];
 colors.forEach((color,i)=>{let btn=document.createElement('button');btn.style.setProperty('--axis',color);btn.innerHTML='<i></i>'+'XYZ'[i]+' <span>—</span>';btn.title='显示或隐藏此轴';btn.onclick=()=>{hidden[i]=!hidden[i];btn.classList.toggle('off',hidden[i])};spans.push(btn.querySelector('span'));legend.append(btn)});
 const sel=el.querySelector('select');
 plots.push((r,valid)=>{
  let w=c.clientWidth,h=c.clientHeight,p=Math.min(devicePixelRatio,2);if(!w||!h)return;
  if(c.width!==Math.round(w*p)||c.height!==Math.round(h*p)){c.width=Math.round(w*p);c.height=Math.round(h*p)}
  ctx.setTransform(p,0,0,p,0,0);ctx.clearRect(0,0,w,h);
  const duration=+sel.value*1000,rows=history.filter(x=>last-x.t<=duration);
  let peak=range;for(let a of rows)if(a[key])for(let i=0;i<3;i++)if(!hidden[i])peak=Math.max(peak,Math.abs(a[key][i])/1000);
  const max=[1.5,2,2.5,5,10,20,50,100,150,200,250,300].find(v=>v>=peak)||peak;
  const l=39,b=h-23,t=10,right=w-10,width=right-l;
  ctx.font='12px Consolas,monospace';ctx.textAlign='right';ctx.textBaseline='middle';
  function line(x,y,X,Y,style){ctx.strokeStyle=style;ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(X,Y);ctx.stroke()}
  for(let i=0;i<5;i++){let y=t+(b-t)*i/4;line(l,y,right,y,i===2?'#415568':'#243647');ctx.fillStyle='#94a9bc';ctx.fillText(String(max*(1-i/2)),l-7,y)}
  for(let i=0;i<=5;i++){let x=l+i*width/5;line(x,t,x,b,'#233444');ctx.fillStyle='#8096ab';ctx.textAlign='center';ctx.fillText(i===5?'0s':String((i-5)*duration/5000)+'s',x,h-7)}
  colors.forEach((color,i)=>{
   spans[i].textContent=valid?fmt(r[key][i]/1000,digits):'—';
   if(hidden[i])return;
   ctx.strokeStyle=ctx.fillStyle=color;ctx.lineWidth=1.85;ctx.lineJoin='round';ctx.beginPath();let started=false,prev=0,px,py;
   for(let a of rows){
    if(!a[key]){started=false;continue}
    const x=right-(last-a.t)*width/duration,y=(t+b)/2-(b-t)*a[key][i]/2000/max;
    if(!started||a.t-prev>200)ctx.moveTo(x,y);else ctx.lineTo(x,y);
    started=true;prev=a.t;px=x;py=y
   }
   ctx.stroke();if(started&&valid){ctx.beginPath();ctx.arc(px,py,3,0,2*Math.PI);ctx.fill()}
  })
 })
}
let updated=-100,frame=-100;
const target=new Quaternion(),angles=new Euler(0,0,0,'ZYX');
function tick(now){
 requestAnimationFrame(tick);
 if(replay&&!paused){
  if(offset>=sample.length&&now-replayStart>sample.at(-1).t+30){offset=0;replayStart=now;history=[];last=0}
  while(offset<sample.length&&sample[offset].t<=now-replayStart)accept([sample[offset++]]);
  online=true
 }
 const r=history.at(-1),valid=r&&online&&r.status===0;
 if(now-frame>=15){frame=now;target.copy(zero).multiply(q);if(!paused)display.slerp(target,.58);render?.(display.toArray(),valid)}
 if(now-updated<65)return;updated=now;
 const windowed=history.slice(-80),duration=last-windowed[0]?.t;
 $('temp').textContent=valid?fmt(r.temperature_centi_c/100,2):'—';
 $('hz').textContent=online&&duration>0?((windowed.length-1)*1000/duration).toFixed(1):'—';
 $('seq').textContent=online&&r?String(r.seq).padStart(5,'0'):'—';
 $('serial').textContent=replay?'历史记录 · 30 秒':(meta.port||'COM6')+' · 115200';
 $('signal').textContent=paused?'已暂停':replay?'回放中':!online?'等待连接':valid?'实时采集':'传感器异常';
 $('signal').style.color=valid&&!replay&&!paused?'var(--teal)':'#ffba75';
 $('zero').disabled=!valid||paused;$('csv').disabled=!history.length;
 $('clock').textContent=r?(r.clock==='hse168'?'HSE · 168 MHz':'HSI · 16 MHz'):'';
 $('lost').textContent=replay?'已录制 1200 帧':'丢帧 '+(meta.drop??'—')+' · 无效 '+(meta.invalid??'—');
 $('message').textContent=valid?'MPU6050 · 0x'+r.address.toString(16)+'　'+calMessage:online?'设备状态 '+(r?.status??'—'):meta.error||'等待串口数据';
 $('notice').textContent=paused?'画面已暂停':replay?'历史回放 · 非实时':!online?'等待开发板数据':!valid?'传感器异常':auto?'请静置约 2 秒，正在校准':'';
 $('notice').hidden=!$('notice').textContent;
 angles.setFromQuaternion(display,'ZYX');
 ['roll','pitch','yaw'].forEach((id,i)=>$(id).textContent=valid?fmt([angles.x,angles.y,angles.z][i]/rad,1):'—');
 plots.forEach(f=>f(r,valid))
}
reset();poll();requestAnimationFrame(tick);
if (new URLSearchParams(location.search).has('replay')) $('demo').click();
