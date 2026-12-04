import * as THREE from 'three';
import {panelTexture,panelGeometry,frameGeometry,panelMaterial} from './pv-module.js';

export function panelTurntable(){
  const root=document.createElement('section');
  root.className='turntable';root.setAttribute('aria-label','Solar array preview');
  root.innerHTML='<div class="object-stage" tabindex="0" aria-label="Solar array. Drag or use the arrow keys to rotate."><div class="css-module"></div></div><div class="turn-controls"><button aria-label="Rotate anticlockwise">↶</button><output aria-label="Rotation angle">0°</output><button aria-label="Rotate clockwise">↷</button></div>';
  const stage=root.firstChild,out=root.querySelector('output'),fallback=stage.firstChild;
  let renderer;
  try{renderer=new THREE.WebGLRenderer({alpha:true,antialias:true});}catch{}
  const scene=new THREE.Scene(),camera=new THREE.OrthographicCamera(-3,3,2,-2,.1,40);
  const object=new THREE.Group();scene.add(object);
  const texture=panelTexture(()=>.5);
  fallback.style.backgroundImage='url('+texture.image.toDataURL()+')';
  if(renderer){
    fallback.hidden=true;stage.append(renderer.domElement);renderer.setPixelRatio(Math.min(devicePixelRatio,2));
    scene.add(new THREE.HemisphereLight(0xf7fbff,0xa6a69d,2.3));
    const sun=new THREE.DirectionalLight(0xfff7e8,3.3);sun.position.set(-3,7,5);scene.add(sun);
    camera.position.set(4,4.3,6);camera.lookAt(0,.58,0);
    const face=panelMaterial(texture);face.color.set('#39577b');
    const metal=new THREE.MeshStandardMaterial({color:'#acb4b6',roughness:.48,metalness:.32});
    const faceGeo=panelGeometry(),frameGeo=frameGeometry();
    for(let x=-1;x<=1;x++)for(const z of [-.84,.84]){
      const holder=new THREE.Group();holder.position.set(x*1.03,.95-z*Math.sin(.21),z*Math.cos(.21));holder.rotation.x=.21;
      holder.add(new THREE.Mesh(frameGeo,metal));const top=new THREE.Mesh(faceGeo,face);top.position.y=.012;holder.add(top);object.add(holder);
    }
    for(const x of [-1.05,1.05])for(const z of [-1,1]){
      const height=.95-z*Math.tan(.21);const leg=new THREE.Mesh(new THREE.BoxGeometry(.075,height,.075),metal);leg.position.set(x,height/2,z);object.add(leg);
      const foot=new THREE.Mesh(new THREE.BoxGeometry(.32,.10,.33),metal);foot.position.set(x,.05,z);object.add(foot);
    }
  }
  let angle=0;
  function draw(){
    const w=stage.clientWidth,h=stage.clientHeight;if(!w||!h)return;
    if(renderer){const aspect=w/h,half=Math.max(1.8,2.65/aspect);camera.left=-half*aspect;camera.right=half*aspect;camera.top=half;camera.bottom=-half;camera.updateProjectionMatrix();renderer.setSize(w,h,false);object.rotation.y=-angle*Math.PI/180;renderer.render(scene,camera);}
    else fallback.style.transform='perspective(520px) rotateX(49deg) rotateZ('+(angle-26)+'deg)';
    out.value=Math.round((angle%360+360)%360)%360+'°';
  }
  function rotate(delta){angle+=delta;draw();}
  root.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>rotate(i?15:-15));
  stage.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();rotate(e.key==='ArrowRight'?15:-15);}};
  let last=null;stage.onpointerdown=e=>{last=e.clientX;stage.setPointerCapture(e.pointerId);};
  stage.onpointermove=e=>{if(last!==null){rotate((e.clientX-last)*.7);last=e.clientX;}};
  stage.onlostpointercapture=()=>{last=null;};new ResizeObserver(draw).observe(stage);
  return root;
}
