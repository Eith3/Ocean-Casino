'use strict';
const Ocean=(()=>{
  const root=document.documentElement, phone=document.querySelector('.phone')
  const sky=$('oceanSky'),dust=$('fxDust'),show=$('fxShow'),canvas=show.querySelector('canvas')
  const motion=matchMedia('(prefers-reduced-motion: reduce)')
  const prefs={lite:!!navigator.connection?.saveData||navigator.deviceMemory<=2,sound:false,haptics:false}
  try{Object.assign(prefs,JSON.parse(localStorage.getItem('ocean.preferences')||'{}'))}catch{}
  const lite=()=>motion.matches||!!prefs.lite
  let audio,skyTimer,showFrame,lastFlake=0,lastSound=0,scene=0,boltTime=0
  const tau=Math.PI*2,sat=x=>Math.min(1,Math.max(0,x)),ease=x=>1-(1-sat(x))**3
  const rand=n=>Math.abs(Math.sin(n*189.91)*75893.23)%1
  const g=canvas.getContext('2d')
  function configure(){
    root.dataset.fx=lite()?'lite':'full'
    if(lite()){closeShow();dust.replaceChildren();$('fxBolt').removeAttribute('d')}
    skyFrame()
  }
  function options(){
    const choices=[
      ['lite','Лёгкий режим',motion.matches?'В системе включено уменьшение движения':'Минимум движения, без вспышек и частиц',motion.matches],
      ['sound','Звук','Короткие звуки действий и результатов',!(window.AudioContext||window.webkitAudioContext)],
      ['haptics','Вибрация',navigator.vibrate?'Короткий отклик на результат':'Недоступна в этом браузере',!navigator.vibrate]
    ]
    openSheet('<h3>Эффекты</h3>'+choices.map(([key,title,desc,disabled])=>
      `<button role="switch" class="fx-switch" data-option="${key}" aria-checked="${key==='lite'?lite():!!prefs[key]&&!disabled}" ${disabled?'disabled':''}><span>${title}<small>${desc}</small></span><i></i></button>`
    ).join('')+'<button class="btn-main" style="margin-top:20px" onclick="closeSheet()">Готово</button>')
    $('sheet').querySelectorAll('[data-option]').forEach(btn=>btn.onclick=()=>{
      const k=btn.dataset.option
      prefs[k]=!prefs[k];btn.setAttribute('aria-checked',String(prefs[k]))
      try{localStorage.setItem('ocean.preferences',JSON.stringify(prefs))}catch{}
      configure()
      if(k==='sound'){if(prefs.sound){unlock();chord([660,990])}else audio?.suspend().catch(()=>{})}
      if(k==='haptics')buzz()
    })
  }
  function unlock(){
    if(!prefs.sound)return
    try{audio??=new (window.AudioContext||window.webkitAudioContext)()
      if(audio.state!=='running')audio.resume().catch(()=>{})
    }catch{}
  }
  function note(hz,len=.18,volume=.05,delay=0,end=hz){
    if(!prefs.sound||!audio||document.hidden)return
    const osc=audio.createOscillator(),gain=audio.createGain(),t=audio.currentTime+delay
    osc.frequency.setValueAtTime(hz,t);osc.frequency.exponentialRampToValueAtTime(end,t+len)
    gain.gain.setValueAtTime(.0001,t);gain.gain.exponentialRampToValueAtTime(volume,t+.008)
    gain.gain.exponentialRampToValueAtTime(.0001,t+len)
    osc.connect(gain);gain.connect(audio.destination);osc.start(t);osc.stop(t+len+.01)
  }
  function chord(notes){notes.forEach((v,i)=>{note(v,.55,.067,i*.075);note(v*2,.24,.016,i*.075)})}
  function buzz(n=14){if(prefs.haptics&&!document.hidden)navigator.vibrate?.(n)}
  function tick(){if(performance.now()-lastSound>60){note(360,.12,.038,0,95);lastSound=performance.now()}}
  function skyFrame(){
    clearTimeout(skyTimer)
    if(document.hidden)return
    const c=sky.getContext('2d'),t=lite()?0:performance.now()/1050
    if(!c)return
    c.clearRect(0,0,400,860)
    for(let i=0;i<78;i++){
      const x=rand(i)*400,y=(900+rand(i+88)*900-t*(2+i%8))%900
      c.fillStyle='rgba(155,215,255,'+(.34+.23*Math.cos(t*2+i))+')'
      c.fillRect(x,y,1+i%2,1+i%2)
    }
    for(let j=0;j<17;j++){
      c.beginPath()
      for(let x=0;x<=400;x+=6)c.lineTo(x,112+Math.sin(x*.014+t*.9+j*.056)*29+Math.sin(x*.028-t*.67)*9+j*2)
      c.strokeStyle='rgba(65,194,255,'+(.30-j*.014)+')';c.lineWidth=.85;c.stroke()
    }
    if(!lite())skyTimer=setTimeout(skyFrame,50)
  }
  function burst(x,y,n=22,tint='#ffd875',fall=125){
    if(lite()||document.hidden||!dust.animate)return
    const box=dust.getBoundingClientRect()
    for(let i=0;i<n&&dust.childElementCount<64;i++){
      const e=document.createElement('i'),a=Math.random()*tau,r=(.25+Math.random())*fall
      let dx=Math.cos(a)*r,dy=Math.sin(a)*r,sz=2+Math.random()*(n<6?4:9)
      if(i%3===0)e.className='spark'
      e.style.cssText=`--tint:${i%4?tint:'#fff'};left:${x-box.left}px;top:${y-box.top}px;width:${sz}px;height:${sz}px`
      dust.appendChild(e)
      const anim=e.animate([{transform:'scale(.3)'},{transform:`translate(${dx*.63}px,${dy*.65}px) rotate(90deg)`,opacity:1,offset:.36},{transform:`translate(${dx}px,${dy+fall*.85}px) rotate(265deg) scale(.25)`,opacity:0}],{duration:280+fall*2+Math.random()*240,easing:'ease-out'})
      anim.onfinish=anim.oncancel=()=>e.remove()
    }
  }
  function celebrate(el,tint='#ffce61'){
    if(!el||!el.getClientRects().length)return
    const r=el.getBoundingClientRect()
    burst(r.x+r.width/2,r.y+r.height*.46,30,tint)
    chord([659,831,988,1318]);buzz()
  }
  function flakes(e){
    if(performance.now()-lastFlake<48)return
    burst(e.clientX,e.clientY,4,'#c7eeff',30);lastFlake=performance.now()
  }
  function foil(ctx,w,h){
    const fill=ctx.createLinearGradient(0,0,w,h*.48)
    ;['#556fa3','#aec5ed','#effbff','#a3b6dc','#6988c0','#d3e6ff','#7890bf'].forEach((col,i)=>fill.addColorStop(i/6,col))
    ctx.globalCompositeOperation='source-over';ctx.fillStyle=fill;ctx.fillRect(0,0,w,h)
    for(let i=0;i<h;i+=2){ctx.fillStyle='rgba(11,28,76,'+rand(i)*.15+')';ctx.fillRect(0,i,w,1)}
    ctx.save();ctx.translate(w*.5,h*.5);ctx.rotate(-.29);ctx.fillStyle='#15388825'
    ctx.font='bold 33px sans-serif';ctx.textAlign='center'
    for(let i=-6;i<=6;i++)for(let j=-9;j<=9;j++)ctx.fillText('✦',j*68+(i%2)*34,i*65)
    ctx.restore()
    ctx.fillStyle='#071d51';ctx.textAlign='center';ctx.textBaseline='middle'
    ctx.font='italic 900 '+Math.round(Math.min(w*.081,h*.13))+'px sans-serif'
    ctx.fillText('СТЕРЕТЬ',w/2,h/2)
  }
  function tier(r){
    const key='ocean.tier.'+S.uid
    try{
      const prev=localStorage.getItem(key)
      localStorage.setItem(key,r.tier)
      if(prev!==null&&Number(prev)<r.tier){toast('Новый уровень · '+bNames[r.tier]);celebrate(document.querySelector('.b-gem'))}
      else if(r.paid)celebrate($('balVal'))
    }catch{}
  }
  function ship(ctx,p,ms,m){
    if(lite())return
    ctx.save();ctx.translate(p.x,p.y);ctx.rotate(-.45-Math.min(.45,m*.06))
    const tail=28+Math.sin(ms*.044)*4+Math.min(36,m*4)
    const jet=ctx.createLinearGradient(-tail,0,-6,0)
    jet.addColorStop(0,'#378aff00');jet.addColorStop(.7,'#4de9ff');jet.addColorStop(1,'#ffffff')
    ctx.fillStyle=jet;ctx.shadowBlur=12;ctx.shadowColor='#36d4ff'
    ctx.beginPath();ctx.moveTo(-tail,0);ctx.lineTo(-6,-5);ctx.lineTo(-6,5);ctx.fill()
    ctx.fillStyle='#5e99ff';ctx.beginPath();ctx.moveTo(6,0);ctx.lineTo(-13,-12);ctx.lineTo(-10,0);ctx.lineTo(-13,12);ctx.fill()
    ctx.fillStyle='#e3f5ff';ctx.beginPath();ctx.moveTo(17,0);ctx.quadraticCurveTo(6,-8,-10,-5);ctx.lineTo(-10,5);ctx.quadraticCurveTo(6,8,17,0);ctx.fill()
    ctx.shadowBlur=0;ctx.fillStyle='#184498';ctx.beginPath();ctx.arc(4,0,3.2,0,tau);ctx.fill();ctx.restore()
  }
  function prizeColor(p){
    const rarity=Number(p.appearance?.backdrop?.rarity_per_mille)
    if(rarity>0)return rarity<=10?'#ffcf68':rarity<=35?'#bd8eff':'#68d6ff'
    return '#76d9fa'
  }
  function arc(angle){
    if(lite()||current!=='upgrade')return
    if(performance.now()-boltTime<48)return
    boltTime=performance.now()
    const path=[]
    for(let i=0;i<=16;i++){
      const a=(angle-i*2.7)*tau/360,radius=120+(i?Math.random()*12-6:0)
      path.push((i?'L':'M')+(135+Math.sin(a)*radius)+' '+(135-Math.cos(a)*radius))
    }
    $('fxBolt').setAttribute('d',path.join(' '))
    const r=$('ringBall').getBoundingClientRect()
    if(rand(Math.floor(angle))>.62)burst(r.x+9,r.y+9,2,'#90f6ff',18)
  }
  function closeShow(){
    cancelAnimationFrame(showFrame)
    if(!show.hidden){show.hidden=true;canvas.width=1;canvas.height=1}
  }
function grad(y,h,...colors){let v=g.createLinearGradient(0,y,0,y+h);colors.forEach((c,i)=>v.addColorStop(i/(colors.length-1),c));return v}
function rect(x,y,w,h,r,c,s,l=1){g.beginPath();g.roundRect(x,y,w,h,r);g.fillStyle=c;g.fill();if(s){g.lineWidth=l;g.strokeStyle=s;g.stroke()}}
function glow(x,y,r,c){let a=g.createRadialGradient(x,y,0,x,y,r);a.addColorStop(0,c);a.addColorStop(1,c.slice(0,7)+'00');g.fillStyle=a;g.fillRect(x-r,y-r,2*r,2*r)}
function label(str,x,y,size,c='#fff',align='center',italic=false){g.font=(italic?'italic ':'')+'900 '+size+'px "DejaVu Sans",sans-serif';g.textAlign=align;g.fillStyle=c;g.fillText(str,x,y)}
function star(x,y,r,a=0){g.save();g.translate(x,y);g.rotate(a);g.beginPath();for(let j=0;j<10;j++){let v=j*tau/10-1.57,k=j%2?r*.54:r;g.lineTo(k*Math.cos(v),k*Math.sin(v))}g.closePath();g.lineWidth=r*.11;g.strokeStyle='#e28416';g.stroke();g.fillStyle=grad(-r,2*r,'#ffffcd','#ffcc3e','#ff8d0b');g.fill();g.restore()}
function flare(x,y,r){g.save();g.translate(x,y);g.fillStyle='#fffee3';g.beginPath();g.moveTo(-r,0);for(let i=0;i<4;i++){g.quadraticCurveTo(0,0,0,-r);g.rotate(Math.PI/2)}g.fill();g.restore()}
  function play(win,ratio){
    const started=performance.now()
    const dpr=Math.min(devicePixelRatio||1,2)
    show.hidden=false
    show.setAttribute('aria-label','Выигрыш '+fmt(win)+' звёзд. Закрыть')
    canvas.width=show.clientWidth*dpr;canvas.height=show.clientHeight*dpr
    let impact=false
    function frame(ms){
      if(current!=='slots'||document.hidden||lite()||show.hidden)return closeShow()
      const elapsed=(ms-started)/1000,t=3.32+elapsed*1.35,u=t-4.1,z=sat((8.1-t)/.55),pulse=Math.exp(-Math.abs(u)*6)
      if(t>=8.1)return closeShow()
      if(!impact&&u>=0){impact=true;note(135,.68,.2,0,40);chord([415,659,831,988,1318,1661]);buzz(26)}
      const scale=Math.min(canvas.width/400,canvas.height/630)
      g.setTransform(1,0,0,1,0,0);g.clearRect(0,0,canvas.width,canvas.height)
      g.setTransform(scale,0,0,scale,canvas.width/2-200*scale,canvas.height/2-375*scale)
if(t>3.32&&t<8.1){
g.save()
let a=ease((t-3.32)/.72)*z
g.fillStyle='rgba(1,5,21,'+a*.87+')';g.fillRect(-1200,-1200,2800,3200)
g.globalAlpha=a
glow(200,350,330,'#1950f7bb')
g.translate(200,350)
for(let j=0;j<75;j++){
let q=rand(j+51)*tau+.06*u,r=30+rand(j)*340,h=rand(j+10)*4+1
g.save();g.rotate(q)
g.fillStyle=grad(0,r,'#6fceff00','#4b95fa2a','#68ceff00')
g.beginPath();g.moveTo(0,0);g.lineTo(-h*4,r);g.lineTo(h*4,r);g.fill();g.restore()
}
for(let j=0;j<3;j++){let r=18+sat((u+.08-j*.09)/.85)*425;g.strokeStyle='rgba(149,235,255,'+(.8*(1-r/450))+')';g.lineWidth=2;g.beginPath();g.arc(0,0,r,0,tau);g.stroke()}
for(let j=0;j<112;j++){
let q=rand(j+36)*tau,dist=u<0?(1-sat(-u/.76))*-350*rand(j):20+(90+rand(j)*380)*ease(u/1.35)
let x=Math.cos(q)*dist,y=Math.sin(q)*dist*1.6
g.strokeStyle=j%3?'#67d6ff99':'#ffd788cc';g.lineWidth=rand(j+11)*2;g.beginPath();g.moveTo(x,y);g.lineTo(x*(1.025+pulse*.44),y*(1.025+pulse*.44));g.stroke()
}
g.restore()}
if(u>=0&&z>0){
g.save();g.globalAlpha=z
for(let j=0;j<90;j++){
let f=u-rand(j+17)*1.6,v=230+rand(j+3)*660
if(f<0)continue
let x=200+(rand(j+700)-.5)*f*590,y=380-f*v+f*f*370,r=4+rand(j+13)*13
g.save();g.translate(x,y);g.rotate(j+f*3);g.scale(.22+.78*Math.abs(Math.sin(f*6+j)),1);star(0,0,r);g.restore()
}
glow(200,368,190,'#f9b42870')
g.translate(200,357+5*Math.sin(3*u));let scale=ease(u/.24)+.135*Math.sin(u*19)*Math.exp(-u*4);g.scale(scale,scale)
g.rotate(-.07)
g.shadowBlur=22;g.shadowColor='#ff9f00'
for(let j=0;j<3;j++){let s=[29,50,29][j];star((j-1)*60,-111+Math.abs(j-1)*18,s,(j-1)*.38)}
g.shadowBlur=0
for(let j=9;j>=0;j--)label(ratio>=100?'MEGA WIN':'BIG WIN',0,8+j,ratio>=100?53:63,j?j>6?'#542042':'#ac5907':grad(-44,55,'#fffde0','#ffea80','#ffb21f','#fffab7'),'center',true)
flare(-65,-137,11+Math.sin(u*4)*4)
flare(102,-33,12+Math.sin(u*5)*5)
g.rotate(.07)
let value=win*ease((u-.12)/1.85)
rect(-151,49,302,81,22,'#051639ec','#ffc450',1.8)
label('+'+fmt(value),-16,106,Math.min(47,295/fmt(win).length),'#ffffff','center',true);star(107,89,17,u*2)
label('×'+ratio.toLocaleString('ru-RU',{maximumFractionDigits:2})+'   •   ОТ СТАВКИ',0,166,14,'#ffdf92')
g.restore()
g.fillStyle='rgba(255,244,206,'+(.26*pulse)+')';g.fillRect(-1200,-1200,2800,3200)
}
      showFrame=requestAnimationFrame(frame)
    }
    showFrame=requestAnimationFrame(frame)
  }
  function slotWin(r){
    if(current!=='slots'||document.body.classList.contains('sheet-open'))return
    const ratio=r.total_win/(r.bet*(r.buy||1))
    if(!(ratio>1))return
    if(ratio<10||lite()||!g||!g.roundRect){celebrate($('multLabel'));return}
    chord([554,659,830,988,1318])
    play(r.total_win,ratio)
  }
  function land(col){
    if(current!=='slots')return
    col.classList.add('landed')
    tick()
    setTimeout(()=>col.classList.remove('landed'),255)
  }
  function view(){
    scene++
    closeShow()
    dust.replaceChildren()
  }
  $('fxSettings').onclick=options
  show.onclick=closeShow
  document.addEventListener('keydown',e=>{if(e.key==='Escape')closeShow()})
  document.addEventListener('pointerdown',unlock,{passive:true})
  document.addEventListener('visibilitychange',()=>{if(document.hidden)closeShow();skyFrame()})
  motion.addEventListener?.('change',configure)
  document.querySelectorAll('.game-tile').forEach((el,i)=>el.style.setProperty('--order',i))
  phone.addEventListener('pointermove',e=>{
    if(lite())return
    const tile=e.target.closest('.inv-gift')
    if(!tile)return
    const r=tile.getBoundingClientRect()
    const dx=(e.clientX-r.left)/r.width-.5,dy=(e.clientY-r.top)/r.height-.5
    tile.style.setProperty('--foil',50+dx*90+'%')
    tile.querySelector('.gift-tile').style.transform='perspective(500px) rotateY('+dx*20+'deg) rotateX('+(-dy*20)+'deg)'
  },{passive:true})
  phone.addEventListener('pointerout',e=>{
    const tile=e.target.closest('.inv-gift')
    if(tile&&!tile.contains(e.relatedTarget)){
      tile.style.removeProperty('--foil')
      tile.querySelector('.gift-tile').style.transform=''
    }
  })
  document.addEventListener('click',e=>{
    if(e.target.closest('#dock button,.game-tile,.profile-tabs button,.case-block'))note(540,.10,.032,0,800)
  })
  configure()
  return {lite,view,prizeColor,viewId:()=>scene,tick,celebrate,burst,foil,flakes,tier,ship,arc,land,slotWin,closeShow}
})()
