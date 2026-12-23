"""One Star upgrade settles in a single transaction, including bonuses."""
import re
import secrets

import bonuses

MIN_STAKE = 10
KEY = re.compile(r'[a-f0-9]{32}')


class Invalid(ValueError):
    pass


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS star_upgrades(
        uid INTEGER NOT NULL, request_id TEXT NOT NULL, stake INTEGER NOT NULL,
        target INTEGER NOT NULL, chance_ticks INTEGER NOT NULL, roll_ticks INTEGER NOT NULL,
        created INTEGER NOT NULL, PRIMARY KEY(uid,request_id))""")
    db.commit()


def rules(db, margin):
    setting = db.execute("SELECT value FROM settings WHERE key='max_win_cap'").fetchone()
    try:
        cap = int(setting[0]) if setting else 50000
    except (ValueError,TypeError):
        cap = 50000
    return dict(minimum=MIN_STAKE, maximum=min(cap,50000) if cap>0 else 50000,
                return_bp=round(margin*10000))


def payload(row):
    win = row['roll_ticks'] < row['chance_ticks']
    return dict(stake=row['stake'], target=row['target'], chance_ticks=row['chance_ticks'],
                roll_ticks=row['roll_ticks'], win=win, payout=row['target'] if win else 0,
                request_id=row['request_id'])


def lookup(db,uid,key):
    if not isinstance(key,str) or not KEY.fullmatch(key):
        raise Invalid('bad_request')
    return db.execute('SELECT * FROM star_upgrades WHERE uid=? AND request_id=?',(uid,key)).fetchone()


def play(db,uid,data,margin,ts):
    key,stake,target=data.get('request_id'),data.get('stake'),data.get('target')
    if type(stake) is not int or type(target) is not int:
        raise Invalid('amount')
    row=lookup(db,uid,key)
    if row:
        if (row['stake'],row['target']) != (stake,target):
            raise Invalid('request_conflict')
        return payload(row)
    cfg=rules(db,margin)
    if not cfg['minimum'] <= stake < target <= cfg['maximum']:
        raise Invalid('star_target')
    # One tick is 0.0001 percentage points. Use the same ticks for display and settlement.
    chance=cfg['return_bp']*100*stake//target
    if not 0 < chance < 1000000 or type(data.get('chance_ticks')) is not int or data['chance_ticks']!=chance:
        raise Invalid('price_changed')
    player=db.execute('SELECT balance,blocked FROM players WHERE user_id=?',(uid,)).fetchone()
    if not player or player['blocked']:
        raise Invalid('blocked')
    if player['balance'] < stake:
        raise Invalid('money')
    roll=secrets.randbelow(1000000)
    payout=target if roll<chance else 0
    db.execute("""INSERT INTO star_upgrades(uid,request_id,stake,target,chance_ticks,roll_ticks,created)
                  VALUES(?,?,?,?,?,?,?)""",(uid,key,stake,target,chance,roll,ts))
    if not db.execute("""UPDATE players SET balance=balance-?+?,lost_total=lost_total+?,
                     earned_total=earned_total+? WHERE user_id=? AND blocked=0 AND balance>=?""",
                     (stake,payout,stake,payout,uid,stake)).rowcount:
        raise Invalid('money')
    bonuses.bet(db,uid,'upgrade_stars',stake,payout,
                f'{stake} → {target} ★ · {chance/10000:.4f}% · {roll/10000:.4f}',ts,
                edge=1-target*chance/(1000000*stake))
    return payload(lookup(db,uid,key))
