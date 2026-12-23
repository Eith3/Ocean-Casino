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
def avail(gid,owned):
 db.execute("INSERT INTO gift_stock_items(owned_gift_id,gift_id,status,updated) VALUES(?,?,'available',?)",(owned,gid,now))
 cb._recount_stock_locked(gid)
 db.commit()
def deposit(gid,owned):
 avail(gid,owned)
 assert cb.stock_take(uid,gid)
 cb.inv_add(uid,gid)
def check(gid,n):
 assert cb.prize_sales.inventory(db,uid).get(gid,0)==n
def state(owned):return db.execute('select status from gift_stock_items where owned_gift_id=?',(owned,)).fetchone()[0]
def balance():return cb.get_player(uid)['balance']
with db:
 db.executemany("INSERT OR REPLACE INTO settings VALUES(?,?)",[('stock_synced_at',str(now)),('business_stock_ready','1')])
 db.executemany("INSERT OR REPLACE INTO gifts_catalog(gift_id,price_rub,emoji) VALUES(?,?,'🎁')",[('1',50),('2',100),('3',150),('4',240),('5',90000)])
deposit('1','external')
assert cb.sell_item(uid,'1')=='not_prize' and balance()==2000
avail('1','case')
with patch.object(cb,'pick_gift_in_range',return_value=dict(gift_id='1',price_rub=50)),patch.object(cb.random,'random',return_value=.9):
 assert cb.open_case(uid,'starter')[0]=='ok'
check('1',1)
assert cb.inv_count(uid,'1')==2
assert cb.stock_reserved(uid,'1')['owned_gift_id']=='external'
with db:
 db.execute("UPDATE gift_stock_items SET status='missing' WHERE owned_gift_id='case'")
check('1',0)
with db:
 db.execute("UPDATE gift_stock_items SET status='reserved' WHERE owned_gift_id='case'")
check('1',1)
print('OK mixed and resync')
async def run():
 async with TestClient(TestServer(sv.app)) as client:
  h={'X-Token':'local300'}
  async def sell(gid):
   return await (await client.post('/api/sell',headers=h,json={'gift_id':gid,'origin':'case'})).json()
  assert (await client.post('/api/sell',json={})).status==401
  if 'ui' in sys.argv:
   proc=await asyncio.create_subprocess_exec(os.getenv('BROWSER_PYTHON',sys.executable),str(Path(__file__).with_name('browser.py')),str(client.make_url('/')))
   assert not await proc.wait()
  sales=await asyncio.gather(sell('1'),sell('1'))
  assert sum(r['ok'] for r in sales)==1 and balance()==1950
  assert state('case')=='available' and state('external')=='reserved'
  assert (await sell('1'))['error']=='not_prize'
  assert cb.inv_count(uid,'1')==1
  assert cb.order_withdraw(uid,'1')=='ok'
  assert (await sell('1'))['error']=='nft_busy'
  with db:db.execute("update withdraw_orders set status='declined'")
  print('OK sell API duplicate requests, fake origin, withdrawal')
asyncio.run(run())
deposit('2','second_external')
avail('2','new_target')
res=cb.upgrade_begin(uid,'1','2')
assert res['ok'],res
assert cb.sell_item(uid,'2')=='nft_busy'
with patch.object(cb,'fair_roll',return_value=0):
 assert cb.upgrade_finish(uid,res['round_id'])['win']
check('2',1)
assert cb.sell_item(uid,'2')=='ok:100'
assert state('second_external')=='reserved' and state('new_target')=='available'
check('2',0)
assert cb.sell_item(uid,'2')=='not_prize'
avail('3','lose_target')
res=cb.upgrade_begin(uid,'2','3')
with patch.object(cb,'fair_roll',return_value=99):
 assert not cb.upgrade_finish(uid,res['round_id'])['win']
check('3',0)
print('OK upgrade win, loss, same collection')
for i in range(4):deposit('1','forge-input'+str(i))
avail('4','forge-target')
with cb.bonuses.write(cb.DB_PATH) as c:
 q=cb.forge.quote(c,uid,['1']*4,now)
 with patch.object(cb.forge.secrets,'randbelow',return_value=0):
  prize=cb.forge.craft(c,uid,q['key'],now)
check(prize,1)
assert cb.sell_item(uid,prize).startswith('ok:')
assert cb.sell_item(uid,prize)=='not_prize'
print('OK forge')
avail('5','cap')
owned=cb.stock_take(uid,'5',identify=True)
cb.award_prize(uid,'5',owned,'case')
b=balance()
assert cb.sell_item(uid,'5')=='ok:50000' and balance()==b+50000
deposit('5','unrelated')
assert cb.sell_item(uid,'5')=='not_prize'
assert db.execute('select count(*) from prize_sales').fetchone()[0]==4
print('OK cap, reused NFT cannot be resold')
deposit('3','external-scratch')
avail('3','scratch')
with patch.object(cb,'scratch_pool',return_value=[('3','common',150,1.0)]):
 assert cb.scratch_card(uid)['gift']['gift_id']=='3'
check('3',1)
assert cb.inv_count(uid,'3')==2
won=db.execute("select owned,origin from sale_prizes where uid=? and gid='3'",(uid,)).fetchone()
assert won['origin']=='scratch' and won['owned']!='external-scratch'
b=balance()
assert cb.sell_item(uid,'3')=='ok:150' and balance()==b+150
assert state(won['owned'])=='available' and state('external-scratch')=='reserved'
assert cb.inv_count(uid,'3')==1 and cb.sell_item(uid,'3')=='not_prize'
with patch.object(cb,'scratch_pool',return_value=[]):
 assert cb.scratch_card(uid)['gift'] is None
with patch.object(cb,'scratch_pool',return_value=[('999','rare',250,1.0)]):
 assert cb.scratch_card(uid)['gift'] is None
check('3',0)
check('999',0)
print('OK scratch sale, deposit isolation, duplicate sale, empty and missing prizes')
with cb.bonuses.write(cb.DB_PATH) as c:
 cb.admin_inventory(c,uid,'2',1)
assert cb.sell_item(uid,'2')=='not_prize'
with patch.object(cb.random,'random',return_value=0):
 assert cb.upgrade(uid,'2',2.4).startswith('ok:')
check('4',1)
assert cb.sell_item(uid,'4').startswith('ok:')
print('OK scratch, admin and classic upgrade')
