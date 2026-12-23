#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OceanGram Casino Bot — рублёвое NFT-казино: кейсы, апгрейдер, рулетка, краш, слоты.
Предметы — реальные Telegram NFT-подарки, цены из getAvailableGifts OceanGram API."""
import asyncio
import bonuses
import bonus_edges
import spin_math
import forge
import prize_sales
import nft_deposits
import payment_controls as payments
import casino_staff
import sys as runtime_sys
import gzip
import hashlib
import json
import logging
import os
import random
import re
import secrets as _secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from aiogram import Bot, Dispatcher, F
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.filters import Command, CommandStart
from aiogram.types import BusinessConnection, Message, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo, CallbackQuery

API_BASE = "https://oceangram.pro"
with open("/opt/casino-app/authbot.json", encoding="utf-8") as _cfg_file:
    DEPLOY = json.load(_cfg_file)
BOT_TOKEN = DEPLOY["token"].strip()
if not BOT_TOKEN:
    raise RuntimeError("Configure /opt/casino-app/authbot.json before launch")
NOTIFY_TOKEN = BOT_TOKEN
DB_PATH = "/opt/casino-bot/casino.db"
GIFT_IMG_DIR = "/opt/casino-app/static/gifts"
ADMIN_ID = int(DEPLOY["admin_id"])
if ADMIN_ID <= 0 or ADMIN_ID == 777000777:
    raise RuntimeError("Configure the numeric owner ID")
# No nickname-based privilege grants on a new installation.
ADMIN_USERNAME_WHITELIST = set()
APP_URL = DEPLOY["app_url"].rstrip("/")
CUR = "⭐"
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

session = AiohttpSession(api=TelegramAPIServer.from_base(API_BASE))
bot = Bot(token=BOT_TOKEN, session=session)
dp = Dispatcher()

conn = sqlite3.connect(DB_PATH, check_same_thread=False)
conn.row_factory = sqlite3.Row
conn.executescript(
    """
    CREATE TABLE IF NOT EXISTS players(
        user_id INTEGER PRIMARY KEY, name TEXT, nick TEXT,
        balance INTEGER DEFAULT 0, blocked INTEGER DEFAULT 0,
        games_played INTEGER DEFAULT 0, games_won INTEGER DEFAULT 0,
        earned_total INTEGER DEFAULT 0, lost_total INTEGER DEFAULT 0,
        created INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS inventory(
        user_id INTEGER, item TEXT, count INTEGER DEFAULT 1,
        PRIMARY KEY(user_id, item));
    CREATE TABLE IF NOT EXISTS app_tokens(
        token TEXT PRIMARY KEY, user_id INTEGER, expires_at INTEGER);
    CREATE TABLE IF NOT EXISTS bets(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, game TEXT, bet INTEGER, result INTEGER,
        detail TEXT, ts INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS gifts_catalog(
        gift_id TEXT PRIMARY KEY, stars INTEGER, emoji TEXT,
        price_rub INTEGER DEFAULT 0, updated INTEGER DEFAULT 0,
        has_img INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE IF NOT EXISTS donations(owned_gift_id TEXT PRIMARY KEY, sender_id INTEGER, sender_username TEXT, sender_name TEXT, gift_title TEXT, gift_number INTEGER, chips INTEGER, ts INTEGER);
    CREATE TABLE IF NOT EXISTS upgrade_rounds(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, stake TEXT, target TEXT, stake_price INTEGER, target_price INTEGER, chance REAL, server_seed TEXT, server_hash TEXT, client_seed TEXT, status TEXT DEFAULT 'pending', win INTEGER, roll REAL, ts INTEGER, settled_ts INTEGER);
    CREATE TABLE IF NOT EXISTS withdraw_orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, gift_id TEXT, price_rub INTEGER,
        status TEXT DEFAULT 'pending', created INTEGER DEFAULT 0, sent INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS auth_requests(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, nick TEXT, code TEXT,
        status TEXT DEFAULT 'pending', token TEXT,
        created INTEGER DEFAULT 0, expires_at INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS gift_stock_items(
        owned_gift_id TEXT PRIMARY KEY,
        gift_id TEXT NOT NULL,
        user_id INTEGER,
        status TEXT NOT NULL DEFAULT 'available',
        gift_json TEXT NOT NULL DEFAULT '{}',
        updated INTEGER DEFAULT 0);
    CREATE INDEX IF NOT EXISTS idx_gift_stock_available
        ON gift_stock_items(gift_id, status, user_id);
    """
)
# Каждое изменение схемы независимо: duplicate column в одном ALTER не должен
# мешать добавлению остальных полей на свежей или старой базе.
for _ddl in (
    "ALTER TABLE gifts_catalog ADD COLUMN has_img INTEGER DEFAULT 0",
    "ALTER TABLE gifts_catalog ADD COLUMN total_count INTEGER DEFAULT 0",
    "ALTER TABLE players ADD COLUMN freeze_dep INTEGER DEFAULT 0",
    "ALTER TABLE players ADD COLUMN freeze_wd INTEGER DEFAULT 0",
    "ALTER TABLE players ADD COLUMN win_chance REAL DEFAULT 100",
    "ALTER TABLE players ADD COLUMN keeper_address TEXT DEFAULT ''",
):
    try:
        conn.execute(_ddl)
        conn.commit()
    except sqlite3.OperationalError:
        pass
conn.execute("CREATE TABLE IF NOT EXISTS gifts_market(gift_id TEXT PRIMARY KEY, slug TEXT, name TEXT, floor_gram REAL DEFAULT 0, floor_usd REAL DEFAULT 0, price_rub INTEGER DEFAULT 0, ts INTEGER DEFAULT 0)")
for _ddl in (
    "ALTER TABLE gifts_catalog ADD COLUMN remaining_count INTEGER DEFAULT 0",
    "ALTER TABLE gifts_catalog ADD COLUMN manual_price INTEGER DEFAULT 0",
    "ALTER TABLE gifts_catalog ADD COLUMN remote_count INTEGER DEFAULT 0",
    "ALTER TABLE gifts_catalog ADD COLUMN reserved_count INTEGER DEFAULT 0",
    "ALTER TABLE gifts_catalog ADD COLUMN appearance TEXT DEFAULT '{}'",
    "ALTER TABLE upgrade_rounds ADD COLUMN no_reserve INTEGER DEFAULT 0",
):
    try:
        conn.execute(_ddl)
        conn.commit()
    except sqlite3.OperationalError:
        pass
conn.execute("UPDATE gifts_catalog SET remote_count=remaining_count "
             "WHERE remote_count=0 AND reserved_count=0 AND remaining_count>0")
conn.commit()

# Visibility is independent of market refreshes. Changes to the list take
# effect on restart of both services. Keep inventory and receipts intact.
HIDDEN_GIFTS = frozenset(str(9000000000000000 + n) for n in
    (999,94,6,95,96,112,63,97,98,100,13,99,62,34,60))
with conn:
    conn.execute("CREATE TABLE IF NOT EXISTS hidden_gifts(gift_id TEXT PRIMARY KEY)")
    conn.execute("DELETE FROM hidden_gifts")
    conn.executemany("INSERT INTO hidden_gifts VALUES(?)", [(g,) for g in HIDDEN_GIFTS])
    conn.execute("""CREATE VIEW IF NOT EXISTS visible_gifts AS SELECT * FROM gifts_catalog
                    WHERE gift_id NOT IN (SELECT gift_id FROM hidden_gifts)""")
    conn.execute("""CREATE VIEW IF NOT EXISTS visible_inventory AS SELECT * FROM inventory
                    WHERE item NOT IN (SELECT gift_id FROM hidden_gifts)""")

_lock = threading.Lock()


def now() -> int:
    return int(time.time())


# ---------------- курс и каталог подарков ----------------
def get_rate() -> float:
    """Совместимость старого API: после перехода 1 единица баланса = 1 звезда."""
    return 1.0


def set_rate(v: float) -> None:
    # Курс больше не используется.
    return None


def _migrate_stars_economy() -> None:
    """Одноразовая конвертация старых рублёвых значений; новые операции идут только в звёздах."""
    if conn.execute("SELECT 1 FROM settings WHERE key='stars_economy_v1'").fetchone():
        return
    old = conn.execute("SELECT value FROM settings WHERE key='rate'").fetchone()
    rate = max(0.01, float(old["value"])) if old else 2.0
    for table, fields in (
        ("players", ("balance", "earned_total", "lost_total")),
        ("bets", ("bet", "result")),
        ("deposits", ("rub",)),
        ("upgrade_rounds", ("stake_price", "target_price")),
        ("withdraw_orders", ("price_rub",)),
    ):
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            continue
        for field in fields:
            conn.execute(f"UPDATE {table} SET {field}=MAX(0,ROUND({field}/?))", (rate,))
    # Поле amount_gram в новой экономике хранит фактическую сумму в звёздах.
    # Незавершённые заявки переводим целиком, чтобы оплата и зачисление совпадали;
    # amount_gram завершённых исторических платежей не трогаем.
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='deposits'").fetchone():
        conn.execute("UPDATE deposits SET amount_gram=rub WHERE status='pending'")
    conn.execute("UPDATE gifts_catalog SET manual_price=MAX(0,ROUND(manual_price/?)) WHERE manual_price>0", (rate,))
    conn.execute("UPDATE gifts_catalog SET price_rub=CASE WHEN stars>0 THEN stars ELSE MAX(1,ROUND(price_rub/?)) END "
                 "WHERE manual_price=0", (rate,))
    scratch = conn.execute("SELECT value FROM settings WHERE key='scratch_price'").fetchone()
    if scratch:
        conn.execute("UPDATE settings SET value=? WHERE key='scratch_price'",
                     (str(max(10, round(float(scratch["value"]) / rate))),))
    conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('stars_economy_v1',?)", (str(now()),))
    conn.commit()


_migrate_stars_economy()


def gift_value_rub(gift_id: str) -> int:
    r = conn.execute("SELECT price_rub, manual_price FROM visible_gifts WHERE gift_id=?", (gift_id,)).fetchone()
    if not r:
        return 0
    return int(r["manual_price"] or r["price_rub"] or 0)


# ---------------- цены с маркета подарков (Fragment) ----------------
FRAG_GIFTS_URL = "https://fragment.com/gifts"
FLOOR_API_URL = "https://atlannn.github.io/telegram-gifts-floor-price/api/v1"
MARKET_TTL = 6 * 3600


def _http_get(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 OceanCasino/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _usd_rub() -> float:
    try:
        txt = _http_get("https://www.cbr.ru/scripts/XML_daily.asp").decode("cp1251", "ignore")
        m = re.search(r"<CharCode>USD</CharCode>.*?<Value>([\d,]+)</Value>", txt, re.S)
        if m:
            return float(m.group(1).replace(",", "."))
    except Exception:
        pass
    return 80.0


def refresh_market(force: bool = False) -> int:
    """Флоры коллекций с маркета в ₽. Маппинг gift_id ↔ slug по тиражу (total_count)."""
    try:
        row = conn.execute("SELECT value FROM settings WHERE key='market_ts'").fetchone()
        if not force and row and now() - int(float(row["value"])) < 3600:
            return 0
        frag_html = _http_get(FRAG_GIFTS_URL).decode("utf-8", "ignore")
        blocks = re.findall(r'<a href="/gifts/([a-z0-9-]+)".*?data-keywords="([^"]+)".*?tm-main-filters-count">([\d,]+)<', frag_html, re.S)
        latest = json.loads(_http_get(FLOOR_API_URL + "/latest.json"))
        usd_per_gram = float(latest.get("rate", {}).get("usd", 0)) or 0.9
        usd_rub = _usd_rub()
        floors = latest.get("floors", {})
        by_count = {}
        for r in conn.execute("SELECT gift_id, total_count FROM visible_gifts WHERE total_count>0"):
            by_count.setdefault(r["total_count"], []).append(r["gift_id"])
        n = 0
        with _lock:
            conn.execute("DELETE FROM gifts_market")
            for slug, name, cnt in blocks:
                ids = by_count.get(int(cnt.replace(",", "")), [])
                if len(ids) != 1:
                    continue
                f = floors.get(slug)
                if not f:
                    continue
                gram = f.get("floor_fixed_gram") or f.get("floor_gram") or 0
                if gram <= 0:
                    continue
                price = max(1, round(gram * usd_per_gram * usd_rub))
                conn.execute("INSERT OR REPLACE INTO gifts_market(gift_id, slug, name, floor_gram, floor_usd, price_rub, ts) VALUES(?,?,?,?,?,?,?)",
                             (ids[0], slug, name, gram, round(gram * usd_per_gram, 2), price, now()))
                n += 1
            floors_rub = {}
            for slug, f in floors.items():
                gram = f.get("floor_fixed_gram") or f.get("floor_gram") or 0
                if gram > 0:
                    floors_rub[slug] = max(1, round(gram * usd_per_gram * usd_rub))
            conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('market_ts', ?)", (str(now()),))
            conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('usd_rub', ?)", (str(usd_rub),))
            conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('market_floors', ?)", (json.dumps(floors_rub),))
            conn.commit()
        print("refresh_market: mapped", n, "gifts, usd_rub", usd_rub)
        return n
    except Exception as e:
        print("refresh_market error:", e)
        return 0


def market_price(gift_id: str) -> int:
    r = conn.execute("SELECT price_rub, ts FROM gifts_market WHERE gift_id=?", (gift_id,)).fetchone()
    if r and r["price_rub"] and now() - r["ts"] < MARKET_TTL:
        return int(r["price_rub"])
    return 0


def _setting(key: str, default: str = "") -> str:
    r = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default


def tier_market_price(stars: int) -> int:
    """Цена тира звёзд по маркету (маппинг stars -> slug в settings.market_tiers)."""
    try:
        tiers = json.loads(_setting("market_tiers", "{}"))
        slug = tiers.get(str(stars))
        if not slug:
            return 0
        floors = json.loads(_setting("market_floors", "{}"))
        return int(floors.get(slug, 0))
    except Exception:
        return 0


# ---------------- маркет подарков OceanGram (keeper api) ----------------
OCEAN_MARKET_TTL = 1800


def _keeper_get(path: str) -> dict:
    cfg = _keeper_cfg()
    cookie = cfg.get("cookie", "")
    if not cookie:
        return {}
    req = urllib.request.Request(
        f"{KEEPER_API}/{path}",
        headers={"Cookie": cookie, "X-OceanKeeper": "1"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())


def build_gift_titles() -> int:
    """gift_id -> название коллекции из верхнего nm lottie-файла ('Teddy Bear', 'Candy')."""
    junk = re.compile(r"^(comp|scene|gift|animation|main|precomp)[\s_]*\d*$", re.I)
    titles = {}
    try:
        for fn in os.listdir(GIFT_IMG_DIR):
            if not fn.endswith(".json"):
                continue
            gid = fn[:-5]
            raw = open(os.path.join(GIFT_IMG_DIR, fn), "rb").read()
            try:
                raw = gzip.decompress(raw)
            except OSError:
                pass
            try:
                d = json.loads(raw)
            except Exception:
                continue
            nm = (d.get("nm") or "").strip()
            if not nm or len(nm) > 40 or junk.match(nm) or nm.isdigit():
                continue
            # хвосты вида _red/_blue (варианты одной модели)
            nm = re.sub(r"[_ ](red|blue|green|gold|pink|purple|black|white)$", "", nm, flags=re.I).strip() or nm
            titles[gid] = nm
    except Exception as e:
        print("build_gift_titles error:", e)
    conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('gift_titles', ?)", (json.dumps(titles, ensure_ascii=False),))
    conn.commit()
    return len(titles)


def refresh_ocean_market(force: bool = False) -> int:
    """Минимальные цены подарков с маркета OceanGram (keeper), в ₽ по курсу gram_rub."""
    try:
        row = conn.execute("SELECT value FROM settings WHERE key='ocean_ts'").fetchone()
        if not force and row and now() - int(float(row["value"])) < OCEAN_MARKET_TTL:
            return 0
        d = _keeper_get("market?kind=gift")
        items = d.get("items") or []
        gram = gram_rub()
        floors = {}
        for it in items:
            g = it.get("gift") or {}
            title = g.get("title") or (g.get("model") or {}).get("name")
            price = float(it.get("price") or 0)
            if title and price > 0:
                floors[title] = min(floors.get(title, 1e18), price)
        rub = {t: max(1, round(p * gram)) for t, p in floors.items()}
        overall = d.get("stats", {}).get("floor") or 0
        conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('ocean_floors', ?)", (json.dumps(rub, ensure_ascii=False),))
        conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('ocean_floor', ?)", (str(max(1, round(overall * gram))) if overall else "0",))
        conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('ocean_ts', ?)", (str(now()),))
        conn.commit()
        print("refresh_ocean_market: lots", len(items), "titles", len(rub), "floor_rub", round(overall * gram) if overall else 0)
        return len(items)
    except Exception as e:
        print("refresh_ocean_market error:", repr(e)[:120])
        return 0


def ocean_market_price(gift_id: str) -> int:
    """Флор маркета OceanGram для подарка (по названию коллекции из lottie)."""
    try:
        titles = json.loads(_setting("gift_titles", "{}"))
        floors = json.loads(_setting("ocean_floors", "{}"))
        t = titles.get(gift_id)
        if t and t in floors:
            return int(floors[t])
    except Exception:
        pass
    return 0


def eff_price(gift_id: str) -> int:
    """Единая цена в звёздах: ручное переопределение либо цена рыночного каталога."""
    return gift_value_rub(gift_id)


def tg_api_bot(token: str, method: str, **kwargs):
    url = f"{API_BASE}/bot{token}/{method}"
    req = urllib.request.Request(url, data=json.dumps(kwargs).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


async def notify_send(uid: int, text: str) -> bool:
    """Уведомление от нового бота (@ludebot)."""
    try:
        r = await asyncio.to_thread(tg_api_bot, NOTIFY_TOKEN, "sendMessage",
                                    chat_id=uid, text=text)
        return bool((r or {}).get("ok"))
    except Exception:
        return False


def tg_api(method: str, **kwargs):
    url = f"{API_BASE}/bot{BOT_TOKEN}/{method}"
    req = urllib.request.Request(url, data=json.dumps(kwargs).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def refresh_market_catalog(force: bool = False) -> int:
    """Полный публичный рынок подарков. Остатки здесь не меняются: склад только @dustw."""
    try:
        ts = conn.execute("SELECT value FROM settings WHERE key='market_catalog_ts'").fetchone()
        if not force and ts and now() - int(ts["value"]) < 6 * 3600:
            return conn.execute("SELECT COUNT(*) c FROM visible_gifts").fetchone()["c"]
        r = tg_api_bot(NOTIFY_TOKEN, "getAvailableGifts")
        if not r.get("ok"):
            return 0
        gifts = (r.get("result") or {}).get("gifts") or []
        for g in gifts:
            gid = str(g.get("id") or "")
            if not gid or gid in HIDDEN_GIFTS:
                continue
            sticker = g.get("sticker") or {}
            file_id = sticker.get("file_id")
            png = os.path.join(GIFT_IMG_DIR, f"{gid}.png")
            has_img = 1 if os.path.exists(png) else 0
            if not has_img and file_id and not os.path.exists(os.path.join(GIFT_IMG_DIR, f"{gid}.json")):
                download_gift_image(gid, file_id)
            own = conn.execute("SELECT price_rub,manual_price,appearance FROM visible_gifts WHERE gift_id=?", (gid,)).fetchone()
            stars = int(g.get("star_count") or 0)
            manual = int(own["manual_price"] or 0) if own else 0
            # Ручная цена применяется через eff_price; сохраняем существующее
            # публичное значение для совместимости со старыми записями каталога.
            price = (int(own["price_rub"] or 0) if own and manual else 0) or stars
            if not price:
                price = int(own["price_rub"] or 0) if own else 0
            appearance = own["appearance"] if own else "{}"
            with _lock:
                conn.execute(
                    "INSERT INTO gifts_catalog(gift_id,stars,emoji,price_rub,updated,has_img,total_count,"
                    "remaining_count,remote_count,reserved_count,appearance) VALUES(?,?,?,?,?,?,?,0,0,0,?) "
                    "ON CONFLICT(gift_id) DO UPDATE SET stars=excluded.stars,emoji=excluded.emoji,"
                    "price_rub=excluded.price_rub,updated=excluded.updated,has_img=excluded.has_img,"
                    "total_count=excluded.total_count",
                    (gid, stars, sticker.get("emoji") or "🎁", max(1, price), now(), has_img,
                     int(g.get("total_count") or 0), appearance or "{}"))
        with _lock:
            conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('market_catalog_ts',?)", (str(now()),))
            conn.commit()
        return len(gifts)
    except Exception as e:
        print("market catalog refresh error:", repr(e)[:160])
        return 0


BUSINESS_CONFIG_PATH = os.environ.get("CASINO_BUSINESS_CONFIG", "/opt/casino-bot/business.json")
BUSINESS_OWNER_USERNAME = DEPLOY.get("stock_username","dustw").strip().lstrip("@").lower()
# Configured OceanGram inventory owner. Only used for a read-only gift listing.
STOCK_OWNER_ID = int(DEPLOY["stock_owner_id"])
if STOCK_OWNER_ID <= 0:
    raise RuntimeError("Configure the stock account ID")
_sync_lock = threading.Lock()



def _business_cfg() -> dict:
    """Только подтверждённое update-подключение @dustw к этому экземпляру бота."""
    try:
        with open(BUSINESS_CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
        token = str(cfg.get("token") or "").strip()
        cid = str(cfg.get("connection_id") or "").strip()
        owner_id = int(cfg.get("owner_user_id") or 0)
        owner_username = str(cfg.get("owner_username") or "").lstrip("@").lower()
        if token != BOT_TOKEN or not cid or owner_id <= 0 or owner_username != BUSINESS_OWNER_USERNAME:
            raise ValueError("Business owner is not verified as @dustw")
        return {"token": token, "connection_id": cid,
                "owner_user_id": owner_id, "owner_username": owner_username}
    except Exception as e:
        raise RuntimeError("Verified @dustw Business connection is not configured") from e


def _save_dustw_connection(connection_id: str, owner_id: int, owner_username: str) -> None:
    """Атомарно сохраняет только владельца, полученного из BusinessConnection update."""
    payload = {"token": BOT_TOKEN, "connection_id": connection_id,
               "owner_user_id": int(owner_id), "owner_username": owner_username,
               "verified_at": now()}
    tmp = BUSINESS_CONFIG_PATH + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, BUSINESS_CONFIG_PATH)
        os.chmod(BUSINESS_CONFIG_PATH, 0o600)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


BUSINESS_UPDATES = ["message", "callback_query", "business_connection",
                    "business_message", "edited_business_message"]
_business_events = asyncio.Lock()


@dp.business_message()
@dp.edited_business_message()
async def business_signal(message: Message):
    # A private chat participant may not be the business account owner.
    # Never bind stock from the sender or include message contents in diagnostics.
    try:
        known = _business_cfg()["connection_id"] == message.business_connection_id
    except RuntimeError:
        known = False
    logging.info("Business message received; verified connection=%s", known)


def _owner_matches(owner_id):
    info = tg_api_bot(BOT_TOKEN, "getChat", chat_id=owner_id)
    user = info.get("result") or {}
    return (info.get("ok") and str(user.get("id")) == str(owner_id)
            and str(user.get("username") or "").lower().lstrip("@") == BUSINESS_OWNER_USERNAME)


def _invalidate_business_stock():
    with _lock:
        conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('business_stock_ready','0')")
        conn.execute("DELETE FROM settings WHERE key='stock_synced_at'")
        conn.execute("UPDATE gifts_catalog SET remaining_count=0,remote_count=0,reserved_count=0")
        conn.commit()


@dp.business_connection()
async def on_casino_business_connection(connection: BusinessConnection) -> None:
    async with _business_events:
        await _handle_business(connection)


async def _handle_business(connection):
    logging.info("Business connection event; enabled=%s", connection.is_enabled)
    username = str(connection.user.username or "").strip().lstrip("@").lower()
    owner_id = int(connection.user.id)
    if owner_id != STOCK_OWNER_ID or not connection.id:
        return
    if not connection.is_enabled:
        try:
            current = _business_cfg()
        except RuntimeError:
            current = None
        if current and (current["connection_id"] != connection.id or current["owner_user_id"] != owner_id):
            return
        conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('stock_disabled','1')")
        conn.commit()
        _invalidate_business_stock()
        if not current:
            return
        os.replace(BUSINESS_CONFIG_PATH, BUSINESS_CONFIG_PATH + ".disabled")
        await notify_send(ADMIN_ID, "⚠️ Business-подключение @dustw отключено. Автовыдача и призовой склад остановлены.")
        return
    if not username:
        try:
            if await asyncio.to_thread(_owner_matches, owner_id):
                username = BUSINESS_OWNER_USERNAME
        except Exception as exc:
            logging.warning("Business owner lookup failed (%s)", type(exc).__name__)
    if username != BUSINESS_OWNER_USERNAME:
        logging.warning("Business connection ignored: owner not confirmed")
        return
    _invalidate_business_stock()
    _save_dustw_connection(connection.id, owner_id, username)
    conn.execute("DELETE FROM settings WHERE key='stock_disabled'")
    conn.commit()
    count = await asyncio.to_thread(refresh_catalog)
    if not forge.ready(conn, now()):
        await notify_send(ADMIN_ID, "⚠️ Подключение @dustw принято. Синхронизация NFT пока не завершена.")
        return
    logging.info("Verified @dustw stock synchronized; eligible=%d", count)
    await notify_send(ADMIN_ID, f"✅ Подтверждён склад @dustw. Синхронизировано NFT — {count}.")


def business_gifts(cfg=None) -> list:
    """Все подарки @dustw с постраничным обходом getBusinessAccountGifts."""
    cfg = cfg or _business_cfg()
    offsets = set()
    gifts = []
    offset = ""
    reported = None
    while True:
        kwargs = {"business_connection_id": cfg["connection_id"], "limit": 100}
        if offset:
            if offset in offsets:
                raise RuntimeError("Repeated gift page")
            offsets.add(offset)
            kwargs["offset"] = offset
        r = tg_api_bot(cfg["token"], "getBusinessAccountGifts", **kwargs)
        if not r.get("ok"):
            raise RuntimeError(str(r.get("description") or "getBusinessAccountGifts failed"))
        result = r.get("result")
        if isinstance(result, list):
            gifts.extend(result)
            break
        if not isinstance(result, dict) or not isinstance(result.get("gifts"), list):
            raise RuntimeError("Unexpected gift list")
        if result.get("total_count") is not None:
            reported = int(result["total_count"])
        gifts.extend(result["gifts"])
        offset = str(result.get("next_offset") or "")
        if not offset:
            break
    if reported is not None and reported != len(gifts):
        raise RuntimeError("Incomplete inventory")
    return gifts


NFT_AUTO = True


def transferable_business_gift(g: dict) -> bool:
    """В игры попадают только реально передаваемые уникальные экземпляры."""
    inner = g.get("gift") or {}
    return bool(g.get("type") == "unique" and g.get("can_be_transferred") is True
                and g.get("owned_gift_id")
                and (inner.get("gift_id") or inner.get("id")))


def download_gift_image(gift_id: str, file_id: str, token: str = "") -> bool:
    """Качаем TGS-стикер подарка, разжимаем в Lottie-JSON для веба."""
    path = os.path.join(GIFT_IMG_DIR, f"{gift_id}.json")
    if os.path.exists(path) and os.path.getsize(path) > 100:
        return True
    try:
        token = token or BOT_TOKEN
        fr = tg_api_bot(token, "getFile", file_id=file_id).get("result", {})
        fp = fr.get("file_path")
        if not fp:
            return False
        url = f"{API_BASE}/file/bot{token}/{fp}"
        with urllib.request.urlopen(url, timeout=30) as resp:
            data = resp.read()
        raw = gzip.decompress(data)
        js = json.loads(raw)
        os.makedirs(GIFT_IMG_DIR, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(json.dumps(js).encode())
        os.replace(tmp, path)
        return True
    except Exception:
        return False


def _recount_stock_locked(gift_id: str, db=conn) -> None:
    r = db.execute(
        "SELECT "
        "SUM(CASE WHEN status='available' THEN 1 ELSE 0 END) available, "
        "SUM(CASE WHEN status='reserved' THEN 1 ELSE 0 END) reserved "
        "FROM gift_stock_items WHERE gift_id=?", (gift_id,)).fetchone()
    available = int(r["available"] or 0)
    reserved = int(r["reserved"] or 0)
    db.execute("UPDATE gifts_catalog SET remaining_count=?, reserved_count=?, remote_count=? WHERE gift_id=?",
                 (available, reserved, available + reserved, gift_id))


def _list_stock():
    if _setting("stock_disabled", "0") == "1":
        raise RuntimeError("Stock disconnected")
    try:
        cfg = _business_cfg()
    except RuntimeError:
        # This fork accepts the linked account's numeric id on getBusinessAccountGifts.
        # Do not persist it as a Business connection or use it for transferGift.
        if not _owner_matches(STOCK_OWNER_ID):
            raise RuntimeError("Stock owner mismatch")
        return business_gifts({"token": BOT_TOKEN, "connection_id": str(STOCK_OWNER_ID)}), "list"
    if cfg["owner_user_id"] != STOCK_OWNER_ID:
        raise RuntimeError("Stock owner mismatch")
    return business_gifts(cfg), "business"


def _delivery_cfg():
    """Конфиг для transferGift: верифицированный business_connection, а если его нет —
    форк OceanGram принимает числовой id владельца @dustw вместо connection_id."""
    try:
        cfg = _business_cfg()
        if cfg.get("owner_user_id") == STOCK_OWNER_ID:
            return cfg
    except RuntimeError:
        pass
    return {"token": BOT_TOKEN, "connection_id": str(STOCK_OWNER_ID),
            "owner_user_id": STOCK_OWNER_ID}


def delivery_ready():
    if not forge.ready(conn, now()) or _setting("stock_source", "") not in ("business", "list"):
        return False
    return bool(_delivery_cfg())


def active_withdrawal(db, uid, gid):
    return db.execute("""SELECT id,status FROM withdraw_orders WHERE user_id=? AND gift_id=?
        AND status IN ('pending','approved','processing','uncertain') ORDER BY id LIMIT 1""",
        (uid,gid)).fetchone()


def adjust_reservations(db, uid, gid, delta):
    """Call within an inventory transaction. Reserve only real copies."""
    if not delta:
        return
    if delta > 0:
        if not forge.ready(db, now()):
            raise ValueError("no_stock")
        rows=db.execute("""SELECT owned_gift_id FROM gift_stock_items WHERE gift_id=?
            AND user_id IS NULL AND status='available' ORDER BY updated,owned_gift_id LIMIT ?""",
            (gid,delta)).fetchall()
        if len(rows)!=delta:
            raise ValueError("no_stock")
        db.executemany("UPDATE gift_stock_items SET status='reserved',user_id=?,updated=? WHERE owned_gift_id=?",
                       [(uid,now(),row[0]) for row in rows])
    else:
        db.execute("""UPDATE gift_stock_items SET status='available',user_id=NULL,updated=?
            WHERE owned_gift_id IN (SELECT owned_gift_id FROM gift_stock_items
            WHERE gift_id=? AND user_id=? AND status='reserved' ORDER BY updated DESC LIMIT ?)""",
            (now(),gid,uid,-delta))
    _recount_stock_locked(gid,db)


def admin_inventory(db, uid, gid, count):
    if str(gid) in HIDDEN_GIFTS:
        raise ValueError("no_item")
    before=db.execute("SELECT count FROM visible_inventory WHERE user_id=? AND item=?",(uid,gid)).fetchone()
    old=before[0] if before else 0
    if count==old:
        return
    if active_withdrawal(db,uid,gid) or db.execute("""SELECT 1 FROM upgrade_rounds WHERE user_id=?
            AND status='pending' AND (stake=? OR target=?)""",(uid,gid,gid)).fetchone():
        raise ValueError("nft_busy")
    held=db.execute("SELECT COUNT(*) FROM gift_stock_items WHERE user_id=? AND gift_id=? AND status='reserved'",
                    (uid,gid)).fetchone()[0]
    adjust_reservations(db,uid,gid,count-old if count>old else min(0,count-held))
    if count:
        db.execute("""INSERT INTO inventory(user_id,item,count) VALUES(?,?,?)
            ON CONFLICT(user_id,item) DO UPDATE SET count=excluded.count""",(uid,gid,count))
    else:
        db.execute("DELETE FROM inventory WHERE user_id=? AND item=?",(uid,gid))


def reconcile_withdrawals(db):
    # Older admin grants credited inventory without reserving the underlying NFT.
    rows=db.execute("""SELECT o.user_id,o.gift_id FROM withdraw_orders o
        JOIN inventory i ON i.item=o.gift_id AND i.user_id=o.user_id AND i.count>0
        WHERE o.status IN ('approved','pending') AND NOT EXISTS (
            SELECT 1 FROM gift_stock_items s WHERE s.user_id=o.user_id AND s.gift_id=o.gift_id
            AND s.status IN ('reserved','missing'))
        GROUP BY o.user_id,o.gift_id ORDER BY MIN(o.id)""").fetchall()
    for uid,gid in rows:
        try:
            adjust_reservations(db,uid,gid,1)
        except ValueError:
            continue


def refresh_catalog() -> int:
    with _sync_lock:
        started = time.time_ns()
        try:
            gifts, source = _list_stock()
            return _apply_stock(gifts, source, started)
        except Exception as exc:
            logging.warning("Stock synchronization failed (%s)", type(exc).__name__)
            with bonuses.write(DB_PATH) as db:
                if int(dict(db.execute("SELECT key,value FROM settings WHERE key='stock_revision'")).get("stock_revision",0)) < started:
                    db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('business_stock_ready','0')")
                    db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('stock_revision',?)",(str(started),))
                    db.execute("UPDATE gifts_catalog SET remaining_count=0")
            return 0


def _apply_stock(gifts,source,started):
    seen_owned = set()
    seen_gifts = set()
    metadata = {}
    for g in gifts:
        if not transferable_business_gift(g):
            continue
        inner = g.get("gift") or {}
        gid = str(inner.get("gift_id") or inner.get("id"))
        owned = str(g.get("owned_gift_id") or g.get("id"))
        if not gid.isdecimal():
            raise ValueError("Invalid collection")
        if owned in seen_owned:
            continue
        seen_owned.add(owned)
        seen_gifts.add(gid)
        sticker = inner.get("sticker") or (inner.get("model") or {}).get("sticker") or {}
        file_id = sticker.get("file_id")
        png_path = os.path.join(GIFT_IMG_DIR, f"{gid}.png")
        has_img = 1 if os.path.exists(png_path) else 0
        if not has_img and file_id and not os.path.exists(os.path.join(GIFT_IMG_DIR, f"{gid}.json")):
            download_gift_image(gid, file_id, cfg["token"])
        metadata[gid] = {
            "emoji": sticker.get("emoji") or "🎁",
            "has_img": has_img,
            "total_count": int(inner.get("total_count") or 0),
            "title": inner.get("base_name") or inner.get("title") or "",
            "appearance": json.dumps({
                "model": (inner.get("model") or {}).get("name") or "",
                "backdrop": inner.get("backdrop") or {},
                "pattern": (inner.get("pattern") or {}).get("name") or "",
            }, ensure_ascii=False),
        }
    processed = set()
    with bonuses.write(DB_PATH) as db:
        flags = dict(db.execute("SELECT key,value FROM settings WHERE key IN ('stock_revision','stock_disabled')"))
        if flags.get("stock_disabled")=="1" or int(flags.get("stock_revision",0)) >= started:
            return 0
        db.executemany("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                       [('stock_source',source),('stock_revision',str(started))])
        db.execute("UPDATE gift_stock_items SET status='missing', user_id=NULL, updated=? "
                     "WHERE status IN ('available','review')", (now(),))
        db.execute("UPDATE gift_stock_items SET status='missing', updated=? "
                     "WHERE status='reserved'", (now(),))
        for g in gifts:
            if not transferable_business_gift(g):
                continue
            inner = g.get("gift") or {}
            gid = str(inner.get("gift_id") or inner.get("id"))
            owned = str(g.get("owned_gift_id") or g.get("id"))
            if owned not in seen_owned or owned in processed:
                continue
            processed.add(owned)
            old = db.execute("SELECT status, user_id FROM gift_stock_items WHERE owned_gift_id=?",
                               (owned,)).fetchone()
            if old and old["status"] in ("sent","forged"):
                continue  # Permanently retired in the casino, even after remote resync.
            # Локальный резерв не освобождается синхронизацией: он принадлежит игроку.
            status = "reserved" if old and old["user_id"] is not None and old["status"] in ("reserved", "missing") else "available"
            uid = old["user_id"] if old and status == "reserved" else None
            db.execute(
                "INSERT INTO gift_stock_items(owned_gift_id,gift_id,user_id,status,gift_json,updated) "
                "VALUES(?,?,?,?,?,?) ON CONFLICT(owned_gift_id) DO UPDATE SET "
                "gift_id=excluded.gift_id,user_id=excluded.user_id,status=excluded.status,"
                "gift_json=excluded.gift_json,updated=excluded.updated",
                (owned, gid, uid, status, json.dumps(g, ensure_ascii=False), now()))
        # Не вернувшиеся в ответе резервы остаются missing с user_id для аудита;
        # они не учитываются ни как доступные, ни как реально зарезервированные на складе.
        db.execute("UPDATE gifts_catalog SET remaining_count=0, remote_count=0, reserved_count=0")
        db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('business_stock_ready','1')")
        db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('stock_synced_at',?)",(str(now()),))
        for gid in seen_gifts:
            meta = metadata[gid]
            own = db.execute("SELECT stars, price_rub, manual_price, total_count FROM gifts_catalog WHERE gift_id=?",
                               (gid,)).fetchone()
            stars = int(own["stars"] or 0) if own else 0
            price = int(own["price_rub"] or stars) if own else 0
            if price <= 0:
                continue  # Transfer fees are not a price. Wait for the market or admin.
            total_count = int(own["total_count"] or 0) if own else 0
            db.execute(
                "INSERT INTO gifts_catalog(gift_id,stars,emoji,price_rub,updated,has_img,total_count,"
                "remaining_count,remote_count,reserved_count,appearance) VALUES(?,?,?,?,?,?,?,0,0,0,?) "
                "ON CONFLICT(gift_id) DO UPDATE SET stars=excluded.stars,emoji=excluded.emoji,"
                "price_rub=excluded.price_rub,updated=excluded.updated,has_img=excluded.has_img,"
                "total_count=excluded.total_count,appearance=excluded.appearance",
                (gid, stars, meta["emoji"], price, now(), meta["has_img"],
                 total_count or meta["total_count"], meta["appearance"]))
            _recount_stock_locked(gid, db)
        if NFT_AUTO:
            for gid in nft_deposits.reconcile(db, now(), STOCK_OWNER_ID):
                _recount_stock_locked(gid, db)
        reconcile_withdrawals(db)
        record = db.execute("SELECT value FROM settings WHERE key='gift_titles'").fetchone()
        titles = json.loads(record[0] if record else "{}")
        titles.update({gid: m["title"] for gid, m in metadata.items() if m["title"]})
        db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('gift_titles',?)",
                   (json.dumps(titles, ensure_ascii=False),))
        return db.execute("SELECT COALESCE(SUM(remaining_count),0) FROM visible_gifts").fetchone()[0]


def catalog() -> list:
    return conn.execute("SELECT * FROM visible_gifts ORDER BY price_rub").fetchall()


def stock_catalog() -> list:
    """Только подарки подтверждённого @dustw, которые бот реально может выдать сейчас."""
    if not forge.ready(conn, now()):
        return []
    return [dict(r,price_rub=r["manual_price"] or r["price_rub"]) for r in conn.execute(
        "SELECT * FROM visible_gifts WHERE remaining_count>0 ORDER BY price_rub")]


def stock_take(uid: int, gift_id: str, *, identify=False):
    """Атомарно резервирует конкретный owned_gift_id за игроком."""
    with _lock:
        if str(gift_id) in HIDDEN_GIFTS or not forge.ready(conn, now()):
            return False
        item = conn.execute("SELECT owned_gift_id FROM gift_stock_items "
                            "WHERE gift_id=? AND status='available' ORDER BY updated, owned_gift_id LIMIT 1",
                            (gift_id,)).fetchone()
        if not item:
            return False
        cur = conn.execute("UPDATE gift_stock_items SET status='reserved', user_id=?, updated=? "
                           "WHERE owned_gift_id=? AND status='available'",
                           (int(uid), now(), item["owned_gift_id"]))
        if cur.rowcount != 1:
            conn.rollback()
            return False
        _recount_stock_locked(gift_id)
        conn.commit()
        return item["owned_gift_id"] if identify else True


def stock_return(uid: int, gift_id: str, owned_gift_id: str = "") -> None:
    """Возвращает на склад именно резерв игрока, а не произвольную единицу."""
    with _lock:
        if owned_gift_id:
            item = conn.execute("SELECT owned_gift_id FROM gift_stock_items WHERE owned_gift_id=? "
                                "AND gift_id=? AND user_id=? AND status='reserved'",
                                (owned_gift_id, gift_id, int(uid))).fetchone()
        else:
            item = conn.execute("SELECT owned_gift_id FROM gift_stock_items WHERE gift_id=? "
                                "AND user_id=? AND status='reserved' ORDER BY EXISTS(SELECT 1 FROM sale_prizes p WHERE p.owned=gift_stock_items.owned_gift_id), updated DESC,owned_gift_id LIMIT 1",
                                (gift_id, int(uid))).fetchone()
        if item:
            conn.execute("UPDATE gift_stock_items SET status='available', user_id=NULL, updated=? "
                         "WHERE owned_gift_id=? AND status='reserved'", (now(), item["owned_gift_id"]))
            _recount_stock_locked(gift_id)
        conn.commit()


def stock_reserved(uid: int, gift_id: str):
    return conn.execute("SELECT * FROM gift_stock_items WHERE gift_id=? AND user_id=? "
                        "AND status='reserved' ORDER BY EXISTS(SELECT 1 FROM sale_prizes p WHERE p.owned=gift_stock_items.owned_gift_id), updated DESC,owned_gift_id LIMIT 1", (gift_id, int(uid))).fetchone()


def pick_gift_in_range(lo: int, hi: int, pool=None):
    rows = [r for r in (pool if pool is not None else stock_catalog()) if lo <= r["price_rub"] <= hi]
    if not rows:
        return None
    weights = [1.0 / max(1, r["price_rub"]) for r in rows]
    return random.choices(rows, weights=weights, k=1)[0]


def pick_gift_min_above(price: int):
    """Самый дешёвый подарок строго дороже price. None — если таких нет."""
    rows = [r for r in stock_catalog() if r["price_rub"] > price]
    if not rows:
        return None
    return min(rows, key=lambda r: r["price_rub"])


# ---------------- кейсы (ценовые полосы в ₽) ----------------
CASES = {
    "starter": {"name": "Стартовый кейс", "price": 100,  "emoji": "🎁",
                "lo": 15,  "hi": 250},
    "pro":     {"name": "Про-кейс",        "price": 400,  "emoji": "💼",
                "lo": 150, "hi": 900},
    "whale":   {"name": "Китовый кейс",    "price": 1200, "emoji": "🐋",
                "lo": 600, "hi": 4000},
}


def open_case(uid: int, case_key: str):
    """Открывает кейс даже без NFT: гарантированный денежный приз = 75% цены.

    Рыночные NFT без конкретного складского экземпляра никогда не становятся
    призом. Если экземпляр исчез между выбором и резервом, выдаются звёзды.
    """
    case = CASES.get(case_key)
    if not case:
        return "no_case", None
    p = get_player(uid)
    if not p:
        return "no_player", None
    if p["balance"] < case["price"]:
        return "money", None
    star_amount = case["price"] * 3 // 4
    # Лента и выбор приза — весь рынок в ценовой полосе кейса (дешёвые в
    # дешёвом, дорогие в дорогом). Склад решает только, достанется ли NFT:
    # без складского экземпляра приз падает звёздами.
    pool = [dict(r, price_rub=r["manual_price"] or r["price_rub"]) for r in conn.execute(
        "SELECT * FROM visible_gifts WHERE price_rub>0")]
    stock_pool = stock_catalog()
    edge = bonus_edges.case(stock_pool, case["lo"], case["hi"], case["price"], game_chance("case", uid))
    gift = pick_gift_in_range(case["lo"], case["hi"], pool)
    # Денежный приз участвует в каждом кейсе; без склада он гарантирован.
    use_stars = gift is None or random.random() < 0.35
    if gift is not None and not use_stars:
        mch = game_chance("case", uid)
        if mch < 1.0 and random.random() > mch:
            gift = pick_gift_in_range(case["lo"], max(case["lo"], gift["price_rub"] // 2), pool) or gift
        elif mch > 1.0 and random.random() < 1.0 - 1.0 / mch:
            gift = pick_gift_in_range(gift["price_rub"], case["hi"], pool) or gift
        owned = stock_take(uid, gift["gift_id"], identify=True)
        if owned:
            add_balance(uid, -case["price"])
            award_prize(uid, gift["gift_id"], owned, "case")
            log_bet(uid, "case", case["price"], gift["price_rub"], gift["gift_id"], edge=edge)
            prize = dict(gift)
            prize["type"] = "nft"
            return "ok", prize
    add_balance(uid, -case["price"])
    add_balance(uid, star_amount)
    log_bet(uid, "case", case["price"], star_amount, f"stars:{star_amount}", edge=edge)
    return "ok", {"type": "stars", "amount": star_amount, "price_rub": star_amount}


# ---------------- апгрейдер ----------------
def upgrade(uid: int, gift_id: str, mult: float = 2.0) -> str:
    """Шанс 100/mult% обменять подарок на подарок ~в mult× от текущей цены. Проигрыш = сгорание.
    Возвращает ok:<gift_id>:<chance> | burn:<chance> | ошибка."""
    if active_withdrawal(conn,uid,gift_id):
        return "nft_busy"
    row = conn.execute("SELECT price_rub, stars FROM visible_gifts WHERE gift_id=?", (gift_id,)).fetchone()
    if not row:
        return "no_item"
    if inv_count(uid, gift_id) < 1:
        return "no_have"
    mult = min(20.0, max(1.5, float(mult)))
    chance = max(3.0, 100.0 / mult)
    values = [r["price_rub"] for r in stock_catalog() if r["gift_id"] != gift_id
              and round(row["price_rub"]*mult*.85) <= r["price_rub"] <= round(row["price_rub"]*mult*1.25)]
    edge = 1 - bonus_edges.weighted(values)*chance/100/max(1,row["price_rub"]) if values else 0
    # Без складских целей апгрейд всё равно идёт, но выиграть невозможно: ставка сгорает.
    if values and random.random() * 100 < chance:
        lo = round(row["price_rub"] * mult * 0.85)
        hi = round(row["price_rub"] * mult * 1.25)
        pool = [r for r in stock_catalog() if lo <= r["price_rub"] <= hi and r["gift_id"] != gift_id]
        if pool:
            gift = pick_gift_in_range(lo, hi, pool=pool)
        else:
            gift = pick_gift_min_above(round(row["price_rub"] * mult * 0.85))
        if not gift or gift["gift_id"] == gift_id:
            return "no_catalog"
        owned = stock_take(uid, gift["gift_id"], identify=True)
        if not owned:
            return "no_stock"
        inv_remove(uid, gift_id)
        stock_return(uid, gift_id)  # исходный NFT сгорает, его складской резерв больше не нужен
        award_prize(uid, gift["gift_id"], owned, "upgrade")
        log_bet(uid, "upgrade", row["price_rub"], gift["price_rub"], f"{gift_id}->{gift['gift_id']} x{mult}", edge=edge)
        return f"ok:{gift['gift_id']}:{chance:.1f}"
    inv_remove(uid, gift_id)
    stock_return(uid, gift_id)
    log_bet(uid, "upgrade", row["price_rub"], 0, f"{gift_id}->burn x{mult}", edge=edge)
    return f"burn:{chance:.1f}"


# ---------------- апгрейдер v2 (модель RubUP): цель и шанс до ставки, provably-fair сид ----------------
UP_MARGIN = 0.95
UP_ROUND_TTL = 600


def upgrade_targets(gift_id: str, uid: int = 0) -> list:
    """Доступные складские цели дороже ставки."""
    row = conn.execute("SELECT gift_id FROM visible_gifts WHERE gift_id=?", (gift_id,)).fetchone()
    if not row:
        return []
    sp = eff_price(gift_id)
    if sp <= 0:
        return []
    priced = []
    # Цели — весь рынок: без склада игра идёт, но внескладские NFT невыигрываемы.
    for r in conn.execute("SELECT gift_id, emoji, stars, has_img, remaining_count FROM visible_gifts"):
        if r["gift_id"] == gift_id:
            continue
        p = eff_price(r["gift_id"])
        if p > sp:
            priced.append({"gift_id": r["gift_id"], "name": gift_display_name(r["gift_id"]), "emoji": r["emoji"], "price_rub": p,
                           "stars": r["stars"], "has_img": r["has_img"],
                           "remaining_count": r["remaining_count"],
                           "chance": upgrade_chance(sp, p, uid)})
    priced.sort(key=lambda x: x["price_rub"])
    return priced[:60]


def upgrade_chance(src_price: int, tgt_price: int, uid: int = 0) -> float:
    if src_price <= 0 or tgt_price <= 0:
        return 0.0
    base = UP_MARGIN * 100.0 * src_price / tgt_price
    return round(max(1.0, min(95.0, base * game_chance("upgrade", uid))), 2)


def fair_roll(seed: str) -> float:
    h = hashlib.sha256(seed.encode()).hexdigest()
    return (int(h[:12], 16) % 10000000) / 100000.0


def _gift_meta(gift_id: str) -> dict:
    r = conn.execute("SELECT gift_id, emoji, price_rub, stars, has_img FROM visible_gifts WHERE gift_id=?",
                     (gift_id,)).fetchone()
    return {**dict(r), "price_rub":eff_price(gift_id), "name": gift_display_name(gift_id)} if r else {}


def _round_result_payload(row, roll: float, win: bool) -> dict:
    return {"ok": True, "round_id": row["id"], "win": win, "chance": row["chance"],
            "roll": roll, "seed": row["server_seed"], "hash": row["server_hash"],
            "stake": _gift_meta(row["stake"]), "gift": _gift_meta(row["target"]) if win else None}


def _settle_row(row) -> dict:
    uid = row["user_id"]
    no_reserve = int(row["no_reserve"] or 0) if "no_reserve" in row.keys() else 0
    target_owned = row["target_owned"]
    reserved = None if no_reserve else conn.execute(
        "SELECT owned_gift_id FROM gift_stock_items WHERE user_id=? AND gift_id=? "
        "AND status='reserved' AND owned_gift_id=?", (uid,row["target"],target_owned)).fetchone()
    if reserved is None and not no_reserve:
        # Do not lose a stake because inventory disappeared while animating.
        if conn.execute("UPDATE upgrade_rounds SET status='cancelled',settled_ts=? WHERE id=? AND status='pending'",
                        (now(),row["id"])).rowcount:
            conn.execute("UPDATE gift_stock_items SET user_id=NULL WHERE owned_gift_id=? AND status='missing' AND user_id=? AND gift_id=?",
                         (target_owned,uid,row["target"]))
            inv_add(uid, row["stake"])
        conn.commit()
        return {"error":"no_stock"}
    stock_return(uid, row["stake"])
    edge = 1 - row["chance"]*row["target_price"]/100/max(1,row["stake_price"])
    roll = fair_roll(row["server_seed"])
    win = roll < row["chance"]
    if win and no_reserve:
        # Цели не было на складе в момент начала: выиграть её нельзя.
        # Если экземпляр появился к моменту разбора — честно выдаём.
        target_owned = stock_take(uid, row["target"], identify=True)
        win = bool(target_owned)
    if win:
        award_prize(uid, row["target"], target_owned, "upgrade")
        log_bet(uid, "upgrade2", row["stake_price"], row["target_price"],
                f"{row['stake']}->{row['target']} шанс {row['chance']}%", edge=edge)
    else:
        if not no_reserve:
            stock_return(uid, row["target"], target_owned)  # цель не выдана — снимаем складской резерв
        log_bet(uid, "upgrade2", row["stake_price"], 0,
                f"{row['stake']}->burn шанс {row['chance']}%", edge=edge)
    conn.execute("UPDATE upgrade_rounds SET status='done', win=?, roll=?, settled_ts=? WHERE id=?",
                 (1 if win else 0, roll, now(), row["id"]))
    conn.commit()
    return _round_result_payload(row, roll, win)


def upgrade_sweep() -> None:
    """Авто-разбор зависших pending-раундов (ставка уже зарезервирована)."""
    try:
        rows = conn.execute("SELECT * FROM upgrade_rounds WHERE status='pending' AND ts<?",
                            (now() - UP_ROUND_TTL,)).fetchall()
        for row in rows:
            _settle_row(row)
    except Exception:
        pass


def upgrade_begin(uid: int, gift_id: str, target_id: str, client_seed: str = "") -> dict:
    if active_withdrawal(conn,uid,gift_id):
        return {"error":"nft_busy"}
    upgrade_sweep()
    if is_blocked(uid):
        return {"error": "blocked"}
    row = conn.execute("SELECT gift_id FROM visible_gifts WHERE gift_id=?", (gift_id,)).fetchone()
    trow = conn.execute("SELECT gift_id, remaining_count FROM visible_gifts WHERE gift_id=?", (target_id,)).fetchone()
    if not row or not trow:
        return {"error": "no_item"}
    sp = eff_price(gift_id)
    tp = eff_price(target_id)
    if tp <= sp:
        return {"error": "bad_target"}
    if inv_count(uid, gift_id) < 1:
        return {"error": "no_have"}
    chance = upgrade_chance(sp, tp, uid)
    if chance <= 0:
        return {"error": "bad_target"}
    seed = "up_" + _secrets.token_hex(16)
    seed_full = seed + ":" + (client_seed or "")
    h = hashlib.sha256(seed_full.encode()).hexdigest()
    if conn.execute("SELECT 1 FROM upgrade_rounds WHERE user_id=? AND status='pending'",(uid,)).fetchone():
        return {"error":"pending"}
    # Резерв цели жёстко не требуем: без склада раунд идёт с no_reserve=1,
    # такая цель невыигрываема (см. _settle_row).
    target_owned = stock_take(uid, target_id, identify=True) or None
    no_reserve = int(not target_owned)
    if not inv_remove(uid, gift_id):
        if not no_reserve:
            stock_return(uid, target_id, target_owned)
        return {"error":"no_have"}
    # Hold the original reservation until the round can be settled or refunded.
    cur = conn.execute(
        "INSERT INTO upgrade_rounds(user_id,stake,target,stake_price,target_price,chance,server_seed,server_hash,client_seed,status,ts,no_reserve,target_owned) "
        "VALUES(?,?,?,?,?,?,?,? ,?,'pending',?,?,?)",
        (uid, gift_id, target_id, sp, tp, chance,
         seed_full, h, client_seed or "", now(), no_reserve, target_owned))
    conn.commit()
    return {"ok": True, "round_id": cur.lastrowid, "hash": h, "chance": chance,
            "stake": _gift_meta(gift_id), "target": _gift_meta(target_id)}


def upgrade_finish(uid: int, round_id: int) -> dict:
    row = conn.execute("SELECT * FROM upgrade_rounds WHERE id=? AND user_id=?",
                       (round_id, uid)).fetchone()
    if not row:
        return {"error": "no_round"}
    if row["status"] == "cancelled":
        return {"error":"no_stock"}
    if row["status"] == "done":
        return _round_result_payload(row, row["roll"], bool(row["win"]))
    return _settle_row(row)


def upgrade_pending(uid: int) -> dict:
    upgrade_sweep()
    row = conn.execute("SELECT * FROM upgrade_rounds WHERE user_id=? AND status='pending' ORDER BY id DESC LIMIT 1",
                       (uid,)).fetchone()
    if not row:
        return {"ok": True, "pending": None}
    return {"ok": True, "pending": {"round_id": row["id"], "hash": row["server_hash"],
                                    "chance": row["chance"], "stake": _gift_meta(row["stake"]),
                                    "target": _gift_meta(row["target"])}}



# ---------------- слоты v2 ----------------
SLOT_MINBET = 10
SLOT_MAXBET = 5000
SLOT_GAMES = {
    "rush": {"name": "Rush NFT 1000", "reels": 5, "rows": 3},
    "redo": {"name": "Redo Slots", "reels": 3, "rows": 3},
}
SLOT_LINES5 = [(1, 1, 1, 1, 1), (0, 0, 0, 0, 0), (2, 2, 2, 2, 2), (0, 1, 0, 1, 0), (2, 1, 2, 1, 2)]
SLOT_LINES3 = [(1, 1, 1), (0, 0, 0), (2, 2, 2), (0, 1, 2), (2, 1, 0)]
RUSH_PAYS = [(0.3, 1, 4), (0.5, 1.5, 6), (0.8, 2.5, 10), (1.2, 4, 15),
             (2, 6, 25), (3, 10, 40), (5, 20, 75), (10, 40, 200)]
REDO_PAYS = [(1.3, 0, 0), (1.9, 0, 0), (3.2, 0, 0), (5.5, 0, 0),
             (7.5, 0, 0), (13, 0, 0), (27, 0, 0), (65, 0, 0)]
WILD_PAY = (15, 50, 500)
# Множители: id символа -> (значение, вес выпадения). Работают как дикий символ
# и умножают выигрыш линии на сумму своих значений (кап x250).
# Calibrated against the full returns including retriggers and paid features.
RUSH_PAYS = [tuple(round(p*0.225, 3) for p in row) for row in RUSH_PAYS]
WILD_PAY = tuple(round(p*0.225, 3) for p in WILD_PAY)
REDO_PAYS = [tuple(round(p*0.48, 3) for p in row) for row in REDO_PAYS]
MULT_SYMS = [("mx3", 3, 0.40), ("mx4", 4, 0.30), ("mx5", 5, 0.20),
             ("mx10", 10, 0.08), ("mx50", 50, 0.02), ("mx100", 100, 0.005)]
MULT_VALUES = {m[0]: m[1] for m in MULT_SYMS}
MULT_WEIGHTS = [m[2] for m in MULT_SYMS]
SLOT_WEIGHTS = {
    "rush": [22, 18, 14, 11, 9, 7, 5, 3.5, 3, 3.5],
    "redo": [22, 18, 14, 11, 9, 7, 5, 3.5, 6.5],
}
RUSH_SCATTER = {3: (5, 10), 4: (20, 12), 5: (100, 15)}   # (множитель ставки, фриспины)


def _slot_symbols(game: str):
    """8 обычных + special (+wild для rush), выбранных из каталога. Кэш в settings."""
    allm = json.loads(_setting("slots_symbols", "{}"))
    m = allm.get(game)
    # Keep every position and weight of the cached Redo reels.
    if m and game == "redo" and m.get("special") in HIDDEN_GIFTS:
        m = dict(m, special="9000000000000093")
    if m:
        ids = list(m.get("regular", [])) + [m.get("special"), m.get("wild")]
        ids = [g for g in ids if g]
        if all(conn.execute("SELECT 1 FROM visible_gifts WHERE gift_id=?", (g,)).fetchone() for g in ids):
            return m
    rows = [r["gift_id"] for r in conn.execute("SELECT gift_id FROM visible_gifts ORDER BY price_rub ASC")]
    if len(rows) < 10:
        return None
    regular = [rows[int(round(i * (len(rows) - 1) / 7))] for i in range(8)]
    if game == "rush":
        m = {"regular": regular, "special": rows[1], "wild": rows[-1]}
    else:
        m = {"regular": regular, "special": rows[-2], "wild": None}
    allm[game] = m
    conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('slots_symbols', ?)", (json.dumps(allm),))
    conn.commit()
    return m


def _slot_meta(gift_id: str) -> dict:
    r = conn.execute("SELECT emoji, has_img, price_rub, remaining_count, appearance FROM visible_gifts WHERE gift_id=?", (gift_id,)).fetchone()
    if not r:
        return {"gift_id": gift_id, "emoji": "\U0001F381", "has_img": 0, "price_rub": 0,
                "remaining_count": 0, "appearance": {}}
    try:
        appearance = json.loads(r["appearance"] or "{}")
    except Exception:
        appearance = {}
    return {"gift_id": gift_id, "emoji": r["emoji"], "has_img": r["has_img"],
            "price_rub": eff_price(gift_id), "remaining_count": r["remaining_count"] or 0,
            "appearance": appearance}


def gift_display_name(gift_id: str, appearance: dict = None) -> str:
    """Название NFT: модель из appearance, иначе коллекция из lottie (gift_titles)."""
    if appearance is None:
        r = conn.execute("SELECT appearance FROM visible_gifts WHERE gift_id=?", (gift_id,)).fetchone()
        appearance = {}
        if r:
            try:
                appearance = json.loads(r["appearance"] or "{}")
            except Exception:
                appearance = {}
    try:
        overrides = json.loads(_setting("gift_names_override", "{}"))
    except Exception:
        overrides = {}
    override = (overrides.get(gift_id) or "").strip()
    if override and not override.isdigit():
        return override
    model = (appearance.get("model") or "").strip()
    if model and not model.isdigit():
        return model
    try:
        titles = json.loads(_setting("gift_titles", "{}"))
    except Exception:
        titles = {}
    title = (titles.get(gift_id) or "").strip()
    return title if title and not title.isdigit() else "Mystery Gift"


def slots2_info() -> dict:
    out = {"ok": True, "minbet": SLOT_MINBET, "maxbet": SLOT_MAXBET, "games": {}}

    def _with_name(meta: dict) -> dict:
        meta["name"] = gift_display_name(meta["gift_id"], meta.get("appearance") or {})
        return meta

    for game, cfg in SLOT_GAMES.items():
        syms = _slot_symbols(game)
        if not syms:
            continue
        pays = spin_math.PAYS
        symbols = []
        for i, gid in enumerate(syms["regular"]):
            if gid == syms.get("wild"):
                continue  # The pay table uses the wild payout for this symbol.
            symbols.append(dict(_with_name(_slot_meta(gid)), kind="reg", free=RUSH_PAYS[i] if game=="rush" else None, pay3=pays[i][0], pay4=pays[i][1] if game=="rush" else 0, pay5=pays[i][2] if game=="rush" else 0))
        if syms.get("wild"):
            symbols.append(dict(_with_name(_slot_meta(syms["wild"])), kind="wild", free=WILD_PAY, pay3=WILD_PAY[0], pay4=WILD_PAY[1], pay5=WILD_PAY[2]))
        for mid, val, _w in MULT_SYMS:
            symbols.append({"gift_id": mid, "emoji": "✖", "has_img": 0, "price_rub": 0,
                            "remaining_count": 0, "appearance": {}, "name": "", "kind": "mult", "mult": val,
                            "pay3": 0, "pay4": 0, "pay5": 0})
        symbols.append(dict(_with_name(_slot_meta(syms["special"])), kind="scatter" if game == "rush" else "bonus", pay3=0, pay4=0, pay5=0))
        out["games"][game] = {"rtp":spin_math.NORMAL_RTP[game],"paid_rtp":spin_math.PAID_RTP[game],"name": cfg["name"], "reels": cfg["reels"], "rows": cfg["rows"], "buy": SLOT_BUY_MULT.get(game, 0), "symbols": symbols}
    return out


def _weighted_sym(game: str, syms: dict) -> str:
    w = list(SLOT_WEIGHTS[game])
    pool = list(syms["regular"])
    if game == "rush":
        pool += [syms["wild"], syms["special"]]
    else:
        pool += [syms["special"]]
    pool += [m[0] for m in MULT_SYMS]
    w += MULT_WEIGHTS
    return random.choices(pool, weights=w, k=1)[0]


def _spin_grid(game: str, syms: dict) -> list:
    cfg = SLOT_GAMES[game]
    return [[_weighted_sym(game, syms) for _ in range(cfg["rows"])] for _ in range(cfg["reels"])]


def _eval_lines(game: str, grid: list, syms: dict, bet: int, base=False):
    cfg = SLOT_GAMES[game]
    reels, rows = cfg["reels"], cfg["rows"]
    lines = SLOT_LINES5 if reels == 5 else SLOT_LINES3
    pays = RUSH_PAYS if game == "rush" else REDO_PAYS
    if base:
        pays = spin_math.PAYS
    table = {gid: pays[i] for i, gid in enumerate(syms["regular"])}
    wild = syms.get("wild")
    if wild:
        table[wild] = WILD_PAY
    special = syms["special"]
    total = 0.0
    wins = []
    for li, line in enumerate(lines):
        seq = [grid[c][line[c]] for c in range(reels)]
        base = next((s for s in seq if s not in MULT_VALUES), None)
        if base is None or base == special:
            continue
        run = 0
        mult_sum = 0
        for s in seq:
            eff = base if (wild and s == wild) or s in MULT_VALUES else s
            if eff != base:
                break
            run += 1
            if s in MULT_VALUES:
                mult_sum += MULT_VALUES[s]
        if run >= 3 and base in table:
            k_mult = min(250, mult_sum) if mult_sum else 1
            win = bet * table[base][run - 3] * k_mult
            total += win
            wins.append({"line": li, "sym": base, "count": run, "win": round(win),
                         "mult": k_mult, "pattern": [int(x) for x in line]})
    return total, wins


def _count_sym(grid: list, sym: str) -> int:
    return sum(1 for col in grid for s in col if s == sym)


def _coin_val() -> int:
    r = random.random()
    if r < 0.005:
        return 100
    if r < 0.02:
        return random.choice([10, 15, 20, 25, 50])
    if r < 0.2:
        return random.choice([6, 7, 8])
    return random.choice([3, 3, 4, 4])


def _holdwin(bet: int) -> dict:
    initial = random.sample(range(9), 3)
    coins = {p: _coin_val() for p in initial}
    rounds = [{"coins": [{"pos": p, "val": coins[p]} for p in sorted(coins)],
               "new": sorted(initial), "respins": 3}]
    respins = 3
    while respins > 0 and len(coins) < 9:
        respins -= 1
        new = [p for p in range(9) if p not in coins and random.random() < 0.5]
        for p in new:
            coins[p] = _coin_val()
        if new:
            respins = 3
        rounds.append({"coins": [{"pos": p, "val": coins[p]} for p in sorted(coins)],
                       "new": sorted(new), "respins": respins})
    total = min(sum(coins.values()) * bet, bet * 500)
    return {"coins": [{"pos": p, "val": v} for p, v in sorted(coins.items())],
            "rounds": rounds, "total": round(total)}


RUSH_MULT_CAP = 30    # потолок множителя бонусной серии: хвост крупных выигрышей
RUSH_TOTAL_CAP = 300  # потолок общей выплаты фриспинов, в ставках

def _freespins(bet: int, syms: dict, start_fs: int) -> dict:
    # Выпавшие x2 складываются в общий множитель бонусной серии и
    # применяются к последующим выигрышам, а не начисляются за каждый спин.
    # Множитель и общая выплата ограничены — без этих кепок серия
    # превращается в лотерею ×500+ (см. симуляции до/после).
    mult_total = 0
    total = 0.0
    spins = []
    fs = start_fs
    while fs > 0 and len(spins) < 100:
        fs -= 1
        grid = _spin_grid("rush", syms)
        win, round_wins = _eval_lines("rush", grid, syms, bet)
        wilds = _count_sym(grid, syms["wild"])
        mult_total += wilds * 2
        active_mult = min(max(1, mult_total), RUSH_MULT_CAP)
        sc = _count_sym(grid, syms["special"])
        if sc >= 3:
            fs += RUSH_SCATTER[min(sc, 5)][1]
        win_m = win * active_mult
        total += win_m
        spins.append({"grid": grid, "win": round(win_m), "mult": active_mult,
                      "mult_total": mult_total, "wilds": wilds, "sc": sc,
                      "lines": round_wins, "remaining": fs})
    return {"spins": spins, "total": round(min(total, bet * RUSH_TOTAL_CAP)),
            "mult_total": mult_total}


SLOT_BUY_MULT = spin_math.BUY


def bank_free() -> int:
    """Свободный банк казино в звёздах: что реально можно выплатить.

    = зачисленные депозиты − балансы игроков − необработанные звёздные выводы.
    Ниже нуля не опускаем — это уровень «нечем платить».
    """
    dep = conn.execute("SELECT COALESCE(SUM(rub),0) s FROM deposits WHERE status='done'").fetchone()["s"]
    # гостевой демо-аккаунт (777000777) не считаем: его баланс фиктивный
    bal = conn.execute("SELECT COALESCE(SUM(balance),0) s FROM players WHERE user_id<>777000777").fetchone()["s"]
    wd = conn.execute("SELECT COALESCE(SUM(amount),0) s FROM star_withdrawals WHERE status IN ('processing','pending')").fetchone()["s"]
    return max(0, int(dep or 0) - int(bal or 0) - int(wd or 0))

def max_win_cap() -> int:
    """Потолок разовой выплаты в звёздах. Настройка max_win_cap: 0 = без лимита."""
    try:
        return max(0, int(_setting("max_win_cap", "50000")))
    except Exception:
        return 50000

def cap_win(win: int) -> int:
    """Разовая выплата не выше потолка max_win_cap. Подрезку логируем."""
    if win <= 0:
        return win
    cap = max_win_cap()
    if cap and win > cap:
        print("WIN_CAPPED", win, "->", cap, flush=True)
        return cap
    return win

def _pay_spin(uid,game,cost,total,detail,edge):
    total = cap_win(total)
    with bonuses.write(DB_PATH) as db:
        ok = db.execute("""UPDATE players SET balance=balance-?+?,lost_total=lost_total+?,
                            earned_total=earned_total+? WHERE user_id=? AND blocked=0 AND balance>=?""",
                        (cost,total,cost,total,uid,cost)).rowcount
        if not ok:
            return None
        bonuses.bet(db,uid,game,cost,total,detail,now(),edge)
        return db.execute("SELECT balance FROM players WHERE user_id=?", (uid,)).fetchone()[0]


def slots2(uid: int, game: str, bet, buy=False) -> dict:
    if game not in SLOT_GAMES:
        return {"error":"no_game"}
    try:
        bet=int(bet)
    except (TypeError,ValueError,OverflowError):
        return {"error":"bad_pick"}
    if not SLOT_MINBET<=bet<=SLOT_MAXBET:
        return {"error":"bad_pick"}
    p=get_player(uid)
    if not p or p["blocked"]:
        return {"error":"blocked"}
    cost=bet*(SLOT_BUY_MULT[game] if buy else 1)
    if p["balance"]<cost:
        return {"error":"money"}
    syms=_slot_symbols(game)
    if not syms:
        return {"error":"no_catalog"}
    try:
        result=spin_math.board(game,syms,bet,SLOT_LINES5 if game=='rush' else SLOT_LINES3,
                               _eval_lines,_freespins,_holdwin,buy)
    except (ValueError,IndexError):
        return {"error":"no_catalog"}
    detail=game+(" buybonus" if buy else " sc"+str(_count_sym(result["grid"],syms["special"])))
    balance=_pay_spin(uid,"slots2",cost,result["total_win"],detail,bonus_edges.slots(game,buy))
    if balance is None:
        return {"error":"money"}
    result["balance"]=balance
    return result


# ---------------- скретч-карты ----------------
def scratch_price() -> int:
    try:
        return max(10, int(_setting("scratch_price", "100")))
    except Exception:
        return 100


SCRATCH_EDGE_K = 1.0023  # шанс(g) ∝ price^-K: градиент от ~3.6% (10★) до ~0.001% (50к★)
SCRATCH_WIN_MASS = 0.785  # суммарная вероятность выигрыша при chance=1 (RTP ≈ 85% при цене 50★)

def scratch_pool(uid, inventory=None):
    """Все NFT каталога, шанс каждого ∝ 1/цена. Склад не нужен — приз просто не выдастся без экземпляра."""
    chance = max(0.1, game_chance("scratch", uid))
    if inventory is None:
        rows = [dict(r, price_rub=r["manual_price"] or r["price_rub"]) for r in conn.execute(
            "SELECT * FROM visible_gifts WHERE price_rub>0")]
    else:
        rows = [r for r in inventory if r.get("price_rub", 0) > 0]
    if not rows:
        return []
    weights = [(r["gift_id"], float(r["price_rub"]), float(r["price_rub"]) ** -SCRATCH_EDGE_K) for r in rows]
    total_w = sum(w for _, _, w in weights)
    win_mass = min(0.95, 1.0 - (1.0 - SCRATCH_WIN_MASS) / chance)
    pool = []
    for gid, price, w in weights:
        tier = "common" if price <= 150 else ("rare" if price <= 400 else "super")
        pool.append((gid, tier, price, win_mass * w / total_w))
    return pool


def scratch_card(uid: int) -> dict:
    p = get_player(uid)
    if not p:
        return {"error": "no_player"}
    if is_blocked(uid):
        return {"error": "blocked"}
    price = scratch_price()
    if p["balance"] < price:
        return {"error": "money"}
    seed = __import__("secrets").token_hex(16)
    h = __import__("hashlib").sha256(seed.encode()).hexdigest()
    roll = int(h[:8], 16) / 0xFFFFFFFF  # честный бросок из хеша
    pool = scratch_pool(uid)
    # Без склада карта всё равно играет: NFT вне склада просто невыигрываемы,
    # pool пустой -> все тиры промахиваются (приз = none).
    edge = 1-sum(value*prob for _,_,value,prob in pool)/price
    prize = tier = None
    for gid,level,_,prob in pool:
        if roll < prob:
            prize,tier = gid,level
            break
        roll -= prob
    owned = stock_take(uid, prize, identify=True) if prize else None
    if prize and not owned:
        # Экземпляр исчез со склада между броском и резервом — приз не выдаётся.
        prize = tier = None
    add_balance(uid, -price)
    if prize:
        award_prize(uid, prize, owned, "scratch")
    log_bet(uid, "scratch", price, eff_price(prize) if prize else 0, tier or "none", edge=edge)
    return {"ok": True, "price": price, "tier": tier,
            "gift": _gift_meta(prize) if prize else None,
            "seed": seed, "hash": h,
            "balance": get_player(uid)["balance"]}


# ---------------- рулетка ----------------
ROULETTE_RED = {1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36}

def roulette(uid: int, bet: int, pick: str) -> str:
    p = get_player(uid)
    if not p:
        return "no_player"
    if bet <= 0 or p["balance"] < bet:
        return "money"
    n = random.randint(0, 36)
    color = "green" if n == 0 else ("red" if n in ROULETTE_RED else "black")
    win = 0
    if pick.startswith("number:"):
        try:
            target = int(pick.split(":")[1])
        except ValueError:
            return "bad_pick"
        if not 0 <= target <= 36:
            return "bad_pick"
        if n == target:
            win = bet * 36
    elif pick == color:
        win = bet * 14 if pick == "green" else bet * 2
    elif pick in ("even", "odd") and n != 0:
        if (n % 2 == 0) == (pick == "even"):
            win = bet * 2
    win = cap_win(win)
    add_balance(uid, -bet)
    if win:
        add_balance(uid, win)
    log_bet(uid, "roulette", bet, win, f"{pick}->{n} {color}", edge=23/37 if pick == "green" else 1/37)
    return f"ok:{n}:{color}:{win}"


# ---------------- краш (онлайн-раунд на всех) ----------------
# Общий раунд, видимый всем: после краша 10 сек приём ставок, затем раунд стартует.
# Персональный win_chance на точку краша не применяется (раунд общий) — только общий
# множитель настройки crash_chance. Хеш раунда фиксируется до приёма ставок.
CRASH_BET_WINDOW = 10    # секунд на приём ставок
CRASH_WAIT_AFTER = 10    # пауза после краша до нового раунда
_crash_round: dict = {}


def crash_hash_point(seed: str) -> float:
    # честное распределение: P(точка >= m) = 0.97/m, мгновенный краш 3%, RTP 97%
    h = int.from_bytes(hashlib.sha256(seed.encode()).digest()[:8], "big")
    r = (h % 1000000) / 1000000.0
    if r < 0.03:
        return 1.00
    return round(min(100.0, max(1.01, 0.97 / (1.0 - r))), 2)


def crash_growth() -> float:
    # скорость роста множителя: mult = e^(growth * t)
    try:
        return max(0.02, min(1.0, float(_setting("crash_step", "0.25") or 0.25)))
    except Exception:
        return 0.25


def _crash_new_pending() -> None:
    seed = _secrets.token_hex(16)
    point = crash_hash_point(seed)
    try:
        shared = max(0.05, min(5.0, float(_setting("crash_chance", "100")) / 100.0))
    except Exception:
        shared = 1.0
    if shared != 1.0:
        point = max(1.01, round(point ** (1.0 / shared), 2))
    prev_round_id = int((_crash_round or {}).get("round_id") or 0)
    prev_history = list((_crash_round or {}).get("history") or [])
    _crash_round.clear()
    _crash_round.update({
        "bonus_edge": max(0, 1-.97*2**(1-shared)),  # reference cashout x2
        "phase": "waiting",                # waiting -> running -> crashed -> waiting ...
        "round_id": prev_round_id + 1,
        "next_start_ts": time.time() + CRASH_BET_WINDOW,
        "start_ts": 0.0,
        "crash_at": point,
        "seed": seed,
        "hash": hashlib.sha256(seed.encode()).hexdigest(),
        "bets": {},                        # uid -> {"bet","name","cashout","win","lost"}
        "history": prev_history,
    })


def _crash_mult_now() -> float:
    r = _crash_round
    if r.get("phase") != "running" or not r.get("start_ts"):
        return 1.0
    return 2.718281828459045 ** (crash_growth() * (time.time() - r["start_ts"]))


def _crash_advance() -> None:
    if not _crash_round:
        _crash_new_pending()
        return
    r = _crash_round
    t = time.time()
    if r["phase"] == "waiting" and t >= r["next_start_ts"]:
        r["phase"] = "running"
        r["start_ts"] = t
    elif r["phase"] == "running" and _crash_mult_now() >= r["crash_at"]:
        r["phase"] = "crashed"
        r["next_start_ts"] = t + CRASH_WAIT_AFTER
        for uid, b in r["bets"].items():
            if b["cashout"] is None and not b.get("lost"):
                b["lost"] = True
                b["win"] = 0
                log_bet(uid, "crash", b["bet"], 0, f"краш x{r['crash_at']:.2f}", edge=r["bonus_edge"])
        r["history"].insert(0, {"mult": round(r["crash_at"], 2), "hash": r["hash"]})
        del r["history"][10:]
    elif r["phase"] == "crashed" and t >= r["next_start_ts"]:
        _crash_new_pending()


def _crash_player_name(p) -> str:
    nick = (p["nick"] or "").strip().lstrip("@")
    if nick:
        return "@" + nick
    return (p["name"] or "игрок").strip() or "игрок"


def crash_public_state(uid: int = 0) -> dict:
    """Состояние общего раунда для любого клиента (даже без авторизации)."""
    _crash_advance()
    r = _crash_round
    t = time.time()
    players = []
    for bid, b in sorted(r["bets"].items(), key=lambda kv: -kv[1]["bet"]):
        st = "cashed" if b["cashout"] is not None else ("lost" if b.get("lost") else "playing")
        players.append({"name": b["name"], "bet": b["bet"], "cashout": b["cashout"],
                        "win": b["win"], "status": st})
    my = None
    if uid and uid in r["bets"]:
        b = r["bets"][uid]
        st = "cashed" if b["cashout"] is not None else ("lost" if b.get("lost") else "playing")
        my = {"bet": b["bet"], "cashout": b["cashout"], "win": b["win"], "status": st}
    payload = {
        "ok": True,
        "phase": r["phase"],
        "round_id": r["round_id"],
        "start_in": max(0.0, r["next_start_ts"] - t) if r["phase"] in ("waiting", "crashed") else 0.0,
        "mult": round(_crash_mult_now(), 2) if r["phase"] == "running" else 1.0,
        "crash_at": round(r["crash_at"], 2) if r["phase"] == "crashed" else 0.0,
        "hash": r["hash"],
        "growth": crash_growth(),
        "players": players,
        "my": my,
        "history": r["history"],
    }
    return payload


def crash_bet(uid: int, bet: int) -> str:
    p = get_player(uid)
    if not p:
        return "no_player"
    if bet <= 0 or p["balance"] < bet:
        return "money"
    _crash_advance()
    r = _crash_round
    if r["phase"] != "waiting" or time.time() >= r["next_start_ts"]:
        return "closed"
    if uid in r["bets"]:
        return "already"
    add_balance(uid, -bet)
    r["bets"][uid] = {"bet": bet, "name": _crash_player_name(p),
                      "cashout": None, "win": None, "lost": False}
    return "ok"


def crash_cashout(uid: int) -> str:
    _crash_advance()
    r = _crash_round
    b = r["bets"].get(uid)
    if not b:
        return "no_bet"
    if b["cashout"] is not None:
        return "already"
    if r["phase"] != "running":
        return "late"
    m = _crash_mult_now()
    if m >= r["crash_at"]:
        return "late"
    m = round(m, 2)
    win = cap_win(int(b["bet"] * m))
    b["cashout"] = m
    b["win"] = win
    add_balance(uid, win)
    log_bet(uid, "crash", b["bet"], win, f"x{m:.2f}", edge=r["bonus_edge"])
    return f"ok:{m}:{win}"


# ---------------- слоты ----------------
def slots(uid: int, bet: int) -> str:
    p=get_player(uid)
    if not p or bet<SLOT_MINBET or bet>SLOT_MAXBET or p["balance"]<bet:
        return "money"
    reels,win=spin_math.classic(bet)
    balance=_pay_spin(uid,"slots",bet,win,"".join(reels),.125)
    if balance is None:
        return "money"
    return f"ok:{''.join(reels)}:{win}"


# ---------------- продажа и вывод ----------------
def sell_item(uid: int, gift_id: str) -> str:
    if str(gift_id) in HIDDEN_GIFTS:
        return "no_item"
    with bonuses.write(DB_PATH) as db:
        if active_withdrawal(db,uid,gift_id) or db.execute("""SELECT 1 FROM upgrade_rounds
                WHERE user_id=? AND status='pending' AND (stake=? OR target=?)""",(uid,gift_id,gift_id)).fetchone():
            return "nft_busy"
        if not db.execute("SELECT 1 FROM players WHERE user_id=? AND blocked=0",(uid,)).fetchone():
            return "blocked"
        ts=now()
        if not forge.ready(db,ts):
            return "no_stock"
        result=prize_sales.sell(db,uid,gift_id,cap_win(gift_value_rub(gift_id)),ts)
        if result.startswith("ok:"):
            _recount_stock_locked(gift_id,db)
        return result


def order_withdraw(uid: int, gift_id: str) -> str:
    if payments.paused(conn,"withdrawals"):
        return "withdrawals_paused"
    if user_flags(uid)["freeze_wd"]:
        return "frozen"
    with bonuses.write(DB_PATH) as db:
        if payments.paused(db,"withdrawals"):
            return "withdrawals_paused"
        if active_withdrawal(db,uid,gift_id):
            return "nft_busy"
        item=db.execute("SELECT count FROM visible_inventory WHERE user_id=? AND item=?",(uid,gift_id)).fetchone()
        if not item or item[0]<1:
            return "no_have"
        if not forge.ready(db,now()):
            return "no_stock"
        if db.execute("""SELECT 1 FROM upgrade_rounds WHERE user_id=? AND status='pending'
                         AND (stake=? OR target=?)""",(uid,gift_id,gift_id)).fetchone():
            return "nft_busy"
        if not db.execute("SELECT 1 FROM gift_stock_items WHERE user_id=? AND gift_id=? AND status='reserved'",
                          (uid,gift_id)).fetchone():
            try:
                adjust_reservations(db,uid,gift_id,1)
            except ValueError:
                return "no_stock"
        db.execute("""INSERT INTO withdraw_orders(user_id,gift_id,price_rub,status,created)
                      VALUES(?,?,?,'pending',?)""",(uid,gift_id,eff_price(gift_id),now()))
    return "ok"


# ---------------- helpers ----------------
def admin_ids() -> set:
    ids = {ADMIN_ID}
    try:
        saved = json.loads(_setting("admin_ids", "[]"))
        ids.update(int(uid) for uid in saved if int(uid) > 0)
    except Exception:
        pass
    return ids


def is_admin(uid: int) -> bool:
    try:
        return int(uid) in admin_ids()
    except (TypeError, ValueError):
        return False


def _register_admin_username(uid: int, username: str) -> None:
    if (username or "").lower() not in ADMIN_USERNAME_WHITELIST:
        return
    ids = admin_ids()
    if uid not in ids:
        ids.add(uid)
        conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('admin_ids',?)",
                     (json.dumps(sorted(ids)),))
        logging.info("Admin access registered for @%s uid=%s", username.lower(), uid)


def ensure_player(u) -> None:
    username = (u.username or "").lower()
    conn.execute("INSERT OR IGNORE INTO players(user_id, name, nick, created) VALUES(?,?,?,?)",
                 (u.id, u.first_name or "", username, now()))
    conn.execute("UPDATE players SET name=? WHERE user_id=?", (u.first_name or "", u.id))
    if username:
        conn.execute("UPDATE players SET nick=? WHERE user_id=?", (username, u.id))
    _register_admin_username(u.id, username)
    conn.commit()


def get_player(uid: int):
    return conn.execute("SELECT * FROM players WHERE user_id=?", (uid,)).fetchone()


def is_blocked(uid: int) -> bool:
    r = conn.execute("SELECT blocked FROM players WHERE user_id=?", (uid,)).fetchone()
    return bool(r and r["blocked"])


def user_flags(uid: int) -> dict:
    r = conn.execute("SELECT freeze_dep, freeze_wd, win_chance FROM players WHERE user_id=?",
                     (uid,)).fetchone()
    if not r:
        return {"freeze_dep": 0, "freeze_wd": 0, "win_chance": 100.0}
    return {"freeze_dep": int(r["freeze_dep"] or 0),
            "freeze_wd": int(r["freeze_wd"] or 0),
            "win_chance": float(r["win_chance"] if r["win_chance"] is not None else 100)}


def chance_mult(uid: int) -> float:
    try:
        return max(0.05, min(5.0, user_flags(uid)["win_chance"] / 100.0))
    except Exception:
        return 1.0


def game_chance(game: str, uid: int = 0) -> float:
    """Общий множитель игры × персональный множитель пользователя."""
    try:
        shared = float(_setting(game + "_chance", "100")) / 100.0
    except Exception:
        shared = 1.0
    personal = chance_mult(uid) if uid else 1.0
    return max(0.05, min(5.0, shared * personal))


def crash_step() -> float:
    try:
        return max(0.05, min(1.0, float(_setting("crash_step", "0.25") or 0.25)))
    except Exception:
        return 0.25


def add_balance(uid: int, delta: int) -> None:
    conn.execute("UPDATE players SET balance=balance+? WHERE user_id=?", (delta, uid))
    if delta > 0:
        conn.execute("UPDATE players SET earned_total=earned_total+? WHERE user_id=?", (delta, uid))
    else:
        conn.execute("UPDATE players SET lost_total=lost_total+? WHERE user_id=?", (-delta, uid))
    conn.commit()


def log_bet(uid, game, bet, result, detail="", *, edge):
    with bonuses.write(DB_PATH) as db:
        bonuses.bet(db, uid, game, bet, result, detail, now(), edge)


def award_prize(uid, gid, owned, origin):
    with bonuses.write(DB_PATH) as db:
        prize_sales.mark(db,uid,gid,owned,origin)
        db.execute("""INSERT INTO inventory(user_id,item,count) VALUES(?,?,1)
                      ON CONFLICT(user_id,item) DO UPDATE SET count=count+1""",(uid,gid))


def inv_add(uid: int, item: str, n: int = 1) -> None:
    conn.execute("INSERT INTO inventory(user_id, item, count) VALUES(?,?,?) "
                 "ON CONFLICT(user_id, item) DO UPDATE SET count=count+excluded.count",
                 (uid, item, n))
    conn.commit()


def inv_count(uid: int, item: str) -> int:
    r = conn.execute("SELECT count FROM visible_inventory WHERE user_id=? AND item=?", (uid, item)).fetchone()
    return r["count"] if r else 0


def inv_remove(uid: int, item: str, n: int = 1) -> bool:
    if inv_count(uid, item) < n:
        return False
    conn.execute("UPDATE inventory SET count=count-? WHERE user_id=? AND item=?", (n, uid, item))
    conn.execute("DELETE FROM inventory WHERE user_id=? AND item=? AND count<=0", (uid, item))
    conn.commit()
    return True


def resolve_nick(nick: str):
    nick = nick.strip().lstrip("@").lower()
    r = conn.execute("SELECT user_id FROM players WHERE nick=?", (nick,)).fetchone()
    return r["user_id"] if r else None


def recent_wins(limit: int = 12) -> list:
    return conn.execute(
        "SELECT p.name, b.game, b.bet, b.result, b.detail, b.ts FROM bets b "
        "JOIN players p ON p.user_id=b.user_id WHERE b.result>0 AND (b.game NOT IN ('slots','slots2','forge') OR b.result>b.bet) ORDER BY b.id DESC LIMIT ?",
        (limit,)).fetchall()


def make_app_token(uid: int) -> str:
    t = "t_" + _secrets.token_urlsafe(20)
    conn.execute("INSERT INTO app_tokens(token, user_id, expires_at) VALUES(?,?,?)",
                 (t, uid, now() + 300))
    conn.commit()
    return t


def gift_label(gift_id: str) -> str:
    r = conn.execute("SELECT emoji, price_rub FROM visible_gifts WHERE gift_id=?", (gift_id,)).fetchone()
    if not r:
        return gift_display_name(gift_id)
    return f"{r['emoji']} {gift_display_name(gift_id)} · {r['price_rub']} {CUR}"


# ---------------- пополнение через OceanKeeper ----------------
KEEPER_API = "https://oceangram.pro/keeper/api"
KEEPER_CFG = "/opt/casino-bot/keeper.json"

conn.execute("CREATE TABLE IF NOT EXISTS deposits("
             "id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, "
             "amount_gram REAL, rub INTEGER, status TEXT DEFAULT 'pending', "
             "created INTEGER DEFAULT 0, done_ts INTEGER DEFAULT 0)")
for _ddl in (
    "ALTER TABLE deposits ADD COLUMN keeper_tx_id TEXT DEFAULT ''",
    "ALTER TABLE deposits ADD COLUMN keeper_peer_id TEXT DEFAULT ''",
    "ALTER TABLE deposits ADD COLUMN keeper_peer_name TEXT DEFAULT ''",
):
    try:
        conn.execute(_ddl)
        conn.commit()
    except sqlite3.OperationalError:
        pass
conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_deposits_keeper_tx "
             "ON deposits(keeper_tx_id) WHERE keeper_tx_id<>''")
conn.commit()


bonuses.install(conn)
forge.install(conn)
prize_sales.install(conn)
nft_deposits.install(conn)
payments.install(conn)


def create_deposit(uid: int, amount_stars: int) -> dict:
    """Точная сумма. Идентификация платежа — по нику отправителя в Keeper."""
    try:
        base = int(amount_stars)
        if base < 1:
            raise ValueError
    except (TypeError, ValueError):
        return {"error": "amount"}
    with bonuses.write(DB_PATH) as db:
        if payments.paused(db,"deposits"):
            return {"error":"deposits_paused"}
        if db.execute("SELECT freeze_dep OR blocked FROM players WHERE user_id=?", (uid,)).fetchone()[0]:
            return {"error":"frozen"}
        if db.execute("SELECT COUNT(*) FROM deposits WHERE status='pending' AND user_id=?", (uid,)).fetchone()[0] >= 3:
            return {"error":"limit"}
        address = _keeper_cfg().get("address", "")
        if not address:
            return {"error":"cashier"}
        cur = db.execute("INSERT INTO deposits(user_id,amount_gram,rub,created) VALUES(?,?,?,?)",
                         (uid, base, base, now()))
    return {"ok": True, "id": cur.lastrowid, "amount_stars": base,
            "requested_stars": base, "address": address}


conn.execute("CREATE TABLE IF NOT EXISTS star_withdrawals("
             "id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, "
             "address TEXT NOT NULL, peer_id TEXT, amount INTEGER NOT NULL, "
             "status TEXT NOT NULL DEFAULT 'processing', transfer_id TEXT, "
             "idempotency_key TEXT UNIQUE, error TEXT, created INTEGER NOT NULL, "
             "finished INTEGER DEFAULT 0)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_star_withdrawals_user "
             "ON star_withdrawals(user_id,id)")
conn.commit()


class KeeperError(Exception):
    def __init__(self, message: str, uncertain: bool = False):
        super().__init__(message)
        self.uncertain = uncertain


def _keeper_api(path: str, body=None) -> dict:
    """Единый вызов OceanKeeper; HTTP/JSON-ошибки отделены от неизвестного исхода."""
    cfg = _keeper_cfg()
    cookie, pin = cfg.get("cookie", ""), cfg.get("pin", "")
    if not cookie:
        raise KeeperError("cashier")

    def call() -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"{KEEPER_API}/{path}", data=data,
            headers={"Cookie": cookie, "X-OceanKeeper": "1",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=25) as response:
                result = json.loads(response.read().decode())
        except urllib.error.HTTPError as e:
            try:
                result = json.loads(e.read().decode())
            except Exception:
                result = {}
            raise KeeperError(str(result.get("error") or f"keeper_http_{e.code}")[:180], e.code >= 500)
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            raise KeeperError("keeper_unknown", True) from e
        if result.get("ok") is False:
            raise KeeperError(str(result.get("error") or result.get("need") or "keeper_error")[:180])
        return result

    try:
        result = call()
    except KeeperError as e:
        # Повтор с тем же idempotency key безопасен после разблокировки кассы.
        if not e.uncertain and pin and path != "pin/unlock" and "unlock" in str(e).lower():
            unlock_data = json.dumps({"pin": pin}).encode()
            req = urllib.request.Request(
                f"{KEEPER_API}/pin/unlock", data=unlock_data,
                headers={"Cookie": cookie, "X-OceanKeeper": "1", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=25):
                    pass
            except Exception as unlock_error:
                raise KeeperError("keeper_locked") from unlock_error
            result = call()
        else:
            raise
    return result


def keeper_resolve(address: str) -> dict:
    result = _keeper_api("resolve?q=" + urllib.parse.quote(address, safe=""))
    peer = result.get("peer") or {}
    if not peer.get("id"):
        raise KeeperError("address")
    return peer


def save_keeper_address(uid: int, address: str) -> dict:
    address = (address or "").strip()[:128]
    if not address:
        return {"error": "address"}
    conn.execute("UPDATE players SET keeper_address=? WHERE user_id=?", (address, uid))
    conn.commit()
    return {"ok": True, "address": address}


def star_withdrawal_history(uid: int, limit: int = 20) -> list:
    return [dict(r) for r in conn.execute(
        "SELECT id,address,amount,status,transfer_id,error,created,finished "
        "FROM star_withdrawals WHERE user_id=? ORDER BY id DESC LIMIT ?",
        (uid, max(1, min(50, int(limit))))).fetchall()]


def withdraw_stars(uid: int, address: str, amount) -> dict:
    """Списать звёзды и выполнить реальный Keeper transfer с защитой от повтора."""
    address = (address or "").strip()
    if not address or len(address) > 128:
        return {"error": "address"}
    try:
        amount = int(amount)
        if amount < 1:
            raise ValueError
    except (TypeError, ValueError):
        return {"error": "amount"}
    p = get_player(uid)
    if not p:
        return {"error": "player"}
    if payments.paused(conn,"withdrawals"):
        return {"error":"withdrawals_paused"}
    if is_blocked(uid) or user_flags(uid)["freeze_wd"]:
        return {"error": "withdraw_frozen"}
    try:
        peer = keeper_resolve(address)
    except KeeperError as e:
        return {"error": "keeper_unknown" if e.uncertain else str(e)}
    with bonuses.write(DB_PATH) as db:
        if payments.paused(db,"withdrawals"):
            return {"error":"withdrawals_paused"}
        changed = db.execute(
            "UPDATE players SET balance=balance-?,keeper_address=? WHERE user_id=? AND balance>=?",
            (amount, address, uid, amount)).rowcount
        if not changed:
            return {"error": "money"}
        cur = db.execute(
            "INSERT INTO star_withdrawals(user_id,address,peer_id,amount,status,idempotency_key,created) "
            "VALUES(?,?,?,?,'processing',?,?)",
            (uid, address, str(peer["id"]), amount,
             "casino-stars-" + _secrets.token_hex(16), now()))
        order_id = cur.lastrowid
        key = db.execute("SELECT idempotency_key FROM star_withdrawals WHERE id=?", (order_id,)).fetchone()[0]
    try:
        result = _keeper_api("transfer", {
            "to": peer["id"], "coin": "stars", "amount": str(amount),
            "comment": f"Вывод из Ocean Casino #{order_id}",
            "pin": _keeper_cfg().get("pin", ""), "key": key})
        transfer = result.get("transfer") or {}
        if not transfer.get("id"):
            raise KeeperError("keeper_unknown", True)
    except KeeperError as e:
        if e.uncertain:
            conn.execute("UPDATE star_withdrawals SET error=? WHERE id=? AND status='processing'",
                         ("status_unknown", order_id))
            conn.commit()
            return {"ok": True, "status": "processing", "order_id": order_id,
                    "withdrawal": dict(conn.execute("SELECT * FROM star_withdrawals WHERE id=?", (order_id,)).fetchone())}
        with _lock:
            conn.execute("UPDATE players SET balance=balance+? WHERE user_id=?", (amount, uid))
            conn.execute("UPDATE star_withdrawals SET status='failed',error=?,finished=? "
                         "WHERE id=? AND status='processing'", (str(e)[:180], now(), order_id))
            conn.commit()
        return {"error": str(e), "order_id": order_id, "refunded": True}
    conn.execute("UPDATE star_withdrawals SET status='sent',transfer_id=?,error=NULL,finished=? "
                 "WHERE id=? AND status='processing'",
                 (str(transfer["id"]), now(), order_id))
    conn.commit()
    return {"ok": True, "status": "sent", "order_id": order_id,
            "transfer_id": str(transfer["id"]),
            "withdrawal": dict(conn.execute("SELECT * FROM star_withdrawals WHERE id=?", (order_id,)).fetchone())}


casino_staff.install(conn)

_dep_wait = {}   # uid -> True, ждём ввод суммы
_keeper_warned = {"ts": 0}


def _keeper_cfg() -> dict:
    try:
        with open(KEEPER_CFG, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def keeper_gram() -> float:
    """Баланс кассы в GRAM через API OceanKeeper. -1 = сессия мертва."""
    cfg = _keeper_cfg()
    cookie, pin = cfg.get("cookie", ""), cfg.get("pin", "")
    if not cookie:
        return -1.0

    def call(path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"{KEEPER_API}/{path}", data=data,
            headers={"Cookie": cookie, "X-OceanKeeper": "1",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode())

    try:
        w = call("wallet")
        if w.get("need") == "unlock" and pin:
            call("pin/unlock", {"pin": pin})
            w = call("wallet")
        if not w.get("ok"):
            return -1.0
        return float(w.get("gram", 0))
    except Exception:
        return -1.0


def gram_rub() -> float:
    """Совместимость старых endpoint'ов: новая единица пополнения — звезда, без курса."""
    return 1.0


_keeper_last = {"gram": None}


def _dep_credit_from_history() -> int:
    """Зачисляем stars по фактическим входящим Keeper-транзакциям истории.

    Прямой перевод на адрес появляется в history даже когда wallet.stars не меняется
    синхронно. Отправитель идентифицируется по нику (Keeper привязан к Telegram),
    заявка — по точной сумме; keeper_tx_id гарантирует зачисление ровно один раз.
    """
    try:
        history = _keeper_api("history")
    except Exception:
        return 0
    incoming = []
    for tx in history.get("items") or []:
        if (tx.get("type") != "in" or tx.get("coin") != "stars" or
                tx.get("status") != "done" or not tx.get("id")):
            continue
        try:
            amount = float(tx.get("amount") or 0)
        except (TypeError, ValueError):
            continue
        if amount > 0:
            incoming.append((str(tx["id"]), amount, tx.get("peer") or {}))
    if not incoming:
        return 0
    processed = {str(r["keeper_tx_id"]) for r in conn.execute(
        "SELECT keeper_tx_id FROM deposits WHERE keeper_tx_id<>''")}
    processed.update(r[0] for r in conn.execute("SELECT tx FROM keeper_held"))
    pending = conn.execute("SELECT * FROM deposits WHERE status='pending' AND id NOT IN (SELECT deposit FROM keeper_held) ORDER BY id").fetchall()

    def _sender_uid(peer: dict):
        """Идентификация отправителя: Keeper привязан к Telegram — совпадает ник или id."""
        username = str(peer.get("username") or "").strip().lstrip("@").lower()
        if username:
            r = conn.execute("SELECT user_id FROM players WHERE nick=?", (username,)).fetchone()
            if r:
                return r["user_id"]
        peer_id = peer.get("id")
        if peer_id is not None:
            try:
                peer_id = int(peer_id)
            except (TypeError, ValueError):
                peer_id = None
            if peer_id is not None and conn.execute(
                    "SELECT 1 FROM players WHERE user_id=?", (peer_id,)).fetchone():
                return peer_id
        return None

    credited = 0
    for tx_id, amount, peer in incoming:
        if tx_id in processed:
            continue
        sender = _sender_uid(peer)
        if sender is None:
            continue
        # Только заявки отправителя и только точная сумма: чужой перевод не зачтётся.
        row = next((r for r in pending if r["user_id"] == sender and
                    abs(float(r["amount_gram"]) - amount) <= 0.011), None)
        if not row:
            continue
        with bonuses.write(DB_PATH) as db:
            if payments.paused(db,"deposits"):
                # Persist matched payments even if they roll off Keeper history.
                db.execute("INSERT OR IGNORE INTO keeper_held(deposit,tx,peer) VALUES(?,?,?)",
                           (row["id"],tx_id,json.dumps({k:peer.get(k) for k in ("id","username","name")})))
                processed.add(tx_id)
                pending.remove(row)
                continue
            if not bonuses.credit(db, row["id"], tx_id, peer, now()):
                continue
        credited += 1
        _dep_notify.append((row["user_id"], row["rub"], row["amount_gram"]))
        processed.add(tx_id)
        pending = [r for r in pending if r["id"] != row["id"]]
    return credited


def _dep_credit_loop() -> int:
    """Зачисление только по stars-транзакциям истории с идентификацией отправителя."""
    released=[]
    if conn.execute("SELECT 1 FROM keeper_held LIMIT 1").fetchone():
        with bonuses.write(DB_PATH) as db:
            if not payments.paused(db,"deposits"):
                for r in db.execute("""SELECT h.*,d.user_id,d.rub,d.amount_gram FROM keeper_held h
                                       JOIN deposits d ON d.id=h.deposit ORDER BY h.deposit""").fetchall():
                    if bonuses.credit(db,r["deposit"],r["tx"],json.loads(r["peer"]),now()):
                        db.execute("DELETE FROM keeper_held WHERE deposit=?",(r["deposit"],))
                        released.append((r["user_id"],r["rub"],r["amount_gram"]))
        _dep_notify.extend(released)
    return len(released)+_dep_credit_from_history()


_dep_notify: list = []


async def _keeper_worker() -> None:
    await asyncio.sleep(10)
    while True:
        if payments.paused(conn,"deposits") and payments.paused(conn,"withdrawals"):
            await asyncio.sleep(60)
            continue
        try:
            n = await asyncio.to_thread(_dep_credit_loop)
            while _dep_notify:
                uid, rub, gram = _dep_notify.pop(0)
                try:
                    await notify_send(ADMIN_ID, f"💳 Пополнение: игрок {uid} получил +{rub} ⭐ (платёж {gram:g}).")
                except Exception:
                    pass
            if n == 0 and keeper_gram() < 0 and now() - _keeper_warned["ts"] > 3600:
                _keeper_warned["ts"] = now()
                try:
                    await notify_send(ADMIN_ID, "⚠️ OceanKeeper: сессия кассы недоступна (нужен новый вход).")
                except Exception:
                    pass
        except Exception:
            pass
        await asyncio.sleep(20)


# ---------------- вход на сайте (авторизация через OceanGram) ----------------
@dp.callback_query(F.data.startswith("auth:"))
async def cb_auth(q: CallbackQuery):
    try:
        _, act, rid = q.data.split(":")
        rid = int(rid)
    except ValueError:
        await q.answer("Ошибка", show_alert=True); return
    r = conn.execute("SELECT * FROM auth_requests WHERE id=?", (rid,)).fetchone()
    if not r or r["status"] != "pending" or r["expires_at"] < now():
        await q.answer("Запрос уже недействителен", show_alert=True); return
    if q.from_user.id != r["user_id"]:
        await q.answer("Это не твой запрос входа", show_alert=True); return
    if act == "ok":
        token = make_app_token(r["user_id"])
        conn.execute("UPDATE auth_requests SET status='ok', token=? WHERE id=?", (token, rid))
        conn.commit()
        await q.answer("✅ Вход разрешён")
        try:
            await q.message.edit_text(
                "✅ Вход на сайте казино подтверждён.\nВозвращайся в браузер — ты внутри.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
        except Exception:
            pass
    else:
        conn.execute("UPDATE auth_requests SET status='denied' WHERE id=?", (rid,))
        conn.commit()
        await q.answer("Отклонено")
        try:
            await q.message.edit_text(
                "❌ Вход отклонён. Если это был не ты — просто ничего не делай.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
        except Exception:
            pass


# Register support before the deposit amount handler.
support_start = casino_staff.attach(runtime_sys.modules[__name__])


@dp.callback_query(F.data == "dep")
async def cb_dep(q: CallbackQuery):
    if q.from_user is None:
        return
    ensure_player(q.from_user)
    if payments.paused(conn,"deposits"):
        await q.answer("Пополнение временно отключено",show_alert=True)
        return
    with bonuses.write(DB_PATH) as db:
        db.execute("DELETE FROM help_drafts WHERE uid=?", (q.from_user.id,))
    _dep_wait[q.from_user.id] = True
    await q.answer()
    await q.message.answer(
        "💳 Пополнение баланса\n\n"
        "Валюта казино — звёзды, без курса и пересчёта.\n"
        "Введи целое число — сколько звёзд хочешь внести (минимум 1).")


@dp.message(lambda m: m.from_user is not None and m.from_user.id in _dep_wait
            and not (m.text or "").startswith("/")
            and m.chat.type == "private")
async def dep_amount(m: Message):
    _dep_wait.pop(m.from_user.id, None)
    cfg = _keeper_cfg()
    addr = cfg.get("address", "")
    try:
        amt = int((m.text or "").strip())
        if amt < 1:
            raise ValueError
    except ValueError:
        await m.answer("Нужно целое число звёзд ≥ 1, например: 100")
        return
    dep = create_deposit(m.from_user.id, amt)
    if dep.get("error")=="deposits_paused":
        await m.answer("Пополнение временно отключено.")
        return
    if not dep.get("ok"):
        text = "У тебя уже 3 неоплаченные заявки." if dep.get("error") == "limit" else "Не удалось создать заявку. Попробуй другую сумму."
        await m.answer(text)
        return
    await m.answer(
        f"🧾 Заявка #{dep['id']} создана.\n\n"
        f"Для идентификации отправь ровно <b>{dep['amount_stars']} ⭐</b> на адрес кассы:\n"
        f"<code>{dep['address']}</code>\n\n"
        f"На баланс казино будет зачислено {dep['amount_stars']} ⭐. Платёж распознаётся автоматически по твоему нику — отправлять нужно с того же аккаунта, с которого ты авторизован.",
        parse_mode="HTML")


@dp.message(Command("deps"))
async def cmd_deps(m: Message):
    if not is_admin(m.from_user.id):
        return
    rows = conn.execute("SELECT * FROM deposits WHERE status='pending' ORDER BY id").fetchall()
    if not rows:
        await m.answer("Активных заявок на пополнение нет.")
        return
    g = keeper_gram()
    lines = [f"#{r['id']} uid {r['user_id']}: {r['amount_gram']} GRAM → {r['rub']} {CUR}" for r in rows]
    await m.answer(f"⏳ Заявки на пополнение (касса: {g} GRAM):\n" + "\n".join(lines))


@dp.message(Command("gramrate"))
async def cmd_gramrate(m: Message):
    if not is_admin(m.from_user.id):
        return
    parts = (m.text or "").split()
    if len(parts) < 2:
        await m.answer(f"Курс: 1 GRAM = {gram_rub():g} {CUR}. Формат: /gramrate 200")
        return
    try:
        v = float(parts[1].replace(",", "."))
    except ValueError:
        await m.answer("Число, например: /gramrate 200")
        return
    conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('gram_rub', ?)", (str(v),))
    conn.commit()
    await m.answer(f"✅ Курс: 1 GRAM = {v:g} {CUR}")


# ---------------- команды ----------------
def kb_main(uid: int) -> InlineKeyboardMarkup:
    token = make_app_token(uid)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎰 Открыть казино", web_app=WebAppInfo(url=f"{APP_URL}/?t={token}"))],
        [InlineKeyboardButton(text="💳 Пополнить баланс", callback_data="dep")],
        [InlineKeyboardButton(text="Поддержка", callback_data="help:menu")],
    ])


@dp.message(CommandStart())
async def cmd_start(m: Message):
    if m.chat.type == "private":
        args = (m.text or "").split(maxsplit=1)
        if args[1:] == ["support"]:
            return await support_start(m)
        _dep_wait.pop(m.from_user.id, None)
        with bonuses.write(DB_PATH) as db:
            db.execute("DELETE FROM help_drafts WHERE uid=?", (m.from_user.id,))
        if len(args) == 2 and args[1].startswith("ref_"):
            u = m.from_user
            with bonuses.write(DB_PATH) as db:
                bonuses.register(db, u.id, u.first_name or "", (u.username or "").lower(),
                                 now(), args[1][4:].strip())
    ensure_player(m.from_user)
    if m.chat.type != "private":
        await m.answer("Казино доступно в личке у бота. Пиши мне в ЛС — и поиграем~")
        return
    await m.answer(
        "🎰 Добро пожаловать в NFT-казино!\n\n"
        "Валюта — звёзды, призы — настоящие Telegram NFT-подарки 🎁\n"
        "Кейсы, апгрейдер, рулетка, краш и слоты внутри.\n\n"
        "Пополнение через Keeper · Поддержка /support",
        reply_markup=kb_main(m.from_user.id))


@dp.message(Command("balance", "баланс"))
async def cmd_balance(m: Message):
    ensure_player(m.from_user)
    p = get_player(m.from_user.id)
    state = " (заблокирован)" if p["blocked"] else ""
    inv = conn.execute("SELECT item, count FROM visible_inventory WHERE user_id=? AND count>0",
                       (m.from_user.id,)).fetchall()
    inv_txt = "\n".join(f"  {gift_label(r['item'])}" + (f" ×{r['count']}" if r["count"] > 1 else "")
                        for r in inv) or "  пусто"
    await m.answer(f"💰 Баланс: {p['balance']} {CUR}{state}\n\nИнвентарь:\n{inv_txt}",
                   reply_markup=kb_main(m.from_user.id))


def _admin_target(m: Message):
    parts = (m.text or "").split()
    if len(parts) < 2:
        return None, "Укажи ник: @username"
    uid = resolve_nick(parts[1])
    if not uid:
        return None, "Не нашёл такого игрока. Пусть сначала напишет боту /start"
    return uid, None


@dp.message(Command("give", "givemoney"))
async def cmd_give(m: Message):
    if not is_admin(m.from_user.id):
        return
    parts = (m.text or "").split()
    if len(parts) < 3:
        await m.answer("Формат: /give @username <сумма в звёздах>")
        return
    uid = resolve_nick(parts[1])
    if not uid:
        await m.answer("Не нашёл игрока. Пусть сначала напишет /start боту")
        return
    try:
        amt = int(parts[2])
    except ValueError:
        await m.answer("Сумма — целое число")
        return
    add_balance(uid, amt)
    await m.answer(f"✅ Выдано {amt} {CUR} → @{parts[1].lstrip('@')} (id {uid})")
    try:
        await notify_send(uid, f"💰 Тебе зачислено {amt} {CUR}. Заходи в казино!")
    except Exception:
        pass


@dp.message(Command("take"))
async def cmd_take(m: Message):
    if not is_admin(m.from_user.id):
        return
    parts = (m.text or "").split()
    if len(parts) < 3:
        await m.answer("Формат: /take @username <сумма>")
        return
    uid = resolve_nick(parts[1])
    if not uid:
        await m.answer("Не нашёл игрока")
        return
    try:
        amt = int(parts[2])
    except ValueError:
        await m.answer("Сумма — целое число")
        return
    p = get_player(uid)
    amt = min(amt, p["balance"])
    add_balance(uid, -amt)
    await m.answer(f"✅ Списано {amt} {CUR} с @{parts[1].lstrip('@')}")


@dp.message(Command("block", "блок"))
async def cmd_block(m: Message):
    if not is_admin(m.from_user.id):
        return
    uid, err = _admin_target(m)
    if err:
        await m.answer(err)
        return
    conn.execute("UPDATE players SET blocked=1 WHERE user_id=?", (uid,))
    conn.commit()
    await m.answer(f"🚫 Игрок {uid} заблокирован")


@dp.message(Command("unblock", "разблок"))
async def cmd_unblock(m: Message):
    if not is_admin(m.from_user.id):
        return
    uid, err = _admin_target(m)
    if err:
        await m.answer(err)
        return
    conn.execute("UPDATE players SET blocked=0 WHERE user_id=?", (uid,))
    conn.commit()
    await m.answer(f"✅ Игрок {uid} разблокирован")


@dp.message(Command("rate"))
async def cmd_rate(m: Message):
    if not is_admin(m.from_user.id):
        return
    n = refresh_catalog()
    await m.answer(f"Игра идёт на звёзды без курса. Business-склад обновлён: {n} экземпляров.")


@dp.message(Command("gifts", "каталог"))
async def cmd_gifts(m: Message):
    rows = catalog()
    if not rows:
        await m.answer("Каталог пуст. Админ: /rate для загрузки.")
        return
    txt = "\n".join(f"{r['emoji']} {r['price_rub']} {CUR} (⭐{r['stars']})" for r in rows[:40])
    await m.answer(f"🎁 Каталог подарков в звёздах:\n{txt}")


@dp.message(Command("cstats"))
async def cmd_cstats(m: Message):
    if not is_admin(m.from_user.id):
        return
    players = conn.execute("SELECT COUNT(*) c FROM players").fetchone()["c"]
    blocked = conn.execute("SELECT COUNT(*) c FROM players WHERE blocked=1").fetchone()["c"]
    in_circ = conn.execute("SELECT COALESCE(SUM(balance),0) s FROM players").fetchone()["s"]
    games = conn.execute("SELECT COUNT(*) c FROM bets").fetchone()["c"]
    profit = conn.execute("SELECT COALESCE(SUM(bet-result),0) s FROM bets").fetchone()["s"]
    wd = conn.execute("SELECT COUNT(*) c FROM withdraw_orders WHERE status='pending'").fetchone()["c"]
    await m.answer(
        f"📊 Статистика казино:\n"
        f"Игроков: {players} (заблокировано: {blocked})\n"
        f"Рублей в обороте: {in_circ} {CUR}\n"
        f"Игр сыграно: {games}\n"
        f"Профит казино: {profit} {CUR}\n"
        f"Свободный банк: {bank_free()} {CUR}\n"
        f"Потолок выплаты: {max_win_cap() or '∞'} {CUR}\n"
        f"Заявок на вывод: {wd}\n"
        "Валюта: звёзды")


# ---------------- вывод подарков ----------------
async def _gift_worker() -> None:
    """Автовыдача конкретного зарезервированного Business NFT через transferGift."""
    # A previous process may have exited after OceanGram accepted the transfer.
    conn.execute("UPDATE withdraw_orders SET status='uncertain' WHERE status='processing'")
    conn.commit()
    while True:
        try:
            # Жёсткий предполётный барьер: без verified @dustw даже approved-заявка не обрабатывается.
            if payments.paused(conn,"withdrawals") or not delivery_ready():
                await asyncio.sleep(15)
                continue
            cfg = _delivery_cfg()
            rows = conn.execute("SELECT * FROM withdraw_orders WHERE status='approved' ORDER BY id LIMIT 1").fetchall()
            for row in rows:
                uid = int(row["user_id"])
                gid = row["gift_id"]
                item = None
                with bonuses.write(DB_PATH) as db:
                    claimed = payments.set_order_status(db,row["id"],"approved","processing")
                if claimed != "ok":
                    continue
                try:
                    if inv_count(uid, gid) < 1:
                        conn.execute("UPDATE withdraw_orders SET status='error', sent=? WHERE id=?", (now(), row["id"]))
                        stock_return(uid, gid)
                        await notify_send(ADMIN_ID, f"⚠️ Заказ {row['id']}: предмет уже отсутствует в инвентаре, отправка отменена")
                        conn.commit()
                        continue
                    item = stock_reserved(uid, gid)
                    if not item and stock_take(uid, gid):  # поддержка старых inventory-записей
                        item = stock_reserved(uid, gid)
                    if not item:
                        conn.execute("UPDATE withdraw_orders SET status='error', sent=? WHERE id=?", (now(), row["id"]))
                        conn.commit()
                        await notify_send(ADMIN_ID, f"⚠️ Заказ {row['id']}: на @dustw нет доступного экземпляра {gift_display_name(gid)}; инвентарь сохранён")
                        continue
                    gift_data = json.loads(item["gift_json"] or "{}")
                    r = await asyncio.to_thread(
                        tg_api_bot, cfg["token"], "transferGift",
                        business_connection_id=cfg["connection_id"],
                        owned_gift_id=item["owned_gift_id"],
                        new_owner_chat_id=uid,
                        star_count=int(gift_data.get("transfer_star_count") or 0))
                    if r.get("ok") and r.get("result") is True:
                        with bonuses.write(DB_PATH) as db:
                            removed=db.execute("UPDATE inventory SET count=count-1 WHERE user_id=? AND item=? AND count>0",
                                               (uid,gid)).rowcount
                            db.execute("DELETE FROM inventory WHERE user_id=? AND item=? AND count=0",(uid,gid))
                            db.execute("UPDATE gift_stock_items SET status='sent',updated=? WHERE owned_gift_id=?",
                                       (now(),item["owned_gift_id"]))
                            _recount_stock_locked(gid,db)
                            db.execute("UPDATE withdraw_orders SET status='sent',sent=? WHERE id=?",(now(),row["id"]))
                        if not removed:
                            await notify_send(ADMIN_ID, f"⚠️ Заказ {row['id']} отправлен, инвентарь требует проверки")
                    elif r.get("ok") is not False:
                        raise RuntimeError("Unknown delivery outcome")
                    else:
                        err = str(r.get("description") or "transferGift failed")[:300]
                        conn.execute("UPDATE withdraw_orders SET status='error', sent=? WHERE id=?", (now(), row["id"]))
                        conn.commit()
                        await notify_send(ADMIN_ID, f"⚠️ transferGift для заказа {row['id']} не выполнен: {err}. Инвентарь сохранён")
                except Exception as exc:
                    # No definite API result. Keep the reservation; never resend automatically.
                    conn.execute("UPDATE withdraw_orders SET status='uncertain' WHERE id=? AND status='processing'",(row["id"],))
                    conn.commit()
                    logging.warning("Gift delivery needs review for order %s (%s)",row["id"],type(exc).__name__)
        except Exception as e:
            print("gift worker error:", e)
        await asyncio.sleep(15)


@dp.message(Command("wd", "withdraws"))
async def cmd_wd(m: Message):
    """Список заявок на вывод. /wd ok <id> — подтвердить, /wd no <id> — отклонить."""
    if not is_admin(m.from_user.id):
        return
    parts = (m.text or "").split()
    if len(parts) >= 3 and parts[1] in ("ok", "no"):
        try:
            oid = int(parts[2])
        except ValueError:
            await m.answer("id числом")
            return
        st = "approved" if parts[1] == "ok" else "declined"
        with bonuses.write(DB_PATH) as db:
            changed=payments.set_order_status(db,oid,"pending",st)
        if changed=="withdrawals_paused":
            await m.answer("Вывод временно отключён для всех.")
            return
        if changed!="ok":
            await m.answer("Заявка уже обработана или отсутствует.")
            return
        await m.answer(f"Заявка {oid} → {st}")
        return
    rows = conn.execute("SELECT * FROM withdraw_orders WHERE status='pending' ORDER BY id").fetchall()
    if not rows:
        await m.answer("Нет заявок на вывод")
        return
    txt = "\n".join(f"#{r['id']} uid {r['user_id']} — {gift_label(r['gift_id'])}"
                    for r in rows[:20])
    await m.answer(f"Заявки на вывод:\n{txt}\n\n/wd ok <id> — подтвердить, /wd no <id> — отклонить")


# ---------------- донаты через подарки ----------------
DONATE_TIERS = (
    (100, 5000, "легендарный \u2b50"),
    (500, 2000, "эпический \U0001f48e"),
    (2000, 500, "редкий \U0001f531"),
    (10**9, 100, "обычный \U0001f381"),
)


class _MiniUser:
    def __init__(self, d):
        self.id = d.get("id") or 0
        self.first_name = d.get("first_name") or ""
        self.username = d.get("username")


def _gift_rarity(gift: dict) -> int:
    vals = []
    for part in ("backdrop", "model", "symbol"):
        rp = (gift.get(part) or {}).get("rarity_per_mille")
        if isinstance(rp, int):
            vals.append(rp)
    return min(vals) if vals else 10**9


def _donate_chips(gift: dict) -> int:
    r = _gift_rarity(gift)
    for mx, chips, _ in DONATE_TIERS:
        if r <= mx:
            return chips
    return 100


def _gift_title(gift: dict) -> str:
    return gift.get("name") or gift.get("base_name") or "подарок"


def _donate_chat() -> int:
    r = conn.execute("SELECT value FROM settings WHERE key='donate_chat_id'").fetchone()
    try:
        return int(r["value"]) if r else 0
    except Exception:
        return 0


def check_donations() -> int:
    if payments.paused(conn,"deposits"):
        return 0
    chat_id = _donate_chat()
    if not chat_id:
        return 0
    try:
        data = tg_api("getChatGifts", chat_id=chat_id)
    except Exception:
        return 0
    gifts = ((data or {}).get("result") or {}).get("gifts") or []
    credited = 0
    for g in gifts:
        oid = str(g.get("owned_gift_id") or "")
        if not oid:
            continue
        if conn.execute("SELECT 1 FROM donations WHERE owned_gift_id=?", (oid,)).fetchone():
            continue
        su = g.get("sender_user") or {}
        sender_id = su.get("id") or 0
        gift = g.get("gift") or {}
        chips = _donate_chips(gift)
        if sender_id and not is_blocked(sender_id):
            ensure_player(_MiniUser(su))
        with bonuses.write(DB_PATH) as db:
            if payments.paused(db,"deposits"):
                break
            db.execute(
                "INSERT INTO donations(owned_gift_id,sender_id,sender_username,sender_name,gift_title,gift_number,chips,ts) VALUES(?,?,?,?,?,?,?,?)",
                (oid, sender_id, su.get("username") or "", su.get("first_name") or "",
                 _gift_title(gift), gift.get("number"), chips, now()))
            if sender_id and not is_blocked(sender_id):
                db.execute("UPDATE players SET balance=balance+?,earned_total=earned_total+? WHERE user_id=?", (chips,chips,sender_id))
        credited += 1
    return credited


@dp.message(Command("market"))
async def cmd_market(m: Message):
    if not is_admin(m.from_user.id):
        return
    n = conn.execute("SELECT COUNT(*) c FROM gifts_market").fetchone()["c"]
    usd = _setting("usd_rub", "?")
    tiers = json.loads(_setting("market_tiers", "{}"))
    floors = json.loads(_setting("market_floors", "{}"))
    lines = [f"Маркет: usd={usd}₽, флоров {len(floors)}, точных привязок {n}"]
    try:
        ocean_ts = _setting("ocean_ts", "0")
        age = (now() - int(float(ocean_ts))) // 60 if ocean_ts else None
        ofloors = json.loads(_setting("ocean_floors", "{}"))
        otitles = json.loads(_setting("gift_titles", "{}"))
        lines.append(f"Маркет OceanGram: флор {_setting('ocean_floor', '0')}₽, "
                     f"коллекций с ценой {len(ofloors)}/{len(otitles)}, обновлён {age} мин назад")
        for t, p in sorted(ofloors.items(), key=lambda x: x[1]):
            lines.append(f"  {t} = {p:,}₽")
    except Exception:
        pass
    lines += ["", "Тиры (звёзды → коллекция, цена ₽):"]
    if tiers:
        for stars, slug in sorted(tiers.items(), key=lambda x: int(x[0])):
            lines.append(f"  {stars}★ → {slug} = {floors.get(slug, 0):,}₽")
    else:
        lines.append("  не заданы")
    lines.append("")
    lines.append("Задать: /setmarket <звёзды> <slug> (напр. /setmarket 150 chillflame), убрать: /setmarket 150 -")
    await m.answer("\n".join(lines))


@dp.message(Command("setmarket"))
async def cmd_setmarket(m: Message):
    if not is_admin(m.from_user.id):
        return
    parts = (m.text or "").split()
    if len(parts) != 3 or not parts[1].isdigit():
        await m.answer("Формат: /setmarket <звёзды> <slug>\nСписок коллекций: https://atlannn.github.io/telegram-gifts-floor-price/api/v1/index.json")
        return
    stars, slug = parts[1], parts[2].lower()
    tiers = json.loads(_setting("market_tiers", "{}"))
    if slug == "-":
        tiers.pop(stars, None)
        conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('market_tiers', ?)", (json.dumps(tiers),))
        conn.commit()
        await m.answer(f"Тир {stars}★ убран")
        return
    floors = json.loads(_setting("market_floors", "{}"))
    if slug not in floors:
        await m.answer(f"Коллекция {slug} не найдена в флорах. Список: index.json API")
        return
    tiers[stars] = slug
    conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('market_tiers', ?)", (json.dumps(tiers),))
    conn.commit()
    await m.answer(f"Тир {stars}★ → {slug} = {floors[slug]:,}₽")


async def _stock_worker() -> None:
    """Периодически сверяет склад @dustw, не затрагивая резервы."""
    while True:
        await asyncio.sleep(60)
        try:
            await asyncio.to_thread(refresh_market_catalog)
            await asyncio.to_thread(refresh_catalog)
        except Exception as e:
            logging.warning("Stock worker failed (%s)", type(e).__name__)


async def _donate_worker() -> None:
    await asyncio.sleep(20)
    while True:
        try:
            check_donations()
        except Exception:
            pass
        try:
            upgrade_sweep()
        except Exception:
            pass
        try:
            refresh_market()
        except Exception:
            pass
        try:
            refresh_ocean_market()
        except Exception:
            pass
        await asyncio.sleep(45)


@dp.message(Command("donate", "\u0434\u043e\u043d\u0430\u0442"))
async def cmd_donate(m: Message):
    if payments.paused(conn,"deposits"):
        await m.answer("Пополнение временно отключено.")
        return
    chat_id = _donate_chat()
    if not chat_id:
        await m.answer("\U0001f381 Донат-подарки скоро подключим.")
        return
    lines = "\n".join(f"{icon} {name} — {chips}" for mx, chips, (name, icon) in
                       [(mx, chips, (t.rsplit(" ", 1)[0], t.rsplit(" ", 1)[1])) for mx, chips, t in DONATE_TIERS])
    await m.answer(
        "\U0001f381 <b>Донат подарками</b>\n\n"
        "Кинь подарок в чат казино (id <code>%d</code>) — бот увидит его сам и начислит фишки на баланс.\n\n"
        "<b>Тариф по редкости:</b>\n%s\n\n"
        "/donors — топ донатеров" % (chat_id, lines),
        parse_mode="HTML")


@dp.message(Command("donors", "\u0434\u043e\u043d\u043e\u0440\u0441"))
async def cmd_donors(m: Message):
    rows = conn.execute(
        "SELECT COALESCE(NULLIF(sender_username,''), CAST(sender_id AS TEXT)) AS who, "
        "MAX(sender_name) AS nm, SUM(chips) AS total, COUNT(*) AS cnt "
        "FROM donations GROUP BY sender_id ORDER BY total DESC LIMIT 10").fetchall()
    if not rows:
        await m.answer("\U0001f4cb Донатеров пока нет. Стань первым: /donate")
        return
    lines = [f"{i}. {r['nm'] or r['who']} — {r['total']} ({r['cnt']})" for i, r in enumerate(rows, 1)]
    await m.answer("\U0001f4cb <b>Топ донатеров</b> (сумма, кол-во подарков):\n" + "\n".join(lines),
                   parse_mode="HTML")


@dp.message(Command("setdonatechat"))
async def cmd_setdonatechat(m: Message):
    if not is_admin(m.from_user.id):
        return
    parts = (m.text or "").split()
    if len(parts) < 2:
        cur = _donate_chat()
        await m.answer(f"Текущий донат-чат: {cur or 'не задан'}. Формат: /setdonatechat <id чата>")
        return
    try:
        cid = int(parts[1])
    except ValueError:
        await m.answer("Нужен числовой id чата")
        return
    conn.execute("INSERT INTO settings(key,value) VALUES('donate_chat_id',?) "
                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(cid),))
    conn.commit()
    await m.answer(f"\u2705 Донат-чат: {cid}. Подарки из него будут конвертироваться в фишки.")


async def main():
    # Never serve historical inventory before the first successful owner sync.
    _invalidate_business_stock()
    await asyncio.to_thread(refresh_market_catalog)
    await asyncio.to_thread(refresh_catalog)
    asyncio.create_task(_stock_worker())
    asyncio.create_task(_gift_worker())
    asyncio.create_task(_donate_worker())
    asyncio.create_task(_keeper_worker())
    asyncio.create_task(casino_staff.worker(runtime_sys.modules[__name__]))
    if os.path.isfile("/opt/casino-bot/.business-hook-until"):
        import lude_hook, sys
        await lude_hook.run(sys.modules[__name__])
    logging.info("Starting casino polling with Business updates")
    await dp.start_polling(bot, allowed_updates=BUSINESS_UPDATES)


if __name__ == "__main__":
    asyncio.run(main())
