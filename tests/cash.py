import os,sys,time,tempfile,asyncio,re,sqlite3,shutil
from pathlib import Path
from unittest.mock import patch,AsyncMock
from aiohttp.test_utils import TestClient,TestServer
from aiogram.types import Update
from aiogram import Bot
root=Path(__file__).resolve().parents[1]/'opt'
tmp=tempfile.TemporaryDirectory()
base=Path(tmp.name)
for folder in ('casino-app','casino-bot'):
 d=base/folder
 d.mkdir()
 for p in (root/folder).glob('*.py'):
  s=p.read_text().replace('/opt/casino-',str(base)+'/casino-')
  s=re.sub(r'^BOT_TOKEN = .*$', 'BOT_TOKEN = "123456:example"', s,flags=re.M)
  (d/p.name).write_text(s)
static=base/'casino-app/static'
shutil.copytree(root/'casino-app/static',static)
(base/'casino-app/authbot.json').write_text('{"token":"123456:example","admin_id":100,"stock_owner_id":999,"app_url":"https://example.org"}')
sys.path.insert(0,str(base/'casino-app'))
with patch('aiohttp.web.run_app'):
 import server as sv
cb=sv.cb
assert cb.DB_PATH==str(base/'casino-bot/casino.db')
db=cb.conn
import casino_staff
cb.nft_deposits.install(db)
casino_staff.install(db)
sv.app.on_startup.clear()
cb.is_admin=lambda x:x==100
cb.ADMIN_ID=100
cb.tg_api_bot=lambda *a,**kw: (_ for _ in ()).throw(RuntimeError('No network'))
sv.tg_raw=AsyncMock()
now=int(time.time())
for i in [100,200,300,400]:
 db.execute("INSERT INTO players(user_id,nick,name,balance,created) VALUES(?,?,?,?,?)",(i,'player'+str(i),'Игрок '+str(i),2000,now))
 db.execute("INSERT INTO app_tokens VALUES(?,?,?)",('local'+str(i),i,now+3600))
db.commit()
uid=300
with db:
 db.execute("UPDATE settings SET value=? WHERE key='nft_resumed_at'",(str(now-1800),))
 db.execute("insert into gifts_catalog(gift_id,price_rub,emoji) values('123',100,'🎁')")
 db.execute("update players set freeze_dep=1 where user_id=400")
def gift(key,num,user=300,saved=True,ts=now-20):
 return dict(type='unique',owned_gift_id=key,can_be_transferred=True,is_saved=saved,
   send_date=ts,sender_user=dict(id=user,username='sample') if user else None,
   gift=dict(gift_id='123',base_name='Example',number=num))
import json
cb._keeper_cfg=lambda:{'address':'test'}
cb.keeper_resolve=lambda a: (_ for _ in ()).throw(AssertionError('unexpected Keeper'))
def sync():
 cb._apply_stock([gift('pause',10)],'list',time.time_ns())
def val(sql):return db.execute(sql).fetchone()[0]
async def run():
 async with TestClient(TestServer(sv.app)) as c:
  async def req(path,data=None,user=300,status=200):
   r=await c.request('POST' if data is not None else 'GET','/api/'+path,headers={'X-Token':'local'+str(user)},json=data)
   assert r.status==status,(path,r.status,await r.text())
   return await r.json()
  async def pause(op,flag,user=100,status=200,yes=True):
   return await req('admin/payments',dict(operation=op,paused=flag,confirmed=yes),user,status)
  await pause('deposits',True,300,403)
  await pause('withdrawals',True,100,400,False)
  await pause('deposits','false',100,400)
  await pause('other',True,100,400)
  assert (await req('deposit/create',dict(amount_stars=42)))['ok']
  assert (await pause('deposits',True))['payments']==dict(deposits=True,withdrawals=False)
  assert (await req('deposit/create',dict(amount_stars=3)))['error']=='deposits_paused'
  assert (await req('deposit/info'))['error']=='deposits_paused'
  assert (await req('payments/status'))['payments']==dict(deposits=True,withdrawals=False)
  sync();sync()
  assert not (await req('nft-deposits'))['ready']
  assert not cb.stock_catalog() and not cb.inv_count(300,'123')
  cb._keeper_api=lambda path:dict(items=[dict(type='in',coin='stars',status='done',id='tx1',amount='42',peer=dict(id=300))])
  assert cb._dep_credit_loop()==cb._dep_credit_loop()==0
  assert val('select count(*) from keeper_held')==1 and cb.get_player(300)['balance']==2000
  await pause('withdrawals',True)
  assert (await req('withdraw/stars',dict(address='demo',amount=1)))['error']=='withdrawals_paused'
  assert (await req('withdraw',dict(gift_id='123')))['error']=='withdrawals_paused'
  assert val('select count(*) from star_withdrawals')==val('select count(*) from withdraw_orders')==0
  assert (await pause('deposits',False))['payments']==dict(deposits=False,withdrawals=True)
  cb._keeper_api=lambda path:dict(items=[])
  assert cb._dep_credit_loop()==1 and cb._dep_credit_loop()==0
  assert cb.get_player(300)['balance']==2042
  sync();sync()
  assert cb.inv_count(300,'123')==1
  assert cb.order_withdraw(300,'123')=='withdrawals_paused'
  await pause('withdrawals',False)
  assert cb.order_withdraw(300,'123')=='ok'
  oid=val('select id from withdraw_orders')
  await pause('withdrawals',True)
  assert (await req('admin/withdrawals',dict(action='approve',id=oid),100,409))['error']=='withdrawals_paused'
  with cb.bonuses.write(cb.DB_PATH) as w:
   assert cb.payments.set_order_status(w,oid,'pending','approved')=='withdrawals_paused'
   w.execute("update withdraw_orders set status='approved'")
   assert cb.payments.set_order_status(w,oid,'approved','processing')=='withdrawals_paused'
  assert val('select status from withdraw_orders')=='approved'
  await pause('withdrawals',False)
  assert cb.user_flags(400)['freeze_dep']
  def race(addr):
   with cb.bonuses.write(cb.DB_PATH) as w:cb.payments.change(w,'withdrawals',True,100,now)
   return dict(id=300)
  cb.keeper_resolve=race
  assert cb.withdraw_stars(300,'test',1)['error']=='withdrawals_paused'
  assert cb.get_player(300)['balance']==2042
  await pause('withdrawals',False)
  print('OK gates, auth, race, queue, Keeper and NFT resume once, personal freeze')
  proc=await asyncio.create_subprocess_exec(os.getenv('BROWSER_PYTHON',sys.executable),str(Path(__file__).with_name('cashbrowser.py')),str(c.make_url('/')))
  assert await proc.wait()==0
asyncio.run(run())
