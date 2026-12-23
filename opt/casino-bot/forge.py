"""Four reserved inventory items -> one available NFT. No external transfers."""
from collections import Counter
import json
import secrets

import bonuses
import prize_sales


class Unavailable(Exception):
    pass


def install(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS forge_orders(
        id TEXT PRIMARY KEY, uid INTEGER NOT NULL, created INTEGER NOT NULL,
        plan TEXT NOT NULL, finished INTEGER, prize TEXT, retired TEXT, awarded TEXT);
    CREATE INDEX IF NOT EXISTS forge_user ON forge_orders(uid,finished);
    """)


def ready(db,ts):
    flags=dict(db.execute("SELECT key,value FROM settings WHERE key IN ('business_stock_ready','stock_synced_at')"))
    return flags.get('business_stock_ready')=='1' and 0<=ts-int(flags.get('stock_synced_at',0))<=180


def supplies(db,uid):
    # Do not consume copies earmarked for a withdrawal or a pending upgrade.
    rows=db.execute("""SELECT i.item,i.count,COALESCE(NULLIF(g.manual_price,0),g.price_rub),
        (SELECT COUNT(*) FROM gift_stock_items s WHERE s.gift_id=i.item AND s.user_id=i.user_id
         AND s.status='reserved'),
        (SELECT COUNT(*) FROM withdraw_orders o WHERE o.user_id=i.user_id AND o.gift_id=i.item
         AND o.status IN ('pending','approved','processing','uncertain','error')),
        (SELECT COUNT(*) FROM upgrade_rounds u WHERE u.user_id=i.user_id AND u.target=i.item
         AND u.status='pending')
        FROM visible_inventory i JOIN visible_gifts g ON g.gift_id=i.item WHERE i.user_id=? AND i.count>0""",(uid,))
    return {gid:(price,min(count,reserved)) for gid,count,price,reserved,orders,up in rows
            if price>0 and reserved>0 and not orders and not up}


def plan(db,uid,items,ts):
    if not isinstance(items,list) or len(items)!=4 or any(type(i)!=str or len(i)>64 for i in items):
        raise Unavailable('four')
    if not ready(db,ts):
        raise Unavailable('offline')
    stock=supplies(db,uid)
    if any(n>stock.get(k,(0,0))[1] for k,n in Counter(items).items()):
        raise Unavailable('inventory')
    prices=[stock[i][0] for i in items]
    total=sum(prices)
    candidates=db.execute("""SELECT g.gift_id,COALESCE(NULLIF(g.manual_price,0),g.price_rub)
        FROM visible_gifts g WHERE g.remaining_count>0 AND EXISTS(
          SELECT 1 FROM gift_stock_items s WHERE s.gift_id=g.gift_id
          AND s.status='available' AND s.user_id IS NULL) ORDER BY g.gift_id""")
    normal,rare=[],[]
    for gid,price in candidates:
        if price<=max(prices) or price*10>total*13:
            continue
        (normal if price*10<=total*8 else rare).append((gid,price))
    if not normal:
        raise Unavailable('stock')
    rewards=[[*max(normal,key=lambda x:x[1]),80 if rare else 100]]
    if rare:
        rewards.append([*max(rare,key=lambda x:x[1]),20])
    return dict(items=sorted(items),total=total,fee=(total+9)//10,rewards=rewards)


def quote(db,uid,items,ts):
    data=plan(db,uid,items,ts)
    key=secrets.token_urlsafe(18)
    db.execute("DELETE FROM forge_orders WHERE finished IS NULL AND (uid=? OR created<?)",(uid,ts-90))
    db.execute("INSERT INTO forge_orders(id,uid,created,plan) VALUES(?,?,?,?)",
               (key,uid,ts,json.dumps(data)))
    return dict(data,key=key)


def craft(db,uid,key,ts):
    """Run within bonuses.write; any exception rolls back the full operation."""
    if not isinstance(key,str):
        raise Unavailable('quote')
    order=db.execute("SELECT * FROM forge_orders WHERE uid=? AND id=?",(uid,key)).fetchone()
    if not order:
        raise Unavailable('quote')
    if order['finished'] is not None:
        return order['prize']
    data=json.loads(order['plan'])
    if ts-order['created']>90 or data!=plan(db,uid,data['items'],ts):
        raise Unavailable('quote')
    fee=data['fee']
    if not db.execute("""UPDATE players SET balance=balance-?,lost_total=lost_total+?
        WHERE user_id=? AND blocked=0 AND balance>=?""",(fee,fee,uid,fee)).rowcount:
        raise Unavailable('money')
    prizes=data['rewards']
    gid,value,_=prizes[0 if secrets.randbelow(100)<prizes[0][2] else 1]
    awarded=db.execute("""SELECT owned_gift_id FROM gift_stock_items WHERE gift_id=? AND
        status='available' AND user_id IS NULL ORDER BY updated,owned_gift_id LIMIT 1""",(gid,)).fetchone()
    if not awarded:
        raise Unavailable('stock')
    db.execute("UPDATE gift_stock_items SET status='reserved',user_id=?,updated=? WHERE owned_gift_id=?",
               (uid,ts,awarded[0]))
    prize_sales.mark(db,uid,gid,awarded[0],"forge")
    retired=[]
    for item,n in Counter(data['items']).items():
        rows=db.execute("""SELECT owned_gift_id FROM gift_stock_items WHERE user_id=? AND
            gift_id=? AND status='reserved' ORDER BY EXISTS(
            SELECT 1 FROM sale_prizes p WHERE p.owned=gift_stock_items.owned_gift_id),updated,owned_gift_id LIMIT ?""",(uid,item,n)).fetchall()
        if len(rows)!=n or not db.execute("""UPDATE inventory SET count=count-?
             WHERE user_id=? AND item=? AND count>=?""",(n,uid,item,n)).rowcount:
            raise Unavailable('inventory')
        db.execute("DELETE FROM inventory WHERE user_id=? AND item=? AND count=0",(uid,item))
        for owned, in rows:
            retired.append(owned)
            db.execute("UPDATE gift_stock_items SET status='forged',user_id=NULL,updated=? WHERE owned_gift_id=?",
                       (ts,owned))
    db.execute("""INSERT INTO inventory(user_id,item,count) VALUES(?,?,1)
        ON CONFLICT(user_id,item) DO UPDATE SET count=count+1""",(uid,gid))
    for item in set(data['items']+[gid]):
        counts=dict(db.execute("SELECT status,count(*) FROM gift_stock_items WHERE gift_id=? GROUP BY status",(item,)))
        available,reserved=counts.get('available',0),counts.get('reserved',0)
        db.execute("UPDATE gifts_catalog SET remaining_count=?,reserved_count=?,remote_count=? WHERE gift_id=?",
                   (available,reserved,available+reserved,item))
    cost=data['total']+fee
    ev=sum(p*w for _,p,w in prizes)/100
    bonuses.bet(db,uid,'forge',cost,value,key,ts,1-ev/cost)
    db.execute("UPDATE forge_orders SET finished=?,prize=?,retired=?,awarded=? WHERE id=?",
               (ts,gid,json.dumps(retired),awarded[0],key))
    return gid
