"""Ocean Casino rewards. Amounts in the ledger are millionths of a Star."""
import json
import secrets
import sqlite3
import time
from contextlib import contextmanager, closing

UNIT = 1_000_000
WAIT = {'cash': 86400, 'rake': 3600, 'ref': 0}
DEFAULT = {'tiers': [[0, 1, 5], [1000, 2, 10], [5000, 4, 15],
                     [15000, 7, 20], [50000, 10, 25]], 'ref': [15, 5]}


def midnight(t):
    return (t + 10800) // 86400 * 86400 - 10800


def install(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS bonus_profile(
        uid INTEGER PRIMARY KEY, code TEXT UNIQUE, inviter INTEGER CHECK(inviter<>uid),
        tier INTEGER NOT NULL DEFAULT 0);
    CREATE INDEX IF NOT EXISTS bonus_inviter ON bonus_profile(inviter);
    CREATE TABLE IF NOT EXISTS bonus_ref_events(
        seq INTEGER PRIMARY KEY, uid INTEGER NOT NULL, deposit INTEGER UNIQUE NOT NULL,
        total INTEGER NOT NULL, cutoff INTEGER NOT NULL, rate INTEGER NOT NULL, peak INTEGER);
    CREATE INDEX IF NOT EXISTS bonus_ref_order ON bonus_ref_events(uid,seq);
    CREATE INDEX IF NOT EXISTS bonus_ref_waiting ON bonus_ref_events(uid) WHERE peak IS NULL;
    CREATE TABLE IF NOT EXISTS bonus_days(
        uid INTEGER, day INTEGER, loss INTEGER, rate INTEGER,
        PRIMARY KEY(uid,day));
    CREATE INDEX IF NOT EXISTS bonus_due ON bonus_days(day);
    CREATE TABLE IF NOT EXISTS bonus_ledger(
        id INTEGER PRIMARY KEY, uid INTEGER, kind TEXT, source TEXT,
        amount INTEGER NOT NULL, ts INTEGER, UNIQUE(uid,kind,source));
    CREATE INDEX IF NOT EXISTS bonus_history ON bonus_ledger(uid,id);
    CREATE INDEX IF NOT EXISTS bonus_deposits ON deposits(user_id,status);
    CREATE TABLE IF NOT EXISTS bonus_wallet(
        uid INTEGER, kind TEXT, amount INTEGER DEFAULT 0, claimed INTEGER DEFAULT 0,
        PRIMARY KEY(uid,kind));
    CREATE TRIGGER IF NOT EXISTS bonus_post AFTER INSERT ON bonus_ledger BEGIN
        INSERT INTO bonus_wallet(uid,kind,amount,claimed)
        VALUES(NEW.uid,NEW.kind,NEW.amount,CASE WHEN NEW.amount<0 THEN NEW.ts ELSE 0 END)
        ON CONFLICT(uid,kind) DO UPDATE SET amount=amount+NEW.amount,
        claimed=MAX(claimed,excluded.claimed);
    END;
    """)


@contextmanager
def write(path):
    # Independent connections prevent polling threads committing partial payouts.
    with closing(sqlite3.connect(path, timeout=8)) as db:
        db.row_factory = sqlite3.Row
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield db


def config(db):
    row = db.execute("SELECT value FROM settings WHERE key='bonus_rules'").fetchone()
    return json.loads(row[0]) if row else DEFAULT


def configure(db, rules):
    tiers, ref = rules['tiers'], rules['ref']
    if (not isinstance(tiers, list) or len(tiers) != 5 or
            not isinstance(ref, list) or len(ref) != 2 or
            any(not isinstance(t, list) or len(t) != 3 for t in tiers) or
            any(type(v) != int or not 0 <= v <= 100 for v in ref + [v for t in tiers for v in t[1:]]) or
            any(type(t[0]) != int or not 0 <= t[0] <= 10**12 for t in tiers) or
            tiers[0][0] != 0 or any(a[0] >= b[0] for a,b in zip(tiers, tiers[1:]))):
        raise ValueError('rules')
    for uid, in db.execute("SELECT DISTINCT user_id FROM deposits WHERE status='done'").fetchall():
        level(db, uid, config(db))
        level(db, uid, rules)
    db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('bonus_rules',?)",
               (json.dumps({'tiers': tiers, 'ref': ref}),))


def level(db, uid, rules):
    total = db.execute("SELECT COALESCE(SUM(rub),0) FROM deposits WHERE user_id=? AND status='done'",
                       (uid,)).fetchone()[0]
    tier = max(i for i,t in enumerate(rules['tiers']) if total >= t[0])
    db.execute("""INSERT INTO bonus_profile(uid,tier) VALUES(?,?)
                  ON CONFLICT(uid) DO UPDATE SET tier=excluded.tier WHERE tier<excluded.tier""", (uid,tier))
    return total, db.execute("SELECT tier FROM bonus_profile WHERE uid=?", (uid,)).fetchone()[0]


def register(db, uid, name, nick, ts, code):
    new = db.execute("INSERT OR IGNORE INTO players(user_id,name,nick,created) VALUES(?,?,?,?)",
                     (uid,name,nick,ts)).rowcount
    if new and code:
        db.execute("""INSERT INTO bonus_profile(uid,inviter)
                      SELECT ?,uid FROM bonus_profile WHERE code=? AND uid<>?""", (uid,code,uid))


def post(db, uid, kind, source, amount, ts):
    if amount:
        db.execute("INSERT INTO bonus_ledger(uid,kind,source,amount,ts) VALUES(?,?,?,?,?)",
                   (uid,kind,source,amount,ts))


def reconcile(db, uid, ts):
    """Reward only growth beyond the highest net deposits already accounted for.
    Freeze the withdrawal cutoff at deposit time. Resolve pending transfers in order.
    """
    last = db.execute("""SELECT peak FROM bonus_ref_events WHERE uid=? AND peak IS NOT NULL
                         ORDER BY seq DESC LIMIT 1""",(uid,)).fetchone()
    peak = last[0] if last else 0
    events = db.execute("""SELECT seq,deposit,total,cutoff,rate FROM bonus_ref_events
                           WHERE uid=? AND peak IS NULL ORDER BY seq""",(uid,)).fetchall()
    parent = db.execute("SELECT inviter FROM bonus_profile WHERE uid=?", (uid,)).fetchone()[0]
    for seq,deposit,total,cutoff,rate in events:
        paid,pending = db.execute("""SELECT COALESCE(SUM(CASE WHEN status='sent' THEN amount ELSE 0 END),0),
            COUNT(CASE WHEN status='processing' THEN 1 END)
            FROM star_withdrawals WHERE user_id=? AND id<=?""",(uid,cutoff)).fetchone()
        if pending:
            break
        growth = max(0,total-paid-peak)
        peak += growth
        db.execute("UPDATE bonus_ref_events SET peak=? WHERE seq=?", (peak,seq))
        post(db,parent,'ref','deposit:'+str(deposit),growth*rate*10000,ts)


def credit(db, deposit, tx, peer, ts):
    if not tx or db.execute("SELECT 1 FROM deposits WHERE keeper_tx_id=?", (tx,)).fetchone():
        return False
    row = db.execute("SELECT user_id,rub FROM deposits WHERE id=? AND status='pending' AND COALESCE(keeper_tx_id,'')=''",
                     (deposit,)).fetchone()
    if not row:
        return False
    uid, amount = row
    if not db.execute("UPDATE players SET balance=balance+?,earned_total=earned_total+? WHERE user_id=?",
                      (amount,amount,uid)).rowcount:
        return False
    db.execute("""UPDATE deposits SET status='done',done_ts=?,keeper_tx_id=?,keeper_peer_id=?,
                  keeper_peer_name=? WHERE id=?""",
               (ts,tx,str(peer.get('id') or ''),str(peer.get('username') or peer.get('name') or ''),deposit))
    rules = config(db)
    total,_ = level(db,uid,rules)
    parent = db.execute("SELECT inviter FROM bonus_profile WHERE uid=?", (uid,)).fetchone()[0]
    if parent:
        repeat = db.execute("SELECT 1 FROM deposits WHERE user_id=? AND status='done' AND id<>?",
                            (uid,deposit)).fetchone()
        rate = rules['ref'][int(bool(repeat))]
        db.execute("""INSERT INTO bonus_ref_events(uid,deposit,total,cutoff,rate)
                      SELECT ?,?,?,COALESCE(MAX(id),0),? FROM star_withdrawals WHERE user_id=?""",
                   (uid,deposit,total,rate,uid))
        reconcile(db,uid,ts)
    return True


def bet(db, uid, game, stake, result, detail, ts, edge):
    bid = db.execute("INSERT INTO bets(user_id,game,bet,result,detail,ts) VALUES(?,?,?,?,?,?)",
                     (uid,game,stake,result,detail,ts)).lastrowid
    db.execute("UPDATE players SET games_played=games_played+1,games_won=games_won+? WHERE user_id=?",
               (int(result>stake if game in ("slots","slots2","forge") else result>0),uid))
    rules = config(db)
    _, tier = level(db,uid,rules)
    _, cash, rake = rules['tiers'][tier]
    db.execute("""INSERT INTO bonus_days VALUES(?,?,?,?) ON CONFLICT(uid,day)
                  DO UPDATE SET loss=loss+excluded.loss,rate=excluded.rate""",
               (uid,midnight(ts),stake-result,cash))
    post(db,uid,'rake','bet:'+str(bid),round(stake*max(0,min(1,edge))*rake*10000),ts)


def settle(db, ts):
    for uid, in db.execute("SELECT DISTINCT uid FROM bonus_ref_events WHERE peak IS NULL").fetchall():
        reconcile(db,uid,ts)
    end = midnight(ts)
    for uid,day,loss,rate in db.execute("SELECT * FROM bonus_days WHERE day<?", (end,)).fetchall():
        post(db,uid,'cash','day:'+str(day),max(0,loss)*rate*10000,day+86400)
    db.execute("DELETE FROM bonus_days WHERE day<?", (end,))


def claim(db, uid, kind, ts):
    settle(db,ts)
    row = db.execute("SELECT amount,claimed FROM bonus_wallet WHERE uid=? AND kind=?", (uid,kind)).fetchone()
    if not row or row[0]<UNIT or ts<row[1]+WAIT[kind]:
        return 0
    stars = row[0]//UNIT
    if not db.execute("UPDATE players SET balance=balance+? WHERE user_id=? AND blocked=0", (stars,uid)).rowcount:
        return 0
    post(db,uid,kind,None,-stars*UNIT,ts)
    return stars


def state(db, uid, ts, kind='', start=0, before=0):
    settle(db,ts)
    rules = config(db)
    total,tier = level(db,uid,rules)
    db.execute("UPDATE bonus_profile SET code=? WHERE uid=? AND code IS NULL",(secrets.token_urlsafe(12),uid))
    code = db.execute("SELECT code FROM bonus_profile WHERE uid=?",(uid,)).fetchone()[0]
    invited,active,deposits = db.execute("""SELECT COUNT(DISTINCT p.uid),COUNT(DISTINCT d.user_id),
        COALESCE(SUM(d.rub),0) FROM bonus_profile p LEFT JOIN deposits d
        ON p.uid=d.user_id AND d.status='done' WHERE p.inviter=?""",(uid,)).fetchone()
    earned = db.execute("SELECT COALESCE(SUM(amount),0) FROM bonus_ledger WHERE uid=? AND kind='ref' AND amount>0",
                        (uid,)).fetchone()[0]
    wallets = {k:[0,0] for k in WAIT}
    for k,n,last in db.execute("SELECT kind,amount,claimed FROM bonus_wallet WHERE uid=?",(uid,)):
        wallets[k] = [n/UNIT,last+WAIT[k] if last else 0]
    rows = db.execute("""SELECT id,kind,amount,ts FROM bonus_ledger WHERE uid=?
        AND (?='' OR kind=?) AND (?=0 OR ts BETWEEN ? AND ?)
        AND (?=0 OR id<?) ORDER BY id DESC LIMIT 21""",
        (uid,kind,kind,start,start,start+86399,before,before)).fetchall()
    today = db.execute("SELECT loss,rate FROM bonus_days WHERE uid=? AND day=?", (uid,midnight(ts))).fetchone()
    return dict(ok=True,now=ts,end=midnight(ts)+86400,tiers=rules['tiers'],tier=tier,total=total,
                pending=max(0,today[0])*today[1]/100 if today else 0,
                wallets=wallets,code=code,ref=rules['ref'],invited=invited,active=active,
                deposits=deposits,earned=earned/UNIT,more=rows[19][0] if len(rows)>20 else 0,
                history=[[r[1],r[2]/UNIT,r[3]] for r in rows[:20]])
