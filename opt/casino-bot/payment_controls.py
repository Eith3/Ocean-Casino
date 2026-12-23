"""Global payment gates shared by the app and bot. Use the caller's write transaction."""
KEYS = {'deposits':'pause_deposits', 'withdrawals':'pause_withdrawals'}


def install(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS keeper_held(
            deposit INTEGER PRIMARY KEY, tx TEXT UNIQUE NOT NULL, peer TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS payment_changes(
            id INTEGER PRIMARY KEY, ts INTEGER, actor INTEGER, operation TEXT, paused INTEGER);
    """)


def paused(db, operation):
    return bool(db.execute("SELECT 1 FROM settings WHERE key=? AND value='1'",
                           (KEYS[operation],)).fetchone())


def state(db):
    values = dict(db.execute("SELECT key,value FROM settings WHERE key IN ('pause_deposits','pause_withdrawals')"))
    return {op:values.get(key)=='1' for op,key in KEYS.items()}


def change(db, operation, value, actor, ts):
    if paused(db, operation) != value:
        db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                   (KEYS[operation],str(int(value))))
        db.execute("INSERT INTO payment_changes(ts,actor,operation,paused) VALUES(?,?,?,?)",
                   (ts,actor,operation,value))
    return state(db)


def set_order_status(db, oid, previous, status):
    if status in ('approved','processing') and paused(db,'withdrawals'):
        return 'withdrawals_paused'
    if not db.execute("UPDATE withdraw_orders SET status=? WHERE id=? AND status=?",
                      (status,oid,previous)).rowcount:
        return 'already'
    return 'ok'
