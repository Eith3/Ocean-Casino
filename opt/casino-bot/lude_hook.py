"""One-shot OceanGram webhook for the existing casino dispatcher."""
import asyncio, logging, secrets, time
from pathlib import Path
from aiohttp import web, ClientSession, ClientTimeout
from collections import deque
from types import SimpleNamespace

BASE='https://bizhook.example.org'
FLAG=Path('/opt/casino-bot/.business-hook-until')
PREFIX=BASE+'/ocean-business/'
LOG=logging.getLogger('casino.business')


class Receiver:
    def __init__(self, app):
        self.app=app
        self.header=secrets.token_urlsafe(32)
        self.path='/ocean-business/'+secrets.token_urlsafe(32)
        self.stop=asyncio.Event()
        self.seen=deque(maxlen=1024)
        self.pending=set()

    async def accept(self,request):
        header=request.headers.get('X-Telegram-Bot-Api-Secret-Token','')
        if not secrets.compare_digest(header.encode(),self.header.encode()):
            if not header:
                LOG.warning('Ocean webhook missing verification header; restoring polling')
                self.stop.set()
            raise web.HTTPForbidden()
        try:
            data=await request.json()
        except Exception:
            raise web.HTTPBadRequest()
        if not isinstance(data,dict) or not isinstance(data.get('update_id'),int):
            raise web.HTTPBadRequest()
        key=data['update_id']
        if key in self.seen:
            return web.Response(text='ok')
        if key in self.pending:
            raise web.HTTPServiceUnavailable()
        self.pending.add(key)
        try:
            await self.dispatch(data)
            self.seen.append(key)
        except Exception as exc:
            LOG.warning('Ocean webhook delivery failed (%s)',type(exc).__name__)
            self.stop.set()
            raise web.HTTPServiceUnavailable() from None
        finally:
            self.pending.discard(key)
        return web.Response(text='ok')

    async def dispatch(self,data):
        kind=next((k for k in self.app.BUSINESS_UPDATES if k in data),'other')
        LOG.info('Ocean webhook received type=%s',kind)
        if kind!='business_connection':
            await self.app.dp.feed_raw_update(self.app.bot,data)
            return
        b=data[kind]
        user=b.get('user') or {}
        uid=int(user.get('id') or 0)
        cid=b.get('id')
        enabled=b.get('is_enabled')
        if uid<=0 or not isinstance(cid,str) or not cid or type(enabled)!=bool:
            LOG.warning('Ocean webhook incomplete connection event')
            return
        if enabled and not await asyncio.to_thread(self.app._owner_matches,uid):
            LOG.warning('Ocean webhook owner mismatch')
            return
        # The fork may omit the optional chat metadata aiogram expects.
        event=SimpleNamespace(user=SimpleNamespace(id=uid,username=self.app.BUSINESS_OWNER_USERNAME),
                              id=cid,is_enabled=enabled)
        await self.app.on_casino_business_connection(event)
        if enabled:
            cfg=self.app._business_cfg()
            if cfg['owner_user_id']==uid and cfg['connection_id']==cid:
                LOG.info('Ocean webhook confirmed @dustw')
                self.stop.set()


async def run(app):
    if not FLAG.exists():
        return
    deadline=int(FLAG.read_text().strip())
    receiver=Receiver(app)
    url=BASE+receiver.path
    runner=None
    async def api(method,**params):
        reply=await asyncio.to_thread(app.tg_api_bot,app.BOT_TOKEN,method,**params)
        if not reply.get('ok'):
            raise RuntimeError('Ocean API refused webhook request')
        return reply['result']
    async def current():
        return (await api('getWebhookInfo')).get('url') or ''
    async def restore():
        for i in range(5):
            try:
                active=await current()
                if not active:
                    return
                if not active.startswith(PREFIX):
                    raise RuntimeError('Unexpected webhook')
                await api('deleteWebhook',drop_pending_updates=False)
                if not await current():
                    return
            except Exception as exc:
                LOG.error('Ocean webhook cleanup failed (%s)',type(exc).__name__)
            await asyncio.sleep(2)
        raise RuntimeError('Webhook cleanup requires retry')
    if (await api('getMe')).get('username','').lower()!='ludebot':
        raise RuntimeError('Unexpected bot')
    active=await current()
    if active and not active.startswith(PREFIX):
        raise RuntimeError('Different webhook is already set')
    if active:
        await restore()
    try:
        if time.time()>=deadline:
            return
        webapp=web.Application(client_max_size=2*1024*1024)
        nonce=secrets.token_hex(12)
        async def health(_):
            return web.Response(text=nonce)
        webapp.router.add_get('/casino-hook-ready',health)
        webapp.router.add_post(receiver.path,receiver.accept)
        runner=web.AppRunner(webapp,access_log=None,shutdown_timeout=40)
        await runner.setup()
        await web.TCPSite(runner,'127.0.0.1',8094).start()
        async with ClientSession(timeout=ClientTimeout(total=10)) as client:
            async with client.get(BASE+'/casino-hook-ready',allow_redirects=False) as r:
                if r.status!=200 or await r.text()!=nonce:
                    raise RuntimeError('Webhook route unavailable')
        await api('setWebhook',url=url,secret_token=receiver.header,
                  allowed_updates=app.BUSINESS_UPDATES,drop_pending_updates=False,max_connections=1)
        if await current()!=url:
            raise RuntimeError('Webhook registration not confirmed')
        LOG.info('Ocean webhook ready for @ludebot')
        try:
            await asyncio.wait_for(receiver.stop.wait(),timeout=max(0,deadline-time.time()))
        except asyncio.TimeoutError:
            LOG.info('Ocean webhook window ended')
    except Exception as exc:
        LOG.warning('Ocean webhook setup failed (%s)',type(exc).__name__)
    finally:
        try:
            await restore()
        finally:
            if runner:
                await runner.cleanup()
        FLAG.unlink(missing_ok=True)
        LOG.info('Ocean webhook off; returning to polling')
