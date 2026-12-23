"""Read-only player dashboard and admin-only support operations."""
from aiohttp import web
import bonuses
import casino_staff as staff


def moderator(cb,uid):
    return bool(uid and uid!=staff.GUEST and not cb.is_blocked(uid) and
                cb.conn.execute('SELECT 1 FROM moderators WHERE uid=?',(uid,)).fetchone())


def result(**data):
    return web.json_response(dict(ok=True,**data),headers={'Cache-Control':'no-store'})


def number(n):
    if not str(n).isdecimal() or not 0<int(n)<2**63:
        raise web.HTTPBadRequest()
    return int(n)


def mount(app,cb,auth):
    def guard(req,admin=False):
        uid=auth(req)
        if not uid:
            raise web.HTTPUnauthorized()
        if uid==staff.GUEST or cb.is_blocked(uid) or not (cb.is_admin(uid) or (not admin and moderator(cb,uid))):
            raise web.HTTPForbidden()
        return uid

    async def users(req):
        guard(req)
        q=req.query.get('q','').strip().lstrip('@')[:80]
        page=number(req.query.get('page','1'))
        if page>100000:
            raise web.HTTPBadRequest()
        rows=cb.conn.execute("""SELECT p.user_id,p.name,p.nick,p.balance,p.blocked,m.uid IS NOT NULL AS moderator
            FROM players p LEFT JOIN moderators m ON m.uid=p.user_id WHERE p.user_id<>? AND
            (p.user_id=? OR instr(lower(p.nick),lower(?)) OR instr(lower(p.name),lower(?)) OR ?='')
            ORDER BY p.created DESC,p.user_id LIMIT 31 OFFSET ?""",(staff.GUEST,q,q,q,q,(page-1)*30)).fetchall()
        return result(users=[dict(r) for r in rows[:30]],more=len(rows)>30)

    async def detail(req):
        actor=guard(req)
        uid=number(req.query.get('uid'))
        db=cb.conn
        p=db.execute("""SELECT user_id,nick,name,balance,blocked,freeze_dep,freeze_wd,created,games_played,
            games_won,earned_total,lost_total FROM players WHERE user_id=? AND user_id<>?""",(uid,staff.GUEST)).fetchone()
        if not p:
            raise web.HTTPNotFound()
        def rows(sql):
            return [dict(r) for r in db.execute(sql,(uid,))]
        def gifts(items):
            for r in items:
                if r.get('gid'):
                    r['gift']=cb.gift_display_name(r.pop('gid'))
            return items
        games=rows("""SELECT game,count(*) rounds,sum(bet) stake,sum(result) payout,
                  sum(result>bet) profit,sum(result=bet) even FROM bets WHERE user_id=? GROUP BY game ORDER BY rounds DESC""")
        inv=gifts(rows("""SELECT item gid,count FROM visible_inventory WHERE user_id=? AND count>0 ORDER BY count DESC"""))
        totals=dict(db.execute("""SELECT
            (SELECT COALESCE(sum(rub),0) FROM deposits WHERE user_id=?1 AND status='done') deposits,
            (SELECT COALESCE(sum(amount),0) FROM star_withdrawals WHERE user_id=?1 AND status='sent') withdrawals,
            (SELECT count(*) FROM withdraw_orders WHERE user_id=?1 AND status='sent') nft_out,
            (SELECT count(*) FROM nft_receipts WHERE recipient=?1 AND state='credited') nft_in,
            (SELECT count(*) FROM bonus_profile WHERE inviter=?1) invited,
            (SELECT COALESCE(max(tier),0) FROM bonus_profile WHERE uid=?1) tier""",(uid,)).fetchone())
        wallets=rows("""SELECT kind,amount/1000000.0 stars FROM bonus_wallet WHERE uid=?""")
        return result(player=dict(p),admin=cb.is_admin(actor),moderator=bool(db.execute(
            'SELECT 1 FROM moderators WHERE uid=?',(uid,)).fetchone()),protected=cb.is_admin(uid),
            games=games,inventory=inv,totals=totals,wallets=wallets)

    async def events(req):
        guard(req)
        uid=number(req.query.get('uid'))
        page=number(req.query.get('page','1'))
        if page>100000:
            raise web.HTTPBadRequest()
        query={
            'games':"SELECT id,ts,game,bet,result FROM bets WHERE user_id=?1",
            'balance':"SELECT id,ts,delta,total FROM balance_history WHERE uid=?1",
            'operations':"""SELECT id,created ts,'Ввод Stars' op,rub amount,status,NULL gid,NULL serial FROM deposits WHERE user_id=?1
                UNION ALL SELECT id,created,'Вывод Stars',amount,status,NULL,NULL FROM star_withdrawals WHERE user_id=?1
                UNION ALL SELECT id,created,'Вывод NFT',NULL,status,gift_id,NULL FROM withdraw_orders WHERE user_id=?1
                UNION ALL SELECT id,created,'Ввод NFT',NULL,state,gid,serial FROM nft_receipts WHERE gid NOT IN (SELECT gift_id FROM hidden_gifts) AND (recipient=?1 OR (state='review' AND sender=?1))
                UNION ALL SELECT id,ts,'Продажа NFT',amount,'credited',NULL,NULL FROM prize_sales WHERE uid=?1
                UNION ALL SELECT id,ts,'Бонус · '||kind,-amount/1000000.0,'credited',NULL,NULL FROM bonus_ledger WHERE uid=?1 AND amount<0"""
        }.get(req.query.get('kind'))
        if not query:
            raise web.HTTPBadRequest()
        events=[dict(r) for r in cb.conn.execute(query+' ORDER BY ts DESC,id DESC LIMIT 26 OFFSET ?2',(uid,(page-1)*25))]
        for r in events:
            if r.get('gid'):
                r['gift']=cb.gift_display_name(r.pop('gid'))
        return result(events=events[:25],more=len(events)>25)

    async def manage(req):
        actor=guard(req,True)
        view=req.match_info['view']
        if req.method=='GET':
            if view=='roles':
                data=cb.conn.execute("""SELECT m.uid,p.name,p.nick,m.created FROM moderators m
                    JOIN players p ON p.user_id=m.uid ORDER BY m.created DESC""")
                return result(items=list(map(dict,data)))
            page=number(req.query.get('page','1'))
            if page>100000:
                raise web.HTTPBadRequest()
            closed=int(req.query.get('closed')=='1')
            data=cb.conn.execute("""SELECT t.*,p.nick,p.user_id IS NOT NULL AS registered,
                CASE WHEN n.sent IS NOT NULL THEN 'Отправлено' WHEN n.attempts>=6 THEN 'Ошибка отправки'
                ELSE 'В очереди' END delivery FROM help_tickets t LEFT JOIN players p ON p.user_id=t.uid
                LEFT JOIN notices n ON n.id=t.notice
                WHERE (t.closed IS NOT NULL)=? ORDER BY t.id DESC LIMIT 16 OFFSET ?""",(closed,(page-1)*15)).fetchall()
            return result(items=list(map(dict,data[:15])),more=len(data)>15)
        data=await req.json()
        if not isinstance(data,dict):
            raise web.HTTPBadRequest()
        with bonuses.write(cb.DB_PATH) as db:
            if not cb.is_admin(actor) or cb.is_blocked(actor):
                raise web.HTTPForbidden()
            ts=cb.now()
            if view=='roles':
                uid=number(data.get('uid'))
                enable=data.get('enabled')
                p=db.execute('SELECT blocked FROM players WHERE user_id=?',(uid,)).fetchone()
                if not p or type(enable)!=bool or uid==staff.GUEST or (enable and (cb.is_admin(uid) or p[0])):
                    raise web.HTTPBadRequest()
                if enable:
                    changed=db.execute('INSERT OR IGNORE INTO moderators VALUES(?,?,?)',(uid,actor,ts))
                else:
                    changed=db.execute('DELETE FROM moderators WHERE uid=?',(uid,))
                if changed.rowcount:
                    db.execute('INSERT INTO role_changes VALUES(?,?,?,?)',(actor,uid,enable,ts))
                    staff.enqueue(db,uid,'Тебе открыт доступ к модерации в профиле казино.' if enable else 'Доступ к модерации закрыт.')
            else:
                text=data.get('text')
                if not isinstance(text,str) or not 1<=len(text.strip())<=3000:
                    raise web.HTTPBadRequest()
                text=text.strip()
                if view=='tickets':
                    key=number(data.get('id'))
                    ticket=db.execute('SELECT uid FROM help_tickets WHERE id=? AND closed IS NULL',(key,)).fetchone()
                    if not ticket:
                        raise web.HTTPConflict()
                    notice=staff.enqueue(db,ticket[0],f'Ответ поддержки по обращению №{key}\n\n{text}\n\nНовое обращение — /support')
                    db.execute('UPDATE help_tickets SET closed=?,actor=?,answer=?,notice=? WHERE id=?',(ts,actor,text,notice,key))
                else:
                    uid=number(data.get('uid'))
                    if uid==staff.GUEST or not db.execute('SELECT 1 FROM players WHERE user_id=?',(uid,)).fetchone():
                        raise web.HTTPBadRequest()
                    staff.enqueue(db,uid,'Сообщение администрации Ocean Casino\n\n'+text)
        return result()

    for name,handler in [('users',users),('player',detail),('events',events)]:
        app.router.add_get('/api/staff/'+name,handler)
    app.router.add_get('/api/staff/{view:roles|tickets}',manage)
    app.router.add_post('/api/staff/{view:roles|tickets}',manage)
    app.router.add_post('/api/admin/{view:message}',manage)
