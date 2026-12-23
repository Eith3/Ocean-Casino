const bNames=['Бронзовый','Серебряный','Золотой','Платиновый','Бриллиантовый']
const bLabels={cash:'Кешбек',rake:'Рейкбек',ref:'Рефералы'}
const bNum=n=>n.toLocaleString('ru-RU',{maximumFractionDigits:6})
let bTimer,bSeq=0,bBusy=false
function bonusVisible(){
  return current==='bonus'||(current==='profile'&&PF.mode==='bonus')
}
function openBonusPane(){
  const target=current==='profile'?'pfPaneBonus':'scr-bonus'
  $(target).appendChild($('bonusContent'))
  return loadBonus()
}
enterHooks.bonus=openBonusPane
async function loadBonus(kind='',before=0){
  if(bBusy)return
  const seq=++bSeq
  if(kind)bBusy=true
  const params=new URLSearchParams({kind:$('bType').value,date:$('bDay').value,before})
  try{
    const r=await api('/api/bonus'+(kind?'/claim':'')+'?'+params,
      kind?{method:'POST',body:JSON.stringify({kind})}:{})
    if(seq!==bSeq)return
    if(!r?.ok)throw Error()
    if(kind){
      applyState({...S,balance:r.balance})
      toast(r.paid?'Зачислено '+fmt(r.paid)+' ★':'Пока нечего забирать')
    }
    if(!bonusVisible())return
    renderBonus(r)
    if(typeof Ocean!=='undefined')Ocean.tier(r)
    if(!before)$('bHistory').innerHTML=''
    $('bHistory').insertAdjacentHTML('beforeend',r.history.map(([k,a,t])=>
      `<div class="b-row b-event"><div>${bLabels[k]} · ${a>0?'начислено':'на баланс'}<small>${new Date(t*1000).toLocaleString('ru-RU',{timeZone:'Europe/Moscow'})} МСК</small></div>
      <b style="color:${a>0?'var(--green)':'#b8ceff'}">${a>0?'+':''}${bNum(a)} ★</b></div>`).join('')||'<small>За этот период операций нет</small>')
    $('bMore').hidden=!r.more
    $('bMore').dataset.before=r.more
  }catch(e){
    toast('Не удалось обновить бонусы','err')
    if(!$('bCards').children.length)$('bCards').innerHTML='<button class="btn-main" onclick="loadBonus()">Повторить</button>'
  }finally{if(kind)bBusy=false}
}
function renderBonus(r){
  const [base,cash,rake]=r.tiers[r.tier], next=r.tiers[r.tier+1]?.[0]
  const progress=next?Math.max(0,Math.min(100,(r.total-base)*100/(next-base))):100
  const descriptions={
    cash:`${cash}% от чистого проигрыша за сутки. За сегодня ≈ ${bNum(r.pending)} ★. Итог в 00:00 МСК. Получение раз в 24 часа.`,
    rake:`${rake}% от расчётного преимущества казино за ставку. Получение раз в час.`,
    ref:`${r.ref[0]}% от первого пополнения друга, ${r.ref[1]}% от следующих. Учитываем только рост суммы пополнений за вычетом выводов сверх прежнего максимума. Повторный ввод выведенных Stars не приносит бонус.`
  }
  $('bCards').innerHTML=`<div class="panel b-box b-level">
    <small>ВАШ УРОВЕНЬ · ${r.tier+1} ИЗ 5</small>
    <strong><i class="b-gem" style="--metal:${['#e79966','#ccd8eb','#ffd367','#a4efee','#8ec6ff'][r.tier]}"></i> ${bNames[r.tier]}</strong>
    <div class="b-row"><small>Пополнения · ${fmt(r.total)} ★</small><b>${Math.floor(progress)}%</b></div>
    <progress max="100" value="${progress}"></progress>
    <small>${next?'До следующего уровня осталось '+fmt(next-r.total)+' ★':'Достигнут максимальный уровень'}</small>
    <details><summary>Все уровни и ставки</summary><small>Пополнения · Кешбек · Рейкбек</small>
    ${r.tiers.map(([s,c,k],i)=>`<div class="b-row b-event">${bNames[i]}<small>${fmt(s)} ★ · ${c}% · ${k}%</small></div>`).join('')}</details></div>
    ${Object.keys(bLabels).map(k=>`<div class="panel b-box"><div class="b-row"><div><b>${bLabels[k]}</b><span class="b-amount">${bNum(r.wallets[k][0])} ★</span></div>
    <button class="btn-main" id="b-${k}" onclick="loadBonus('${k}')">Забрать</button></div><small>${descriptions[k]}</small>
    ${k==='ref'?`<div class="b-row b-event">Приглашено / пополнили<b>${r.invited} / ${r.active}</b></div>
    <div class="b-row b-event">Пополнения друзей<b>${fmt(r.deposits)} ★</b></div>
    <div class="b-row b-event">Всего начислено<b>${bNum(r.earned)} ★</b></div>
    <small>Для новых игроков. Друг должен впервые запустить @ludebot по приглашению.</small>
    <div class="b-controls"><input id="bLink" aria-label="Ссылка приглашения" readonly><button class="btn-main" onclick="copyInvite()">Копировать</button></div>`:''}
    </div>`).join('')}
    <small class="b-muted">На баланс переводятся целые Stars. Дробная часть сохраняется. Кешбек учитывает ставки и призы, включая NFT, по ставке уровня последней игры за день. Рейкбек зависит от игры и шансов. Для слотов используется оценка по симуляции, для краша — расчёт при ×2. Если преимущества нет, рейкбек равен нулю.</small>`
  $('bLink').value=location.origin+'/assets/invite.html#'+r.code
  const offset=r.now-Date.now()/1000
  clearInterval(bTimer)
  function tick(){
    if(!bonusVisible()){clearInterval(bTimer);return}
    const now=Math.floor(Date.now()/1000+offset)
    if(now>=r.end){clearInterval(bTimer);loadBonus();return}
    for(const [k,[amount,ready]] of Object.entries(r.wallets)){
      const btn=$('b-'+k), n=ready-now
      btn.disabled=n>0||amount<1
      btn.textContent=n>0?[Math.floor(n/3600),Math.floor(n/60)%60,n%60].map(v=>String(v).padStart(2,'0')).join(':'):amount<1?'От 1 ★':'Забрать'
    }
  }
  bTimer=setInterval(tick,1000)
  tick()
}
async function copyInvite(){
  const el=$('bLink')
  try{await navigator.clipboard.writeText(el.value);toast('Ссылка скопирована')}
  catch{el.select();toast('Скопируйте выделенную ссылку')}
}
async function bonusAdmin(save=false){
  const el=$('bAdmin')
  const row=(name,values)=>`<div class="b-controls"><span>${name}</span>${values.map(v=>`<input type="number" min="0" required value="${v}">`).join('')}</div>`
  try{
    const data=[...el.querySelectorAll('.b-controls')].map(r=>[...r.querySelectorAll('input')].map(i=>i.valueAsNumber))
    const r=await api('/api/admin/bonus',save?{method:'POST',body:JSON.stringify({tiers:data.slice(0,5),ref:data[5]})}:{})
    if(!r?.tiers)throw Error()
    el.innerHTML='<b>Бонусы</b><small>Порог ★ / кешбек % / рейкбек %</small>'+r.tiers.map((t,i)=>row(bNames[i],t)).join('')+
      '<small>Первое / последующие пополнения, %</small>'+row('Рефералы',r.ref)+'<button class="btn-main b-all" onclick="bonusAdmin(true)">Сохранить бонусы</button>'
    if(save)toast('Настройки бонусов сохранены')
  }catch{toast('Проверьте пороги и проценты','err')}
}
