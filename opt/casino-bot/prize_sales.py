"""Sale eligibility follows the current reservation, never a collection or sender."""

SOURCES = ('case', 'upgrade', 'forge', 'scratch')


def install(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS sale_prizes(
      owned TEXT PRIMARY KEY, uid INTEGER NOT NULL, gid TEXT NOT NULL, origin TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS sale_owner ON sale_prizes(uid,gid);
    CREATE TABLE IF NOT EXISTS prize_sales(
      id INTEGER PRIMARY KEY, uid INTEGER, gid TEXT, owned TEXT, origin TEXT, amount INTEGER, ts INTEGER);
    CREATE TRIGGER IF NOT EXISTS clear_sale_prize AFTER UPDATE ON gift_stock_items
    WHEN OLD.user_id IS NOT NULL AND (NEW.user_id IS NOT OLD.user_id OR NEW.gift_id<>OLD.gift_id
         OR NEW.status NOT IN ('reserved','missing'))
    BEGIN DELETE FROM sale_prizes WHERE owned=OLD.owned_gift_id; END;
    CREATE TRIGGER IF NOT EXISTS delete_sale_prize AFTER DELETE ON gift_stock_items
    BEGIN DELETE FROM sale_prizes WHERE owned=OLD.owned_gift_id; END;
    """)
    if 'target_owned' not in [r[1] for r in db.execute('PRAGMA table_info(upgrade_rounds)')]:
        db.execute('ALTER TABLE upgrade_rounds ADD COLUMN target_owned TEXT')
    db.commit()


def mark(db,uid,gid,owned,source):
    if source not in SOURCES:
        raise ValueError('invalid_prize_source')
    if not db.execute("""INSERT INTO sale_prizes(owned,uid,gid,origin)
         SELECT owned_gift_id,user_id,gift_id,? FROM gift_stock_items
         WHERE owned_gift_id=? AND user_id=? AND gift_id=? AND status IN ('reserved','missing')""",
         (source,owned,uid,gid)).rowcount:
        raise ValueError('no_stock')


def inventory(db,uid):
    return dict(db.execute("""SELECT p.gid,count(*) FROM sale_prizes p JOIN gift_stock_items s
        ON s.owned_gift_id=p.owned AND s.user_id=p.uid AND s.gift_id=p.gid
        WHERE p.uid=? AND s.status='reserved' GROUP BY p.gid""",(uid,)))


def sell(db,uid,gid,amount,ts):
    row=db.execute("""SELECT p.owned,p.origin FROM sale_prizes p JOIN gift_stock_items s
        ON s.owned_gift_id=p.owned AND s.user_id=p.uid AND s.gift_id=p.gid
        WHERE p.uid=? AND p.gid=? AND s.status='reserved' ORDER BY p.owned LIMIT 1""",(uid,gid)).fetchone()
    if not row:
        return 'not_prize'
    if not amount or amount<0:
        return 'no_item'
    if not db.execute('UPDATE inventory SET count=count-1 WHERE user_id=? AND item=? AND count>0',(uid,gid)).rowcount:
        return 'no_have'
    db.execute('DELETE FROM inventory WHERE user_id=? AND item=? AND count=0',(uid,gid))
    db.execute("""UPDATE gift_stock_items SET status='available',user_id=NULL,updated=?
                  WHERE owned_gift_id=?""",(ts,row['owned']))
    db.execute('UPDATE players SET balance=balance+?,earned_total=earned_total+? WHERE user_id=?',(amount,amount,uid))
    db.execute('INSERT INTO prize_sales(uid,gid,owned,origin,amount,ts) VALUES(?,?,?,?,?,?)',
               (uid,gid,row['owned'],row['origin'],amount,ts))
    return f'ok:{amount}'
