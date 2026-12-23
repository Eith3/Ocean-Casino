"""Private support, staff access and delivery of committed casino events."""
import asyncio
import logging
import secrets
from aiogram import F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
import bonuses

TOPICS = ['Пополнение', 'Вывод', 'Игра', 'Блокировка', 'Жалоба на игрока', 'Другое']
GUEST = 777000777


def install(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS moderators(uid INTEGER PRIMARY KEY, actor INTEGER, created INTEGER);
    CREATE TABLE IF NOT EXISTS role_changes(actor INTEGER,uid INTEGER,enabled INTEGER,ts INTEGER);
    CREATE TABLE IF NOT EXISTS help_drafts(uid INTEGER PRIMARY KEY,topic TEXT,body TEXT,ts INTEGER,revision TEXT);
    CREATE TABLE IF NOT EXISTS help_tickets(id INTEGER PRIMARY KEY,uid INTEGER,topic TEXT,body TEXT,
        created INTEGER,answer TEXT,actor INTEGER,closed INTEGER,notice INTEGER);
    CREATE INDEX IF NOT EXISTS help_person ON help_tickets(uid,created);
    CREATE TABLE IF NOT EXISTS notices(id INTEGER PRIMARY KEY,uid INTEGER NOT NULL,body TEXT,
        attempts INTEGER DEFAULT 0,due INTEGER DEFAULT 0,sent INTEGER);
    CREATE INDEX IF NOT EXISTS notice_due ON notices(sent,due);
    CREATE INDEX IF NOT EXISTS notice_recipient ON notices(uid,id) WHERE sent IS NULL;
    CREATE INDEX IF NOT EXISTS player_games ON bets(user_id,id);
    CREATE TABLE IF NOT EXISTS balance_history(id INTEGER PRIMARY KEY,uid INTEGER,delta INTEGER,total INTEGER,ts INTEGER);
    CREATE INDEX IF NOT EXISTS balance_owner ON balance_history(uid,id);
    CREATE TRIGGER IF NOT EXISTS staff_balance AFTER UPDATE OF balance ON players
    WHEN NEW.balance<>OLD.balance AND NEW.user_id<>777000777 BEGIN
        INSERT INTO balance_history(uid,delta,total,ts) VALUES(NEW.user_id,NEW.balance-OLD.balance,NEW.balance,strftime('%s','now'));
    END;
    """)
    def trigger(key, event, table, condition, message, uid='user_id'):
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS notice_{key} AFTER {event} ON {table}
            WHEN NEW.{uid}>0 AND NEW.{uid}<>{GUEST} AND ({condition})
            BEGIN INSERT INTO notices(uid,body) VALUES(NEW.{uid},{message}); END""")
    for field,label in [('blocked','Аккаунт'),('freeze_dep','Ввод средств'),('freeze_wd','Вывод средств')]:
        trigger(field,'UPDATE OF '+field,'players',f'COALESCE(OLD.{field},0)<>NEW.{field}',
                f"'{label} ' || CASE WHEN NEW.{field}=1 THEN 'заблокирован. Для обращения в поддержку отправь /support' ELSE 'разблокирован.' END")
    trigger('deposit','UPDATE OF status','deposits',"NEW.status='done' AND OLD.status IS NOT NEW.status",
            "'💳 Пополнение №'||NEW.id||' зачислено. +'||NEW.rub||' ⭐'")
    trigger('stars','UPDATE OF status,error','star_withdrawals',"""(NEW.status<>OLD.status AND NEW.status IN ('failed','sent'))
            OR (NEW.status='processing' AND NEW.error='status_unknown' AND OLD.error IS NOT NEW.error)""",
            """'Вывод №'||NEW.id||' · '||NEW.amount||' ⭐'||char(10)||CASE NEW.status
            WHEN 'sent' THEN 'Отправлено через Keeper.' WHEN 'failed' THEN 'Не выполнен. Stars возвращены на баланс.'
            ELSE 'Проверяем статус в Keeper. Не повторяй вывод.' END""")
    trigger('gift_request','INSERT','withdraw_orders',"NEW.status='pending'",
            "'📤 Заявка №'||NEW.id||' на вывод NFT принята.'")
    trigger('gift_status','UPDATE OF status','withdraw_orders',
            "NEW.status<>OLD.status AND NEW.status IN ('sent','declined','approved','error','uncertain')",
            """'Вывод NFT №'||NEW.id||' · '||CASE NEW.status WHEN 'sent' THEN 'Подарок отправлен.'
            WHEN 'approved' THEN 'Одобрено. Ожидай отправки.' WHEN 'declined' THEN 'Заявка отклонена.'
            WHEN 'error' THEN 'Ошибка отправки. Обратись в /support' ELSE 'Проверяем передачу. Не повторяй вывод.' END""")
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='nft_receipts'").fetchone():
        trigger('nft','UPDATE OF state','nft_receipts',"NEW.state='credited' AND OLD.state IS NOT NEW.state",
                "'🎁 NFT '||COALESCE('#'||NEW.serial,'')||' зачислен в инвентарь. Пополнение №'||NEW.id||'.'",'recipient')
    db.commit()


def enqueue(db,uid,body):
    return db.execute('INSERT INTO notices(uid,body) VALUES(?,?)',(uid,body)).lastrowid


async def deliver(cb):
    ts=cb.now()
    if not cb.conn.execute('SELECT 1 FROM notices WHERE sent IS NULL AND due<=? AND attempts<6 LIMIT 1',(ts,)).fetchone():
        return False
    with bonuses.write(cb.DB_PATH) as db:
        row=db.execute("""SELECT * FROM notices n WHERE sent IS NULL AND due<=? AND attempts<6
            AND NOT EXISTS(SELECT 1 FROM notices p WHERE p.uid=n.uid AND p.id<n.id AND p.sent IS NULL AND p.attempts<6)
            ORDER BY id LIMIT 1""",(ts,)).fetchone()
        if not row:
            return False
        db.execute('UPDATE notices SET attempts=attempts+1,due=? WHERE id=?',(ts+90,row['id']))
    try:
        await cb.bot.send_message(row['uid'],row['body'],parse_mode=None,disable_web_page_preview=True)
    except Exception as exc:
        logging.warning('Casino notice %s failed (%s)',row['id'],type(exc).__name__)
        with bonuses.write(cb.DB_PATH) as db:
            db.execute('UPDATE notices SET due=? WHERE id=?',(cb.now()+max(10*3**row['attempts'],getattr(exc,'retry_after',0)),row['id']))
    else:
        with bonuses.write(cb.DB_PATH) as db:
            db.execute('UPDATE notices SET sent=?,body=NULL WHERE id=?',(cb.now(),row['id']))
    return True


async def worker(cb):
    cleanup=0
    while True:
        try:
            if cb.now()>=cleanup:
                with bonuses.write(cb.DB_PATH) as db:
                    db.execute('DELETE FROM help_drafts WHERE ts<?',(cb.now()-1800,))
                cleanup=cb.now()+300
            await asyncio.sleep(.2 if await deliver(cb) else 2)
        except Exception as exc:
            logging.warning('Casino notice worker (%s)',type(exc).__name__)
            await asyncio.sleep(4)


def keyboard(rows):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t,callback_data='help:'+v)
                                                 for t,v in row] for row in rows])


def attach(cb):
    def reset(uid):
        cb._dep_wait.pop(uid,None)
        with bonuses.write(cb.DB_PATH) as db:
            db.execute('DELETE FROM help_drafts WHERE uid=?',(uid,))

    async def begin(m):
        reset(m.chat.id)
        opts=[(name,str(i)) for i,name in enumerate(TOPICS)]
        await m.answer('Поддержка Ocean Casino · 1/3\nВыбери тему обращения.',
                       reply_markup=keyboard([opts[i:i+2] for i in range(0,len(opts),2)]))

    cb.dp.message.register(begin,Command('support','report'),F.chat.type=='private')

    @cb.dp.callback_query(F.data.startswith('help:'))
    async def select(q):
        if not q.message or q.message.chat.type!='private' or q.message.chat.id!=q.from_user.id:
            return await q.answer()
        uid=q.from_user.id
        choice=q.data[5:]
        await q.answer()
        if choice=='menu':
            return await begin(q.message)
        if choice=='cancel':
            reset(uid)
            return await q.message.answer('Обращение отменено.')
        ts=cb.now()
        if choice in map(str,range(len(TOPICS))):
            topic=TOPICS[int(choice)]
            reset(uid)
            with bonuses.write(cb.DB_PATH) as db:
                db.execute("INSERT OR REPLACE INTO help_drafts VALUES(?,?,NULL,?,NULL)",(uid,topic,ts))
            return await q.message.answer(f'{topic} · 2/3\nОпиши проблему одним сообщением. Укажи примерное время, сумму или номер операции, если они известны. Для жалобы укажи ник игрока. Не отправляй пароли и коды входа.',
                                          reply_markup=keyboard([[('Отмена','cancel')]]))
        with bonuses.write(cb.DB_PATH) as db:
            row=db.execute('SELECT * FROM help_drafts WHERE uid=? AND ts>?',(uid,ts-1800)).fetchone()
            reply='Форма устарела. Начни заново через /support'
            if row and row['body'] and choice=='send'+row['revision']:
                if db.execute('SELECT count(*) FROM help_tickets WHERE uid=? AND created>?',(uid,ts-3600)).fetchone()[0]>=5:
                    reply='Уже отправлено 5 обращений за час. Попробуй позже.'
                else:
                    key=db.execute('INSERT INTO help_tickets(uid,topic,body,created) VALUES(?,?,?,?)',
                                   (uid,row['topic'],row['body'],ts)).lastrowid
                    db.execute('DELETE FROM help_drafts WHERE uid=?',(uid,))
                    enqueue(db,cb.ADMIN_ID,f"Обращение №{key} · {row['topic']}. Открой раздел «Поддержка» в админке.")
                    reply=f'Обращение №{key} принято. Ответ придёт в этот чат.'
        await q.message.answer(reply)

    def drafting(m):
        return (m.chat.type=='private' and m.from_user and not (m.text or '').startswith('/') and
                cb.conn.execute('SELECT 1 FROM help_drafts WHERE uid=? AND ts>?',(m.from_user.id,cb.now()-1800)).fetchone() is not None)

    @cb.dp.message(drafting)
    async def draft(m):
        body=(m.text or '').strip()
        if not 5<=len(body)<=2000:
            return await m.answer('Пришли текст от 5 до 2000 символов.')
        with bonuses.write(cb.DB_PATH) as db:
            row=db.execute('SELECT topic FROM help_drafts WHERE uid=?',(m.from_user.id,)).fetchone()
            if not row:
                return
            revision=secrets.token_hex(8)
            db.execute('UPDATE help_drafts SET body=?,ts=?,revision=? WHERE uid=?',(body,cb.now(),revision,m.from_user.id))
        await m.answer(f"{row[0]} · 3/3\n{body}\n\nПроверь текст. Для исправления пришли новый текст.",
                       parse_mode=None,reply_markup=keyboard([[('Отправить','send'+revision),('Отмена','cancel')]]))
    return begin
