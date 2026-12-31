import * as T from './vendor/three.js';
export function board(host){
 const scene=new T.Scene(),cam=new T.OrthographicCamera(-5,5,4,-4,.1,80);
 const renderer=new T.WebGLRenderer({alpha:true,antialias:true});
 renderer.setPixelRatio(Math.min(2,devicePixelRatio));host.append(renderer.domElement);
 const rig=new T.Group();scene.add(rig);cam.up.set(0,0,1);
 let az=.43,elev=.86,drag;
 function view(){cam.position.set(12*Math.sin(az)*Math.cos(elev),-12*Math.cos(az)*Math.cos(elev),12*Math.sin(elev));cam.lookAt(0,0,-.2)}
 view();
 const reset=()=>{az=.43;elev=.86;view()};
 document.getElementById('reset').onclick=reset;
 const el=renderer.domElement;
 el.ondblclick=reset;
 el.onpointerdown=e=>{drag=[e.clientX,e.clientY];el.setPointerCapture(e.pointerId)};
 el.onpointermove=e=>{if(!drag)return;az-=(e.clientX-drag[0])*.008;elev=Math.min(1.54,Math.max(-1.48,elev+(e.clientY-drag[1])*.008));drag=[e.clientX,e.clientY];view()};
 el.onlostpointercapture=()=>drag=null;
 new ResizeObserver(()=>{let w=host.clientWidth,h=host.clientHeight;if(!w||!h)return;let v=Math.max(3.45,4.65*h/w);cam.top=v;cam.bottom=-v;cam.left=-v*w/h;cam.right=-cam.left;cam.updateProjectionMatrix();renderer.setSize(w,h,false)}).observe(host);
 scene.add(new T.HemisphereLight(0xe9faff,0x557aa9,1.85));
 for(const [x,y,z,col,pow] of [[-3,-5,8,0xffffff,2.3],[4,5,4,0x70e8ff,2.4],[0,1,-6,0x98acff,1.4]]){
 const l=new T.DirectionalLight(col,pow);l.position.set(x,y,z);scene.add(l)}
 const grid=new T.GridHelper(22,44,0x385f73,0x284657);grid.rotation.x=Math.PI/2;grid.position.z=-.67;grid.material.transparent=true;grid.material.opacity=.42;scene.add(grid);
 const ring=(r,c,o)=>{let m=new T.Mesh(new T.RingGeometry(r,r+.012,160),new T.MeshBasicMaterial({color:c,transparent:true,opacity:o,side:T.DoubleSide}));m.position.z=-.66;scene.add(m)};
 ring(3.3,0x4fcac8,.57);ring(3.58,0x6494ba,.38);
 let marks=[];for(let i=0;i<120;i++){let a=i*Math.PI/60;for(let r of [3.34,i%10?3.39:3.52])marks.push(r*Math.cos(a),r*Math.sin(a),-.655)}
 const ticks=new T.BufferGeometry();ticks.setAttribute('position',new T.Float32BufferAttribute(marks,3));scene.add(new T.LineSegments(ticks,new T.LineBasicMaterial({color:0x598ba4,transparent:true,opacity:.64})));
 const silver=0xc0ced8,black=0x121923,chip=0x26303c,gold=0xeab872,blue=0x1473be,pcb=0x172737;
 let boxes=[],rounds=[];
 function box(x,y,z,w,h,d,c){boxes.push([x,y,z,w,h,d,c])}
 function disk(x,y,z,r,h,c){rounds.push([x,y,z,r,r,h,c])}
 function batch(items,geometry){
 const mesh=new T.InstancedMesh(geometry,new T.MeshStandardMaterial({roughness:.59,metalness:.24}),items.length);
 items.forEach(([x,y,z,w,h,d,c],i)=>{mesh.setMatrixAt(i,new T.Matrix4().makeScale(w,h,d).setPosition(x,y,z));mesh.setColorAt(i,new T.Color(c))});rig.add(mesh)}
 function text(s,x,y,z,w,color='#eaf5ff'){
 const c=document.createElement('canvas');c.width=512;c.height=72;let ct=c.getContext('2d');ct.fillStyle=color;ct.font='bold 54px Arial';ct.textAlign='center';ct.fillText(s,256,55,500);
 const texture=new T.CanvasTexture(c);texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=4;
 const m=new T.Mesh(new T.PlaneGeometry(w,w*72/512),new T.MeshBasicMaterial({map:texture,transparent:true,depthWrite:false}));m.position.set(x,y,z);rig.add(m)}
 box(0,0,0,5.68,4,.105,pcb);box(0,0,-.055,5.66,3.98,.012,0x338c92);
 for(let s of [-1,1]){
 for(let t of [-1,1]){let x=s*2.68,y=t*1.84;disk(x,y,.06,.112,.022,gold);disk(x,y,.08,.065,.026,black);disk(x,y,-.13,.095,.15,silver)}
 for(let j=0;j<3;j++){let x=s*(1.07+j*.135);box(x,-.04,.14,.129,2.45,.17,j===1?blue:black);
 for(let i=0;i<20;i++){let y=-1.19+i*.121;box(x,y,.232,.061,.065,.016,j===1?black:silver);box(x,y,-.118,.037,.037,.13,gold)}}
 for(let k=0;k<18;k++){let y=1.18-k*.14;box(s*.81,y,.063,.38,.009,.01,0x456171);box(s*1.51,y,.063,.2,.013,.01,0x4b6877)}
 }
 box(0,-.45,.12,1.87,3.02,.12,0x465462);box(0,-.45,.197,1.82,2.98,.05,black);
 for(let x of [-.76,.76]){disk(x,.9,.23,.079,.04,gold);disk(x,.9,.26,.05,.02,silver)}
 function ic(x,y,z,w,h,n){box(x,y,z,w,h,.106,chip);
 for(let side of [-1,1])for(let i=0;i<n;i++){
 const f=(i+.5)/n-.5;box(x+side*(w/2+.04),y+h*f,z-.027,.085,h/n*.52,.045,silver);box(x+w*f,y+side*(h/2+.04),z-.027,w/n*.52,.085,.045,silver)}
 disk(x-w*.37,y+h*.37,z+.055,.018,.008,0xa1b6ca)}
 ic(0,.23,.29,.74,.74,25);ic(0,-.89,.29,.48,.53,12);text('STM32',0,.23,.348,.56);text('STM32F407ZGT6',0,-1.5,.24,1.34);text('DriveBridge',2.06,-.94,.081,1.1,'#72f0d6');
 for(let i=0;i<21;i++)box(-.69+i*.069,-1.79,.27,.045,.15,.1,silver);
 for(let y of [1.28,.03]){box(-2.68,y,.22,.53,.91,.31,black);box(-2.96,y,.24,.24,.72,.28,silver);box(-3.09,y,.24,.03,.62,.18,black)}
 box(-2.1,1.8,.18,.65,.25,.25,blue);for(let i=0;i<3;i++)disk(-2.32+.215*i,1.8,.31,.061,.03,silver);
 for(let x of [-2.16,-1.77]){box(x,.77,.145,.16,.48,.17,blue);box(x,1.09,.155,.16,.12,.17,black)}
 box(.21,1.77,.21,1.23,.39,.29,black);
 for(let i=0;i<10;i++)for(let t of [1.69,1.85])box(-.31+.115*i,t,.37,.05,.05,.12,gold);
 for(let [x,y,w,h,d] of [[-0.58,1.87,.39,.39,.21],[1.38,1.76,.56,.72,.47],[2.68,-.42,.47,.39,.28],[1.8,-1.8,.42,.49,.2],[-2.78,-.93,.41,.37,.2],[2.84,-1.12,.22,.22,.13]]){
 box(x,y,.06+d/2,w,h,d,silver);box(x,y,.07+d,w*.64,h*.44,.009,0x97a6b3)}
 for(let i=0;i<2;i++)box(1.97+i*.33,1.78,.2,.29,.58,.31,i?0x8ed4ac:0xe48b9b);
 disk(1.89,.16,.14,.3,.17,0x855249);disk(1.89,.16,.24,.243,.04,gold);box(1.89,.16,.27,.15,.56,.025,silver);
 for(let [x,y] of [[-1.96,-.47],[-1.65,1.46],[1.04,1.24],[2.17,.86],[-2.24,-1.2],[2.32,-1.53]])ic(x,y,.13,.25,.32,5);
 for(let i=0;i<3;i++){let x=-2.05+i*.4;box(x,-1.78,.12,.245,.24,.1,silver);disk(x,-1.78,.205,.081,.087,black)}
 for(let [x,y] of [[-1.74,-1.26],[-2.28,-1.42],[1.75,.75],[2.43,1.35],[2.54,.92],[2.51,1.69]]){disk(x,y,.17,.115,.23,black);disk(x,y,.29,.109,.023,silver)}
 for(let i=0;i<16;i++){let y=-1.1+i*.14;for(let x of [-1.52,1.51,-2.35,2.55]){box(x,y,.09,.12,.047,.04,0xbd956c);box(x-.057,y,.091,.025,.05,.045,silver);box(x+.057,y,.091,.025,.05,.045,silver)}}
 for(let i=0;i<4;i++){box(.95+i*.12,1.62,.1,.065,.14,.05,i===0?0x00ffbc:0x53737e)}
 batch(boxes,new T.BoxGeometry());batch(rounds,new T.CylinderGeometry(1,1,1,24).rotateX(Math.PI/2));
 const led=new T.Mesh(new T.SphereGeometry(.049),new T.MeshBasicMaterial({color:0x52ffbc}));led.position.set(.95,1.62,.146);rig.add(led);
 return (q,online)=>{rig.quaternion.fromArray(q);led.visible=online;renderer.render(scene,cam)}
}
