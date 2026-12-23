(() => {
  const root=$('forgeBody');
  const id=n=>String(9000000000000000n+BigInt(n));
  const practice=Object.fromEntries([152,35,5,53].map(n=>[id(n),[25,1]]));
  const errors={stock:'Нет подходящего приза на складе. Измени набор.',inventory:'Инвентарь изменился. Обнови список.',money:'Недостаточно Stars.',quote:'Расчёт изменился или устарел. Проверь условия заново.',offline:'Склад временно недоступен.'};
  let demo=true,stock={},picked=[],offer,result,busy=false,message='',version=0,offline=false;
  const name=k=>esc(giftName(CATALOG.find(g=>String(g.gift_id)===k)));
  const pic=k=>`<img alt="" src="${gimg(k,true)}" onerror="this.hidden=true">`;
  const send=(path,data)=>api('/api/forge/'+path,{method:'POST',body:JSON.stringify(data)}).catch(()=>null);
  function paint(){
    const items=demo?practice:stock;
    const entries=Object.entries(items);
    const full=picked.length===4;
    root.innerHTML=`
      <div class="f-tabs"><button data-act="live" aria-pressed="${!demo}">Мои NFT</button><button data-act="demo" aria-pressed="${demo}">Бесплатное демо</button></div>
      <p>${offline?'Склад временно недоступен. ':''}${demo?'Демо · Все NFT и цены условные. Баланс не меняется.':'Для крафта подходят только NFT с подтверждённым резервом.'}</p>
      <div class="f-stage ${busy?'f-hit':''}">
      ${result?`<strong>${demo?'Демо · результат':'Получено в инвентарь'}</strong>${pic(result)}<b>${name(result)} · ${fmt(offer.rewards.find(r=>r[0]===result)[1])} ★</b>`:
        `<strong>Материалы · ${picked.length} / 4</strong><div class="f-grid">${Array.from({length:4},(_,i)=>`<button data-act="remove" data-i="${i}" aria-label="${picked[i]?'Убрать '+name(picked[i]):'Свободное место'}" ${picked[i]?'':'disabled'}>${picked[i]?pic(picked[i]):'+'}</button>`).join('')}</div>
        ${offer?`<div class="f-price">4 NFT на ${fmt(offer.total)} ★ + ${fmt(offer.fee)} ★ за крафт</div>
        <div class="f-prizes">${offer.rewards.map(([k,v,chance])=>`<div><strong>${chance}%</strong>${pic(k)}<b>${name(k)}</b><span>${fmt(v)} ★</span></div>`).join('')}</div>`:'<p>'+(full?'Возможные результаты':'Выбери четыре NFT внизу')+'</p>'}`}
      </div>
      ${message?`<p role="alert">${message}</p>`:''}
      ${result?'<button class="btn-main" data-act="reset">Новый крафт</button>':offer?`
        <p>${demo?'Будет показан один случайный результат.':'Четыре NFT и комиссия спишутся безвозвратно. Цена приза может быть ниже суммы затрат.'}</p>
        <button class="btn-main" data-act="craft" ${!demo&&S.balance<offer.fee?'disabled':''}>${busy?'Ковка…':demo?'Ковать бесплатно':S.balance<offer.fee?'Недостаточно Stars':'Обменять 4 NFT и списать '+fmt(offer.fee)+' ★'}</button>`:
        full?'<button class="btn-ghost" data-act="quote">Обновить расчёт</button>': '' }
      ${!result&&!full?`<div class="sec-label">${demo?'Демо-инвентарь':'Инвентарь'}</div><div class="f-grid">${entries.map(([k,[v,count]])=>{
        const left=count-picked.filter(x=>x===k).length;
        return `<button data-act="pick" data-id="${k}" ${left?'':'disabled'}>${pic(k)}<b>${name(k)}</b><span>${fmt(v)} ★ · ×${left}</span></button>`;
      }).join('')}</div>${entries.length?'':'<p>Нет доступных материалов.</p>'}${demo?'<button class="btn-ghost" data-act="all">Выбрать все четыре</button>':''}`:''}
      ${!demo&&!result?'<button class="btn-ghost" data-act="live">Обновить инвентарь</button>':''}
      <details><summary>Как работает кузница</summary>За четыре NFT и 10% их суммарной цены с округлением вверх ты получаешь один NFT дороже любого исходного. Из доступных выбираем самый дорогой до 80% суммы. Если есть второй вариант дороже 80% и до 130%, у самого дорогого из них шанс 20%. Иначе первый выдаётся со 100% вероятностью. Если первого нет, крафт закрыт. Расчёт действует 90 секунд.</details>`;
    if(busy)root.querySelectorAll('button').forEach(b=>b.disabled=true);
  }
  async function start(mode){
    if(busy)return;
    const seq=++version;
    picked=[];offer=result=null;message='';
    root.textContent='Загрузка инвентаря…';
    if(!CATALOG.length)await loadCatalog().catch(()=>{});
    const r=mode==='demo'?null:await api('/api/forge').catch(()=>null);
    if(seq!==version)return;
    if(mode!=='demo'){
      offline=!r?.ok;stock=r?.items||{};
    }
    demo=mode==='demo'||(mode==='auto'&&offline);
    paint();
  }
  async function quote(){
    const seq=++version;
    offer=null;message='';paint();
    const r=demo?{ok:true,fee:10,total:100,rewards:[[id(80),50,80],[id(120),100,20]]}:await send('quote',{items:picked});
    if(seq!==version)return;
    if(r?.ok)offer=r;
    else message=errors[r?.error]||'Не удалось получить расчёт.';
    paint();
  }
  async function craft(){
    if(!offer||result||busy)return;
    busy=true;message='';paint();
    const [r]=await Promise.all([demo?{ok:true,prize:offer.rewards[Math.random()<.8?0:1][0]}:send('craft',{key:offer.key}),
      new Promise(resolve=>setTimeout(resolve,Ocean.lite()?0:780))]);
    busy=false;
    if(r?.ok){
      result=r.prize;
      if(!demo)applyState(r);
    }else if(!r){
      message='Нет ответа. Повтори подтверждение того же расчёта или проверь инвентарь.';
    }else{
      offer=null;message=errors[r.error]||'Крафт недоступен.';
    }
    paint();
    if(result&&current==='forge')Ocean.celebrate(root.querySelector('.f-stage'),'#ffb643');
  }
  root.addEventListener('click',e=>{
    const b=e.target.closest('button');
    if(!b||busy||b.disabled)return;
    const action=b.dataset.act;
    if(['live','demo'].includes(action))return start(action);
    if(action==='reset')return start(demo?'demo':'live');
    if(action==='craft')return craft();
    if(action==='quote')return quote();
    ++version;offer=null;message='';
    if(action==='remove')picked.splice(Number(b.dataset.i),1);
    if(action==='pick'&&picked.length<4)picked.push(b.dataset.id);
    if(action==='all'&&demo)picked=Object.keys(practice);
    if(picked.length===4)return quote();
    paint();
  });
  enterHooks.forge=()=>start('auto');
})();
