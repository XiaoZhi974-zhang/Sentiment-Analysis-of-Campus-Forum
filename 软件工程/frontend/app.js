'use strict';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const login=$('#login'), intro=$('#intro'), home=$('#home'), stage=$('#stage');
const reduce=matchMedia('(prefers-reduced-motion: reduce)');
let screen='landing', registering=false, chapter=0, auto=true, started=0, lastFrame=0, transitionTimer, lastWheel=0, swipe=null;
let bloom=0,wash=0,mx=0,my=0,tx=0,ty=0,cursorX=0,cursorY=0,glowX=0,glowY=0,inside=false, mode='normal',modeUntil=0;
const durations=[4800,6000];
const clamp=(n,a,b)=>Math.min(b,Math.max(a,n));
const rnd=(a,b)=>a+Math.random()*(b-a);
function authView(isRegister,message=''){
  registering=isRegister; $('#loginForm').hidden=isRegister; $('#registerForm').hidden=!isRegister;
  $('#authTitle').textContent=isRegister?'初次相遇':'欢迎回来';
  $('#authSubtitle').textContent=isRegister?'为自己种下一颗春日的种子。':'欢迎来到春日生命空间。';
  $('#switchText').textContent=isRegister?'已经有账号？':'还没有账号？'; $('#switchAuth').textContent=isRegister?'返回登录':'立即注册';
  $('#authMessage').hidden=!message; $('#authMessage').textContent=message;
}
$('#switchAuth').addEventListener('click',()=>authView(!registering));
$$('[data-toggle]').forEach(b=>b.addEventListener('click',()=>{const input=$('#'+b.dataset.toggle);const show=input.type==='password';input.type=show?'text':'password';b.textContent=show?'隐藏':'显示';b.setAttribute('aria-label',show?'隐藏密码':'显示密码');}));
// Authenticate against the existing CampusMind backend; never store passwords in the browser.
let signedInUser='',authBusy=false;
$('#registerRole').addEventListener('change',()=>{$('#inviteWrap').hidden=$('#registerRole').value!=='admin';});
const introKey='heartisland-intro';
async function authAPI(action,body){
 const response=await fetch('/api/auth/'+action,{method:body===undefined?'GET':'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})});
 const data=await response.json();if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'请检查输入内容');return data;
}
function message(text){$('#authMessage').hidden=!text;$('#authMessage').textContent=text;}
async function submitAuth(action,name,password){
 if(authBusy)return;authBusy=true;$$('.auth-submit').forEach(b=>b.disabled=true);message('');
 try{const role=$(action==='register'?'#registerRole':'#loginRole').value;const data=await authAPI(action,{username:name,password,role,invite:action==='register'&&role==='admin'?$('#invite').value:''});if(data.status==='pending'){message(data.message);return;}signedInUser=data.username;window.Workspace.setUser(data);sessionStorage.removeItem(introKey);onLoginSuccess(signedInUser);}
 catch(error){message(error.message==='Failed to fetch'?'请通过后端服务访问网页。':error.message);}
 finally{authBusy=false;$$('.auth-submit').forEach(b=>b.disabled=false);$('#password').value='';$('#regPass').value='';$('#regConfirm').value='';}
}
$('#registerForm').addEventListener('submit',e=>{e.preventDefault();const name=$('#regName').value.trim(),p=$('#regPass').value;if(!name||p.length<6||p!==$('#regConfirm').value){message('请输入有效用户名、至少6位密码，并确认两次密码一致。');return;}submitAuth('register',name,p);});
$('#loginForm').addEventListener('submit',e=>{e.preventDefault();const name=$('#username').value.trim(),p=$('#password').value;if(!name||!p){message('请输入非空用户名和密码。');return;}submitAuth('login',name,p);});
function setAuto(value){auto=value&&!reduce.matches;$('#autoplay').setAttribute('aria-pressed',String(auto));$('#autoplay').innerHTML=auto?'Ⅱ <span>自动</span>':'▷ <span>自动</span>';started=performance.now();}
function setChapter(n,{manual=false,point=null,force=false}={}){
  n=clamp(n,0,2); if(n===chapter&&!force)return;
  if(manual)setAuto(false);
  if(point){stage.style.setProperty('--cx',`${clamp(point.x/stage.clientWidth*100,15,85)}%`);stage.style.setProperty('--cy',`${clamp(point.y/stage.clientHeight*100,15,85)}%`);}
  if(n===1 && chapter===0){stageFX.burst(point?.x??stage.clientWidth*.5,point?.y??stage.clientHeight*.5,100);}
  chapter=n;started=performance.now();stage.dataset.chapter=String(n);
  $$('[data-chapter]').filter(e=>e.classList.contains('chapter')).forEach((el,i)=>{el.classList.toggle('active',i===n);el.inert=i!==n;el.setAttribute('aria-hidden',String(i!==n));});
  $$('[data-step]').forEach((b,i)=>{if(i===n)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current');});
  $('#chapterNum').textContent=String(n+1).padStart(2,'0');$('#prevScene').disabled=n===0;$('#nextScene').disabled=n===2;
  if(n===2)setAuto(false);if(n!==2){mode='normal';modeUntil=0;$$('.mood').forEach(b=>b.setAttribute('aria-pressed','false'));$('#moodText').textContent='选择一份春日礼物，感受花瓣、微风与光的回应。';}
}
function onLoginSuccess(name){if(screen!=='login')return;landingVisible(false);screen='intro';$('#welcome').textContent=`${name}，在春光里，遇见美好。`;login.hidden=true;intro.hidden=false;intro.classList.remove('leaving');bloom=wash=mx=my=tx=ty=0;stage.style.setProperty('--bloom',0);stage.style.setProperty('--wash',0);stage.style.setProperty('--cx','50%');stage.style.setProperty('--cy','50%');stageFX.resize(true);setChapter(0,{force:true});setAuto(true);stage.focus({preventScroll:true});}
function showHome(){if(screen!=='intro')return;screen='home';setAuto(false);sessionStorage.setItem(introKey,signedInUser);home.hidden=false;window.Workspace.open();intro.classList.add('leaving');clearTimeout(transitionTimer);transitionTimer=setTimeout(()=>{intro.hidden=true;intro.classList.remove('leaving');},reduce.matches?0:650);$('#logout').focus({preventScroll:true});}
$('#skip').onclick=showHome;$('#enterHome').onclick=showHome;
$('#logout').onclick=async()=>{if(authBusy)return;authBusy=true;$('#logout').disabled=true;try{await authAPI('logout',{});sessionStorage.removeItem(introKey);signedInUser='';window.Workspace.clear();clearTimeout(transitionTimer);screen='login';home.hidden=true;intro.hidden=true;intro.classList.remove('leaving');login.hidden=false;$('#loginForm').reset();$('#registerForm').reset();$('#inviteWrap').hidden=true;$$('[data-toggle]').forEach(b=>{ $('#'+b.dataset.toggle).type='password';b.textContent='显示';b.setAttribute('aria-label','显示密码');});authView(false);showLanding();landingFrame.focus({preventScroll:true});}catch(error){alert(error.message);}finally{authBusy=false;$('#logout').disabled=false;}};
function point(e){const r=stage.getBoundingClientRect();return{x:e.clientX-r.left,y:e.clientY-r.top};}
$('#openBloom').onclick=e=>setChapter(1,{manual:true,point:e.detail?point(e):null});$('#openGarden').onclick=()=>setChapter(2,{manual:true});
$('#prevScene').onclick=()=>setChapter(chapter-1,{manual:true});$('#nextScene').onclick=()=>setChapter(chapter+1,{manual:true});
$$('[data-step]').forEach(b=>b.onclick=()=>setChapter(+b.dataset.step,{manual:true}));
$('#restart').onclick=()=>{setChapter(0,{force:true});setAuto(true);};$('#autoplay').onclick=()=>{if(chapter===2){setChapter(0,{force:true});setAuto(true);}else setAuto(!auto);};
reduce.addEventListener('change',()=>{if(reduce.matches)setAuto(false);});
stage.addEventListener('wheel',e=>{e.preventDefault();if(Math.abs(e.deltaY)<8||performance.now()-lastWheel<900)return;lastWheel=performance.now();setChapter(chapter+Math.sign(e.deltaY),{manual:true});},{passive:false});
stage.addEventListener('keydown',e=>{if(['ArrowRight','ArrowDown','ArrowLeft','ArrowUp','PageDown','PageUp','Home','End'].includes(e.key)){e.preventDefault();setChapter(e.key==='Home'?0:e.key==='End'?2:chapter+(['ArrowRight','ArrowDown','PageDown'].includes(e.key)?1:-1),{manual:true});}});
stage.addEventListener('pointerdown',e=>{if(e.pointerType==='touch')swipe={x:e.clientX,y:e.clientY};});stage.addEventListener('pointerup',e=>{if(!swipe)return;const dx=e.clientX-swipe.x,dy=e.clientY-swipe.y;swipe=null;if(Math.max(Math.abs(dx),Math.abs(dy))>55)setChapter(chapter+(Math.abs(dx)>Math.abs(dy)?-Math.sign(dx):-Math.sign(dy)),{manual:true});});stage.addEventListener('pointercancel',()=>swipe=null);
stage.addEventListener('pointermove',e=>{const p=point(e);inside=true;cursorX=p.x;cursorY=p.y;tx=(p.x/stage.clientWidth-.5)*25;ty=(p.y/stage.clientHeight-.5)*18;});stage.addEventListener('pointerleave',()=>{inside=false;tx=ty=0;});
stage.addEventListener('click',e=>{if(reduce.matches||!e.detail)return;const p=point(e);stageFX.burst(p.x,p.y,22);const r=document.createElement('span');r.className='ripple';r.style.left=p.x+'px';r.style.top=p.y+'px';stage.append(r);r.addEventListener('animationend',()=>r.remove(),{once:true});});
const messages={petals:'落樱纷纷 · 每一次飘落，都是另一段旅程的开始。',wind:'春风轻拂 · 慢一点，也能抵达想去的地方。',light:'暖光盈盈 · 愿你在平凡日子里，找到自己的微光。'};
$$('.mood').forEach((b,i)=>{b.style.setProperty('--i',i);b.onclick=()=>{mode=b.dataset.mode;modeUntil=performance.now()+8000;$$('.mood').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));$('#moodText').textContent=messages[mode];const a=b.getBoundingClientRect(),s=stage.getBoundingClientRect();stageFX.burst(a.left+a.width/2-s.left,a.top+a.height/2-s.top,mode==='petals'?100:65,mode==='petals'?'petal':'spark');};b.addEventListener('pointermove',e=>{if(reduce.matches||e.pointerType==='touch')return;const r=b.getBoundingClientRect();b.style.transform=`perspective(800px) translateY(-5px) rotateX(${(0.5-(e.clientY-r.top)/r.height)*10}deg) rotateY(${((e.clientX-r.left)/r.width-.5)*12}deg)`;});b.addEventListener('pointerleave',()=>b.style.transform='');});
$$('.bloom-title span').forEach((s,i)=>s.style.setProperty('--i',i));
$$('.magnetic').forEach(b=>{b.addEventListener('pointermove',e=>{if(reduce.matches||e.pointerType==='touch')return;const r=b.getBoundingClientRect();b.style.transform=`translate(${(e.clientX-r.left-r.width/2)*.09}px,${(e.clientY-r.top-r.height/2)*.18}px)`;});b.addEventListener('pointerleave',()=>b.style.transform='');});
// Original vector petal artwork, rendered once then reused as a texture in Canvas.
function sprite(type){const c=document.createElement('canvas');c.width=c.height=64;const g=c.getContext('2d');g.translate(32,32);if(type==='petal'){const grad=g.createLinearGradient(-15,-24,16,24);grad.addColorStop(0,'#fffaf6');grad.addColorStop(.45,'#f6d9e3');grad.addColorStop(1,'#dca8bc');g.fillStyle=grad;g.beginPath();g.moveTo(0,24);g.bezierCurveTo(-25,9,-27,-16,-10,-24);g.quadraticCurveTo(-3,-28,0,-18);g.quadraticCurveTo(8,-30,17,-20);g.bezierCurveTo(30,-5,15,18,0,24);g.fill();g.strokeStyle='#fff9';g.lineWidth=1.1;g.stroke();g.beginPath();g.moveTo(0,21);g.quadraticCurveTo(-4,0,0,-14);g.strokeStyle='#bf7c9b55';g.stroke();}else{const r=g.createRadialGradient(0,0,0,0,0,30);r.addColorStop(0,'#fff');r.addColorStop(.12,'#fffaf0');r.addColorStop(.28,'#f9e7b8aa');r.addColorStop(1,'#f6d9e300');g.fillStyle=r;g.fillRect(-32,-32,64,64);g.fillStyle='#fff';g.beginPath();g.moveTo(0,-13);g.quadraticCurveTo(1,-1,12,0);g.quadraticCurveTo(1,1,0,13);g.quadraticCurveTo(-1,1,-12,0);g.quadraticCurveTo(-1,-1,0,-13);g.fill();}return c;}
const petals=sprite('petal'),spark=sprite('spark');
class ParticleField{
 constructor(canvas,host,isStage){this.canvas=canvas;this.host=host;this.isStage=isStage;this.ctx=canvas.getContext('2d');this.w=0;this.h=0;this.base=[];this.extra=[];new ResizeObserver(()=>this.resize()).observe(host);}
 resize(force=false){const w=this.host.clientWidth,h=this.host.clientHeight;if(!w||!h||(!force&&w===this.w&&h===this.h))return;this.w=w;this.h=h;const d=Math.min(devicePixelRatio||1,2);this.canvas.width=Math.round(w*d);this.canvas.height=Math.round(h*d);this.ctx.setTransform(d,0,0,d,0,0);const count=this.isStage?Math.min(135,Math.round(w*h/12500)+35):Math.min(70,Math.round(w*h/24000)+20);this.base=Array.from({length:count},(_,i)=>this.make(i,true));this.extra=[];}
 make(i,initial=false){const depth=rnd(.35,1.3),kind=this.isStage&&i%3!==0?'spark':'petal';return{x:rnd(-40,this.w+40),y:initial?rnd(-40,this.h+30):rnd(-80,-10),kind,depth,size:kind==='spark'?rnd(6,24)*depth:rnd(9,26)*depth,angle:rnd(0,Math.PI*2),spin:rnd(-1.3,1.3),phase:rnd(0,7),vx:rnd(-12,16)*depth,vy:kind==='spark'?rnd(5,20)*depth:rnd(18,42)*depth,alpha:rnd(.35,.85)};}
 burst(x,y,count=30,kind='spark'){if(reduce.matches||!this.w)return;for(let i=0;i<count;i++){const a=rnd(0,Math.PI*2),v=rnd(25,220),life=rnd(.6,2.2),k=kind==='petal'?'petal':i%7===0?'petal':'spark';this.extra.push({x,y,vx:Math.cos(a)*v,vy:Math.sin(a)*v,life,max:life,kind:k,size:k==='petal'?rnd(10,24):rnd(8,32),angle:rnd(0,7),spin:rnd(-3,3)});}if(this.extra.length>400)this.extra.splice(0,this.extra.length-400);}
 draw(p,opacity,scale=1){const g=this.ctx;g.save();g.globalAlpha=clamp(opacity,0,1);g.translate(p.x,p.y);g.rotate(p.angle);const fold=p.kind==='petal'?(.55+.45*Math.abs(Math.cos(p.angle*1.3))):1;g.scale(fold,1);const size=p.size*scale;g.drawImage(p.kind==='petal'?petals:spark,-size/2,-size/2,size,size);g.restore();}
 tick(dt,t){if(!this.w)return;const g=this.ctx;g.clearRect(0,0,this.w,this.h);if(reduce.matches)return;const effect=this.isStage&&t<modeUntil?mode:'normal';for(let i=0;i<this.base.length;i++){let p=this.base[i];p.x+=(p.vx+Math.sin(t*.001+p.phase)*12+(effect==='wind'?110:0))*dt;p.y+=p.vy*dt;p.angle+=p.spin*dt;if(this.isStage&&inside){const dx=p.x-cursorX,dy=p.y-cursorY,d=Math.hypot(dx,dy);if(d<100&&d>1){p.x+=dx/d*(100-d)*dt*.85;p.y+=dy/d*(100-d)*dt*.85;}}if(p.y>this.h+40||p.x>this.w+65||p.x<-65){p=this.base[i]=this.make(i);if(effect==='wind'){p.x=-30;p.y=rnd(0,this.h);}}const twinkle=p.kind==='spark'?.55+.45*Math.sin(t*.002+p.phase)**2:1;this.draw(p,p.alpha*twinkle*(effect==='light'&&p.kind==='spark'?1.5:1));}if(effect==='petals'&&Math.random()<dt*17)this.burst(rnd(0,this.w),rnd(0,this.h*.32),3,'petal');if(effect==='light'&&Math.random()<dt*12)this.burst(rnd(0,this.w),rnd(0,this.h),2);for(let i=this.extra.length-1;i>=0;i--){const p=this.extra[i];p.life-=dt;if(p.life<=0){this.extra.splice(i,1);continue;}p.x+=p.vx*dt;p.y+=p.vy*dt;p.vx*=Math.exp(-dt*1.5);p.vy=p.vy*Math.exp(-dt*1.5)+dt*(p.kind==='petal'?45:15);p.angle+=p.spin*dt;this.draw(p,Math.min(1,p.life/p.max*1.5),.5+.5*p.life/p.max);}}
}
const loginFX=new ParticleField($('#loginPetals'),login,false),stageFX=new ParticleField($('#stageParticles'),stage,true);
function frame(t){const dt=Math.min(.05,(t-(lastFrame||t))/1000);lastFrame=t;if(screen==='login')loginFX.tick(dt,t);else if(screen==='intro'){
 const smoothing=reduce.matches?1:1-Math.exp(-dt*3.5);bloom+=((chapter>=1?1:0)-bloom)*smoothing;wash+=((chapter===2?1:0)-wash)*smoothing;mx+=(tx-mx)*smoothing;my+=(ty-my)*smoothing;
 stage.style.setProperty('--bloom',bloom.toFixed(4));stage.style.setProperty('--wash',wash.toFixed(4));stage.style.setProperty('--mx',`${mx.toFixed(2)}px`);stage.style.setProperty('--my',`${my.toFixed(2)}px`);glowX+=(cursorX-glowX)*Math.min(1,dt*12);glowY+=(cursorY-glowY)*Math.min(1,dt*12);$('#cursorGlow').style.left=glowX+'px';$('#cursorGlow').style.top=glowY+'px';stageFX.tick(dt,t);
 const phase=auto&&chapter<2?clamp((t-started)/durations[chapter],0,1):0;$('#progress').style.width=`${chapter===2?100:(chapter+phase)/3*100}%`;if(auto&&chapter<2&&phase>=1)setChapter(chapter+1);
 }requestAnimationFrame(frame);}
requestAnimationFrame(frame);


const landingFrame=$('#landingFrame');
function landingVisible(visible){landingFrame.hidden=!visible;landingFrame.contentWindow?.postMessage({type:'heartisland:landing-state',visible},location.origin);}
landingFrame.addEventListener('load',()=>landingVisible(screen==='landing'));
function showLanding(){screen='landing';login.hidden=true;intro.hidden=true;home.hidden=true;landingVisible(true);}
function openLandingAuth(isRegister){if(authBusy)return;screen='login';landingVisible(false);intro.hidden=true;home.hidden=true;login.hidden=false;authView(isRegister);loginFX.resize(true);$(isRegister?'#regName':'#username').focus({preventScroll:true});}
$('#returnLanding').onclick=()=>{if(!authBusy){message('');showLanding();}};
window.addEventListener('message',event=>{if(event.origin!==location.origin||event.source!==landingFrame.contentWindow||event.data?.type!=='heartisland:open-auth'||screen!=='landing')return;if(['login','register'].includes(event.data.action))openLandingAuth(event.data.action==='register');});

// Restore the existing authenticated session and skip the intro when returning from the dashboard.
authAPI('me').then(data=>{screen='login';landingVisible(false);signedInUser=data.username;window.Workspace.setUser(data);if(sessionStorage.getItem(introKey)===signedInUser||new URLSearchParams(location.search).has('home')){screen='home';setAuto(false);$('#welcome').textContent=`${signedInUser}，在春光里，遇见美好。`;login.hidden=true;intro.hidden=true;home.hidden=false;window.Workspace.open();sessionStorage.setItem(introKey,signedInUser);if(location.search)history.replaceState(null,'',location.pathname);}else onLoginSuccess(signedInUser);}).catch(()=>{const action=new URLSearchParams(location.search).get('auth');if(action==='login'||action==='register'){openLandingAuth(action==='register');history.replaceState(null,'',location.pathname);}else showLanding();});
