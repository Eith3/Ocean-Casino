"""Inbound NFTs. All writes except installation use the caller's stock transaction."""
import json
import time
import payment_controls as payments


def install(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS nft_receipts(
        id INTEGER PRIMARY KEY, owned TEXT UNIQUE NOT NULL, gid TEXT NOT NULL,
        serial INTEGER, sender INTEGER, nick TEXT, sent INTEGER, created INTEGER,
        state TEXT NOT NULL, reason TEXT, recipient INTEGER, reviewer INTEGER, resolved INTEGER);
    CREATE INDEX IF NOT EXISTS nft_serial ON nft_receipts(gid,serial);
    CREATE INDEX IF NOT EXISTS nft_history ON nft_receipts(recipient,id);
    """)
    with db:
        # Keep the original receipt history, but never auto-credit transfers
        # sent before automated deposits resumed, including previously hidden NFTs.
        db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('nft_resumed_at',?)",
                   (str(int(time.time())),))
        if db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('nft_cutover',?)",
                      (str(int(time.time())),)).rowcount:
            for owned,gid,raw in db.execute('SELECT owned_gift_id,gift_id,gift_json FROM gift_stock_items'):
                try:
                    serial = positive(json.loads(raw)['gift']['number'])
                except (TypeError,KeyError,ValueError):
                    serial = None
                db.execute("INSERT INTO nft_receipts(owned,gid,serial,state) VALUES(?,?,?,'baseline')",
                           (owned,gid,serial))


def positive(x):
    s = str(x)
    return int(s) if s.isascii() and s.isdigit() and len(s)<=18 and int(s)>0 else None


def eligible(db,uid):
    return uid!=777000777 and db.execute('SELECT 1 FROM players WHERE user_id=? AND NOT COALESCE(blocked,0) '
                      'AND NOT COALESCE(freeze_dep,0)',(uid,)).fetchone() is not None


def priced(db,gid):
    return db.execute('SELECT 1 FROM visible_gifts WHERE gift_id=? AND '
                      'COALESCE(NULLIF(manual_price,0),price_rub)>0',(gid,)).fetchone()


def resolve(db,key,uid,actor,ts):
    row=db.execute("SELECT * FROM nft_receipts WHERE id=? AND state='review'",(key,)).fetchone()
    if not row:
        raise ValueError('Поступление уже обработано или не найдено')
    if uid and payments.paused(db,"deposits"):
        raise ValueError("Пополнение временно отключено")
    gid=row['gid']
    if uid and (not eligible(db,uid) or not priced(db,gid)):
        raise ValueError('Проверь ID игрока, ограничения пополнений и цену NFT')
    if db.execute("""SELECT 1 FROM nft_receipts r JOIN gift_stock_items s ON s.owned_gift_id=r.owned
        WHERE r.gid=? AND r.serial=? AND r.id<>? AND (s.status IN ('available','reserved')
        OR (s.status='missing' AND s.user_id IS NOT NULL))""",(gid,row['serial'],key)).fetchone():
        raise ValueError('Этот экземпляр уже есть на складе или в резерве')
    if not db.execute("""UPDATE gift_stock_items SET status=?,user_id=?,updated=?
            WHERE owned_gift_id=? AND gift_id=? AND status='review' AND user_id IS NULL""",
            ('reserved' if uid else 'available',uid,ts,row['owned'],gid)).rowcount:
        raise ValueError('Подарок сейчас недоступен')
    if uid:
        db.execute("""INSERT INTO inventory(user_id,item,count) VALUES(?,?,1)
                      ON CONFLICT(user_id,item) DO UPDATE SET count=count+1""",(uid,gid))
    db.execute('UPDATE nft_receipts SET state=?,recipient=?,reviewer=?,resolved=? WHERE id=?',
               ('credited' if uid else 'stock',uid,actor,ts,key))
    return gid


def needs_return_review(db,gid,serial,sent):
    """Only new ownership IDs reach this check. A withdrawn NFT may change hands
    outside the casino. The incoming sender determines the new reservation.
    """
    history=db.execute("""SELECT s.status,s.user_id,s.updated,r.state
        FROM nft_receipts r LEFT JOIN gift_stock_items s ON s.owned_gift_id=r.owned
        WHERE r.gid=? AND r.serial=? ORDER BY s.updated DESC,r.id DESC""",
        (gid,serial)).fetchall()
    if not history:
        return False
    # An outstanding claim, an active copy or an unexplained disappearance
    # cannot prove that the previous owner actually received this NFT.
    if any(r['state']=='review' or not (r['status']=='sent' or
           (r['status']=='missing' and r['user_id'] is None)) for r in history):
        return True
    latest=history[0]
    return (latest['status']!='sent' or latest['user_id'] is None or
            not latest['updated'] or sent<=latest['updated'] or
            (len(history)>1 and history[1]['updated']==latest['updated']))


def reconcile(db,ts,owner):
    cutoff=int(db.execute("SELECT value FROM settings WHERE key='nft_resumed_at'").fetchone()[0])
    paused=payments.paused(db,"deposits")
    changed=set()
    rows=db.execute("""SELECT s.*,r.state FROM gift_stock_items s LEFT JOIN nft_receipts r
        ON r.owned=s.owned_gift_id WHERE s.status='available' AND (r.state IS NULL OR r.state='review')""").fetchall()
    for row in rows:
        owned,gid=row['owned_gift_id'],row['gift_id']
        changed.add(gid)
        db.execute("UPDATE gift_stock_items SET status='review' WHERE owned_gift_id=?",(owned,))
        # A fresh stock sync retries unclaimed gifts after the pause.
        if paused or row['state']:
            continue
        g=json.loads(row['gift_json'])
        sender=g.get('sender_user') if isinstance(g.get('sender_user'),dict) else {}
        uid=positive(sender.get('id'))
        serial=positive(g['gift'].get('number'))
        sent=positive(g.get('send_date'))
        reason=''
        if not uid or uid==int(owner) or g.get('is_private') or sender.get('is_bot'):
            reason='Отправитель не подтверждён'
            uid=None
        elif not serial or not g.get('owned_gift_id') or g.get('can_be_transferred') is not True:
            reason='Неполные данные NFT'
        elif sent and sent<=cutoff:
            reason='Получен до включения автозачисления'
        elif not sent or sent>ts:
            reason='Проверь дату передачи'
        elif needs_return_review(db,gid,serial,sent):
            reason='Повторное поступление экземпляра'
        elif not eligible(db,uid) or not priced(db,gid):
            reason='Проверь игрока и цену NFT'
        key=db.execute("""INSERT INTO nft_receipts(owned,gid,serial,sender,nick,sent,created,state,reason)
            VALUES(?,?,?,?,?,?,?,'review',?)""",(owned,gid,serial,uid,
            str(sender.get('username') or '')[:64] if uid else '',sent,ts,reason)).lastrowid
        if not reason:
            resolve(db,key,uid,None,ts)
    return changed
