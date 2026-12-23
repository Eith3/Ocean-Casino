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
gifts=[gift('one',1),gift('two',2,saved=False),gift('old',3,ts=now-3600),gift('anon',4,None),gift('frozen',5,400),gift('other',6,555),gift('blocked',7),gift('guest',8,777000777)]
gifts[6]['can_be_transferred']=False
def sync():
 assert cb._apply_stock(gifts,'list',time.time_ns())==0
def count(q):
 return db.execute(q).fetchone()[0]
async def run():
 async with TestClient(TestServer(sv.app)) as client:
  async def history(user,path='/api/nft-deposits'):
   r=await client.get(path,headers={'X-Token':'local'+str(user)})
   assert r.status==200
   return await r.json()
  for i in range(2):
   sync()
   assert cb.inv_count(uid,'123')==2
   assert count("select count(*) from gift_stock_items where status='reserved' and user_id=300")==2
   assert count("select count(*) from nft_receipts where state='review'")==5
   assert count("select count(*) from notices where uid=300")==2
   assert not cb.stock_catalog()
   assert cb.sell_item(uid,'123')=='not_prize'
   assert cb.get_player(uid)['balance']==2000
   assert not cb.prize_sales.inventory(db,uid)
   assert (await history(300))['ready']
   assert not (await history(400))['ready']
   assert not (await history(200))['items']
   assert len((await history(100,'/api/admin/nft-deposits'))['items'])==5
   cb.nft_deposits.install(db)
   gifts[0]['is_saved']=False
  print('OK Save/Unsave, existing gifts, review, repeat sync, no Stars, sale blocked, notification, admin, frozen')
  assert cb.order_withdraw(uid,'123')=='ok'
  gifts.pop(0)
  with db:
   db.execute("update gift_stock_items set status='sent',updated=? where owned_gift_id='one'",(now-5,))
   db.execute("update inventory set count=count-1 where user_id=300")
   db.execute("update withdraw_orders set status='sent'")
  gifts.append(gift('returned',1,user=200,ts=now))
  sync();sync()
  assert cb.inv_count(200,'123')==1 and cb.inv_count(300,'123')==1
  assert cb.sell_item(200,'123')=='not_prize'
  assert cb.stock_reserved(200,'123')['owned_gift_id']=='returned'
  assert count("select count(*) from notices where uid=200")==1
  print('OK return by a new sender')
  with patch.object(cb.bot.__class__,'send_message',AsyncMock(return_value=True)) as send:
   while await casino_staff.deliver(cb):pass
   assert send.await_count==count("select count(*) from notices")
  print('OK mock delivery')
asyncio.run(run())
