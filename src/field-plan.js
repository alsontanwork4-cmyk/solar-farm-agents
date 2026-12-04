import {bounds,blockX,rowZ,stringForCol,markers} from './geometry.js';

// An interactive projected site plan for machines with WebGL disabled.
export function mountPlan(onPick){
  const canvas=document.getElementById('fallback'),g=canvas.getContext('2d'),tags=document.getElementById('markers');
  let yaw=-.31,scale=1,cx=0,cz=-6,w,h,s,tiles=[],down,manual=false;
  function point(x,y,z){const dx=x-cx,dz=z-cz,a=Math.cos(yaw),b=Math.sin(yaw);
    const unit=Math.min(w/134,h/82)*scale;return [w/2+(dx*a-dz*b)*unit,h*.51+((dx*b+dz*a)*.64-y*.76)*unit];}
  function path(points,color,stroke){
    const p=points.map(v=>point(...v));g.beginPath();g.moveTo(...p[0]);for(const pt of p.slice(1))g.lineTo(...pt);
    g.closePath();if(color){g.fillStyle=color;g.fill();}if(stroke){g.strokeStyle=stroke;g.lineWidth=.8;g.stroke();}return p;
  }
  function quad(x,z,ww,dd,y,col,edge){return path([[x,y,z],[x+ww,y,z],[x+ww,y,z+dd],[x,y,z+dd]],col,edge);}
  function box(x,z,ww,dd,hh,roof,wall){quad(x,z,ww,dd,0,wall);
    for(const [u,v,du,dv] of [[x,z,ww,0],[x+ww,z,0,dd],[x,z+dd,ww,0],[x,z,0,dd]])path([[u,0,v],[u+du,0,v+dv],[u+du,hh,v+dv],[u,hh,v]],wall);
    quad(x,z,ww,dd,hh,roof);}
  function paint(){
    if(!s)return;
    const r=canvas.getBoundingClientRect();w=r.width;h=r.height;if(!w||!h)return;
    const d=Math.min(devicePixelRatio,1.6);canvas.width=w*d;canvas.height=h*d;g.setTransform(d,0,0,d,0,0);
    g.fillStyle='#d8dfc7';g.fillRect(0,0,w,h);
    for(let i=-200;i<200;i+=9)quad(i,-150,4,300,0,'#d2dcc3');
    quad(-79,-52,158,96,0,'#aab998','#818f76');quad(-78,-51,156,94,.12,'#bac6a6');
    quad(-76,9,152,6,.15,'#c7b497');quad(-3,-49,6,61,.15,'#c7b497');quad(-58,18,117,14,.16,'#b1b69e');
    for(let n=1;n<=12;n++){quad(blockX(n)+1,rowZ(n)+.8,35,4,.01,'#8c9e85');}
    tiles=[];const objects=[];
    for(let n=1;n<=12;n++)for(let c=0;c<34;c++)for(let ch=0;ch<2;ch++){
      const x=blockX(n)+c*1.02,z=rowZ(n)-1.65+ch*1.66,pv=stringForCol(c);
      objects.push({depth:point(x,0,z)[1],draw(){
        const target=s.id==='soil'&&s.index>=0&&n===9&&pv>=7&&pv<=12;
        let color=target&&s.index<5?(s.index>=3?'#8f7961':'#946d38'):(c%4===0?'#32536b':'#304d62');
        if(s.sel.type==='string'&&s.sel.inv===n&&s.sel.pv===pv)color='#368379';
        const pts=path([[x,1.98,z],[x+.98,1.98,z],[x+.98,1.67,z+1.61],[x,1.67,z+1.61]],color,'#9bacc0');
        tiles.push({pts,sel:{type:'string',inv:n,pv}});
      }});
    }
    const structures=[[-46,21,12,7,4.2,'#dddacb','#8e9b91'],[-22,22,7,3,2.7,'#d8e0ce','#86948a'],[-13,22,7,3,2.7,'#d8e0ce','#86948a']];
    for(const b of structures)objects.push({depth:point(b[0],0,b[1])[1],draw:()=>box(...b)});
    for(let i=0;i<52;i++){const x=i<26?-74+i*5.8:(i%2?72:-72),z=i<26?-48:-43+(i-26)*3.2;
      objects.push({depth:point(x,0,z)[1],draw(){const [u,v]=point(x,0,z),[a,b]=point(x,3.8,z),sz=Math.max(3,Math.abs(v-b)*.8);g.fillStyle='#899974';g.beginPath();g.ellipse(u+sz*.6,v,sz*1.2,sz*.38,.2,0,7);g.fill();g.fillStyle='#71856a';g.fillRect(a-1,b,2,v-b);g.fillStyle='#698564';g.beginPath();g.arc(a,b,sz,0,7);g.fill();g.fillStyle='#819b72';g.beginPath();g.arc(a-sz*.24,b-sz*.22,sz*.69,0,7);g.fill();}});}
    objects.sort((a,b)=>a.depth-b.depth).forEach(o=>o.draw());
    for(const [sel,color] of [[{type:'case'},s.status==='Resolved'?'#226744':'#ab690e'],[s.sel,'#fbffed']]){
      if(sel.type==='farm'||(sel.type==='case'&&s.index<0))continue;const b=bounds(sel,s.id);quad(b.x-b.w/2,b.z-b.d/2,b.w,b.d,2.2,null,color);
    }
    if(s.id==='soil'&&s.index===2){const b=bounds({type:'case'},'soil');g.strokeStyle='#ad6f15';g.setLineDash([5,4]);g.beginPath();g.moveTo(...point(44,1,24));g.lineTo(...point(b.x,6,b.z));g.stroke();g.setLineDash([]);}
    for(const entry of markers(s)){const el=document.createElement('button');el.textContent=entry.label;el.className='pin';el.dataset.tone=entry.tone||'normal';const [x,y]=point(...entry.pos);el.style.transform='translate('+x+'px,'+y+'px) translate(-50%,-100%)';el.onclick=()=>onPick(entry.sel);tags.append(el);}
  }
  function render(){tags.replaceChildren();paint();}
  function home(){yaw=-.31;scale=1;cx=0;cz=-6;manual=false;render();}
  function locate(sel,explicit=true){if(manual&&!explicit)return;const b=bounds(sel,s.id);cx=b.x;cz=b.z;scale=sel.type==='string'?3:sel.type==='inverter'||(sel.type==='case'&&s.id==='soil')?1.8:1;render();}
  function zoom(k){manual=true;scale=Math.max(.55,Math.min(5,scale/k));render();}
  canvas.onwheel=e=>{e.preventDefault();zoom(e.deltaY>0?1.12:.9);};
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);down={x:e.clientX,y:e.clientY,angle:yaw,moved:false};};
  canvas.onpointermove=e=>{if(down&&Math.hypot(e.clientX-down.x,e.clientY-down.y)>4){down.moved=true;manual=true;yaw=down.angle+(e.clientX-down.x)*.009;render();}};
  canvas.onpointercancel=()=>{down=null;};
  canvas.onpointerup=e=>{if(!down)return;const click=!down.moved;down=null;if(!click)return;const r=canvas.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top;
    const nearest=tiles.slice().reverse().find(t=>{let inside=false;const a=t.pts;for(let i=0,j=a.length-1;i<a.length;j=i++){if((a[i][1]>y)!==(a[j][1]>y)&&x<(a[j][0]-a[i][0])*(y-a[i][1])/(a[j][1]-a[i][1])+a[i][0])inside=!inside;}return inside;});if(nearest)onPick(nearest.sel);};
  const observer=new ResizeObserver(render);observer.observe(canvas);
  return {update(v){s=v;render();},home,zoom,locate,capture:()=>null,dispose(){observer.disconnect();}};
}
