#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mini-app server для NFT-казино — 127.0.0.1:8098."""
import asyncio
import json
import sys
import time

sys.path.insert(0, "/opt/casino-bot")
import aiohttp
from aiohttp import web

import casino_bot as cb
import staff_api
import forge
import bonuses

TOKEN_TTL = 300  # сек

AUTH_BOT_TOKEN = ""
try:
    AUTH_BOT_TOKEN = json.load(open("/opt/casino-app/authbot.json", encoding="utf-8")).get("token", "")
except Exception:
    AUTH_BOT_TOKEN = ""


def auth(request) -> int | None:
    raw = request.query.get("t") or request.headers.get("X-Token")
    if not raw:
        return None
    row = cb.conn.execute("SELECT user_id, expires_at FROM app_tokens WHERE token=?", (raw,)).fetchone()
    if not row or row["expires_at"] < int(time.time()):
        return None
    cb.conn.execute("UPDATE app_tokens SET expires_at=? WHERE token=?",
                    (int(time.time()) + TOKEN_TTL, raw))
    cb.conn.commit()
    return row["user_id"]


async def handle_app(request):
    return web.FileResponse("/opt/casino-app/static/index.html")


async def handle_root(request):
    if request.query.get("t"):
        return web.FileResponse("/opt/casino-app/static/index.html")
    return web.FileResponse("/opt/casino-app/static/login.html")


async def handle_auth(request):
    t = request.query.get("t", "")
    row = cb.conn.execute("SELECT user_id, expires_at FROM app_tokens WHERE token=?", (t,)).fetchone()
    if not row or row["expires_at"] < int(time.time()):
        return web.json_response({"ok": False, "error": "token"}, status=401)
    uid = row["user_id"]
    p = cb.get_player(uid)
    if not p:
        return web.json_response({"ok": False, "error": "player"}, status=403)
    new_t = "t_" + __import__("secrets").token_urlsafe(20)
    cb.conn.execute("UPDATE app_tokens SET token=?, expires_at=? WHERE token=?",
                    (new_t, int(time.time()) + TOKEN_TTL, t))
    cb.conn.commit()
    return web.json_response({"ok": True, "uid": uid, "token": new_t,
                              "blocked": bool(p["blocked"])})


def gift_payload(row, price=None) -> dict:
    data = dict(row)
    try:
        appearance = json.loads(data.get("appearance") or "{}")
    except Exception:
        appearance = {}
    return {"gift_id": data.get("gift_id", ""), "stars": data.get("stars") or 0,
            "emoji": data.get("emoji") or "🎁", "price_rub": price if price is not None else data.get("price_rub") or 0,
            "has_img": data.get("has_img") or 0, "remaining_count": data.get("remaining_count") or 0,
            "reserved_count": data.get("reserved_count") or 0, "appearance": appearance,
            "name": cb.gift_display_name(data.get("gift_id", ""), appearance)}


def player_state(uid: int) -> dict:
    p = cb.get_player(uid)
    inv = [dict(cb.conn.execute("SELECT emoji, price_rub, has_img, appearance, remaining_count FROM visible_gifts WHERE gift_id=?",
                                (r["item"],)).fetchone() or {})
           for r in cb.conn.execute("SELECT item, count FROM visible_inventory WHERE user_id=? AND count>0",
                                    (uid,)).fetchall()]
    inventory = []
    sale_counts=cb.prize_sales.inventory(cb.conn,uid)
    cap=cb.max_win_cap()
    for r, meta in zip(cb.conn.execute("SELECT item, count FROM visible_inventory WHERE user_id=? AND count>0",
                                       (uid,)).fetchall(), inv):
        appearance = json.loads(meta.get("appearance") or "{}")
        name = cb.gift_display_name(r["item"], appearance)
        order=cb.active_withdrawal(cb.conn,uid,r["item"])
        sale_price=cb.eff_price(r["item"])
        inventory.append({"sellable": min(sale_counts.get(r["item"],0),r["count"]),
                          "sale_price": min(cap,sale_price) if cap else sale_price,
                          "withdrawal":dict(order) if order else None, "gift_id": r["item"], "count": r["count"], "name": name,
                          "emoji": meta.get("emoji", "🎁"),
                          "price_rub": cb.eff_price(r["item"]),
                          "has_img": meta.get("has_img", 0),
                          "remaining_count": meta.get("remaining_count", 0),
                          "appearance": appearance})
    return {"balance": p["balance"], "blocked": bool(p["blocked"]),
            "name": p["name"] or "", "nick": p["nick"] or "",
            "keeper_address": p["keeper_address"] or "",
            "games_played": p["games_played"], "games_won": p["games_won"],
            "earned_total": p["earned_total"] or 0, "lost_total": p["lost_total"] or 0,
            "rate": cb.get_rate(), "cur": cb.CUR, "inventory": inventory,
            "payments": cb.payments.state(cb.conn),
            "guest": uid == GUEST_UID,
            "cases": [{"key": k, "name": v["name"], "price": v["price"], "emoji": v["emoji"],
                       "lo": v.get("lo", 0), "hi": v.get("hi", 0),
                       "star_prize": v["price"] * 3 // 4}
                      for k, v in cb.CASES.items()]}


AUTH_TTL = 300

# ── ГОСТЕВОЙ РЕЖИМ (для видео) ──
GUEST_UID = 777000777
GUEST_KEY = cb.DEPLOY.get("guest_key") or None
GUEST_BALANCE = 1_000_000_000
# набор NFT для гостя: (gift_id, количество)
GUEST_INV = [
    ("9000000000000151", 3), ("9000000000000146", 3), ("9000000000000148", 3),
    ("9000000000000150", 3), ("9000000000000134", 3), ("9000000000000104", 3),
    ("9000000000000109", 3), ("9000000000000120", 3), ("9000000000000062", 3),
    ("9000000000000096", 3), ("9000000000000088", 3), ("9000000000000093", 3),
]

def guest_topup():
    cb.conn.execute("UPDATE players SET balance=? WHERE user_id=?", (GUEST_BALANCE, GUEST_UID))
    for gid, n in GUEST_INV:
        if gid in cb.HIDDEN_GIFTS:
            continue
        cb.conn.execute("INSERT INTO inventory(user_id,item,count) VALUES(?,?,?) "
                        "ON CONFLICT(user_id,item) DO UPDATE SET count=excluded.count",
                        (GUEST_UID, gid, n))
    cb.conn.commit()

@web.middleware
async def guest_middleware(request, handler):
    uid = auth(request)
    if uid == GUEST_UID:
        guest_topup()
    resp = await handler(request)
    if uid == GUEST_UID:
        guest_topup()
    return resp

async def handle_guest(request):
    if not GUEST_KEY or request.match_info.get("key") != GUEST_KEY:
        return web.Response(status=404, text="not found")
    cb.conn.execute("INSERT OR IGNORE INTO players(user_id,name,nick,created) VALUES(?,?,?,?)",
                    (GUEST_UID, "Гость", "guest", cb.now()))
    import secrets as _sec
    token = "t_guest_" + _sec.token_urlsafe(16)
    cb.conn.execute("INSERT INTO app_tokens(token,user_id,expires_at) VALUES(?,?,?)",
                    (token, GUEST_UID, int(time.time()) + 86400 * 30))
    cb.conn.commit()
    guest_topup()
    return web.HTTPFound("/?t=" + token)



async def tg_raw(token: str, method: str, payload: dict) -> dict:
    url = f"{cb.API_BASE}/bot{token}/{method}"
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=15)) as r:
                return await r.json()
    except Exception:
        return {}


async def tg_send(uid: int, text: str, keyboard: list) -> bool:
    token = AUTH_BOT_TOKEN or cb.BOT_TOKEN
    url = f"{cb.API_BASE}/bot{token}/sendMessage"
    payload = {"chat_id": uid, "text": text, "parse_mode": "HTML",
               "reply_markup": {"inline_keyboard": keyboard}}
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=15)) as r:
                return r.status == 200
    except Exception:
        return False


def auth_approve(row) -> str:
    token = "t_" + __import__("secrets").token_urlsafe(20)
    cb.conn.execute("UPDATE auth_requests SET status='ok', token=? WHERE id=?", (token, row["id"]))
    cb.conn.execute("INSERT INTO app_tokens(token, user_id, expires_at) VALUES(?,?,?)",
                    (token, row["user_id"], int(time.time()) + TOKEN_TTL))
    cb.conn.commit()
    return token


_authbot_offset = 0


async def authbot_worker():
    """Отдельный polling нужен только если auth-бот отличается от основного casino-бота."""
    global _authbot_offset
    if not AUTH_BOT_TOKEN or AUTH_BOT_TOKEN == cb.BOT_TOKEN:
        # Единый @ludebot: /start и auth:callback обрабатывает aiogram casino-bot.
        # Второй getUpdates здесь создавал Conflict и silently поглощал команды.
        return
    while True:
        try:
            res = await tg_raw(AUTH_BOT_TOKEN, "getUpdates",
                               {"offset": _authbot_offset, "timeout": 25,
                                "allowed_updates": ["callback_query"]})
            for u in res.get("result", []):
                _authbot_offset = max(_authbot_offset, u["update_id"] + 1)
                q = u.get("callback_query")
                if not q:
                    continue
                data = q.get("data", "")
                if not data.startswith("auth:"):
                    continue
                try:
                    _, act, rid = data.split(":")
                    rid = int(rid)
                except ValueError:
                    continue
                row = cb.conn.execute("SELECT * FROM auth_requests WHERE id=?", (rid,)).fetchone()
                msg = q.get("message") or {}
                cid = msg.get("chat", {}).get("id")
                mid = msg.get("message_id")

                async def ans(text, alert=False):
                    await tg_raw(AUTH_BOT_TOKEN, "answerCallbackQuery",
                                 {"callback_query_id": q["id"], "text": text, "show_alert": alert})

                if not row or row["status"] != "pending" or row["expires_at"] < int(time.time()):
                    await ans("Запрос уже недействителен", True)
                elif q.get("from", {}).get("id") != row["user_id"]:
                    await ans("Это не твой запрос входа", True)
                elif act == "ok":
                    auth_approve(row)
                    await ans("✅ Вход разрешён")
                    if cid and mid:
                        await tg_raw(AUTH_BOT_TOKEN, "editMessageText",
                                     {"chat_id": cid, "message_id": mid, "parse_mode": "HTML",
                                      "text": "✅ Вход на сайте казино подтверждён.\nВозвращайся в браузер — ты внутри.", "reply_markup": {"inline_keyboard": []}})
                else:
                    cb.conn.execute("UPDATE auth_requests SET status='denied' WHERE id=?", (rid,))
                    cb.conn.commit()
                    await ans("Отклонено")
                    if cid and mid:
                        await tg_raw(AUTH_BOT_TOKEN, "editMessageText",
                                     {"chat_id": cid, "message_id": mid, "parse_mode": "HTML",
                                      "text": "❌ Вход отклонён. Если это был не ты — просто ничего не делай.", "reply_markup": {"inline_keyboard": []}})
        except Exception as e:
            print("authbot worker:", e)
        await asyncio.sleep(2)


async def handle_login_start(request):
    data = await request.json()
    nick = str(data.get("nick", "")).strip().lstrip("@").lower()
    if not nick:
        return web.json_response({"ok": False, "error": "nick"}, status=400)
    uid = cb.resolve_nick(nick)
    if not uid:
        return web.json_response({"ok": False, "error": "unknown_nick"}, status=404)
    cb.conn.execute("DELETE FROM auth_requests WHERE user_id=? AND status='pending'", (uid,))
    code = f"{__import__('secrets').randbelow(900000) + 100000:06d}"
    cur = cb.conn.execute(
        "INSERT INTO auth_requests(user_id, nick, code, status, created, expires_at) VALUES(?,?,?,'pending',?,?)",
        (uid, nick, code, int(time.time()), int(time.time()) + AUTH_TTL))
    cb.conn.commit()
    rid = cur.lastrowid
    ok = await tg_send(uid,
        "🔐 <b>Вход на сайте Ocean Casino</b>\n\n"
        f"Кто-то вводит твой ник <b>@{nick}</b> на сайте казино.\n\n"
        f"Код подтверждения: <b>{code}</b>\n\n"
        "Если это ты — нажми «Да, это я» или введи код на сайте. "
        "Если не ты — отклоняй.",
        [[{"text": "✅ Да, это я", "callback_data": f"auth:ok:{rid}"}],
         [{"text": "❌ Не я", "callback_data": f"auth:no:{rid}"}]])
    if not ok:
        return web.json_response({"ok": False, "error": "send_failed"}, status=502)
    return web.json_response({"ok": True, "id": rid})


async def handle_login_status(request):
    try:
        rid = int(request.query.get("id", "0"))
    except ValueError:
        return web.json_response({"ok": False, "error": "id"}, status=400)
    row = cb.conn.execute("SELECT * FROM auth_requests WHERE id=?", (rid,)).fetchone()
    if not row:
        return web.json_response({"ok": False, "error": "id"}, status=404)
    if row["status"] == "pending" and row["expires_at"] < int(time.time()):
        return web.json_response({"ok": True, "status": "expired"})
    if row["status"] == "ok":
        token = row["token"] or auth_approve(row)
        cb.conn.execute("UPDATE auth_requests SET status='consumed' WHERE id=?", (rid,))
        cb.conn.commit()
        return web.json_response({"ok": True, "status": "ok", "token": token})
    return web.json_response({"ok": True, "status": row["status"]})


async def handle_login_code(request):
    data = await request.json()
    nick = str(data.get("nick", "")).strip().lstrip("@").lower()
    code = str(data.get("code", "")).strip()
    uid = cb.resolve_nick(nick)
    if not uid:
        return web.json_response({"ok": False, "error": "unknown_nick"}, status=404)
    row = cb.conn.execute(
        "SELECT * FROM auth_requests WHERE user_id=? AND code=? AND status='pending'",
        (uid, code)).fetchone()
    if not row or row["expires_at"] < int(time.time()):
        return web.json_response({"ok": False, "error": "code"}, status=403)
    token = auth_approve(row)
    cb.conn.execute("UPDATE auth_requests SET status='consumed' WHERE id=?", (row["id"],))
    cb.conn.commit()
    return web.json_response({"ok": True, "token": token})


async def handle_state(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    return web.json_response({"ok": True, "uid": uid, "is_admin": cb.is_admin(uid), "is_moderator": staff_api.moderator(cb,uid), **player_state(uid)})


async def handle_catalog(request):
    ready = forge.ready(cb.conn, cb.now())
    gifts = [gift_payload(r, r["manual_price"] or r["price_rub"]) for r in cb.catalog()]
    if not ready:
        for gift in gifts:
            gift["remaining_count"] = 0
    odds = {gid: prob for gid, _, _, prob in cb.scratch_pool(auth(request) or 0, [g for g in gifts if g["price_rub"] > 0])}
    return web.json_response({"ok": True, "currency": "stars", "rate": 1, "gifts": gifts,
                              "stock_ready": ready, "scratch_odds": odds,
                              "auto_transfer": cb.delivery_ready()},
                             headers={"Cache-Control":"no-store"})


async def handle_case(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    if cb.is_blocked(uid):
        return web.json_response({"ok": False, "error": "blocked"}, status=403)
    data = await request.json()
    case_key = data.get("case", "")
    try:
        count = int(data.get("count", 1))
    except (TypeError, ValueError):
        count = 0
    if count not in (1, 2, 5, 7, 10):
        return web.json_response({"ok": False, "error": "bad_count"})
    case = cb.CASES.get(case_key)
    if not case:
        return web.json_response({"ok": False, "error": "no_case"})
    p = cb.get_player(uid)
    if not p:
        return web.json_response({"ok": False, "error": "no_player"})
    if p["balance"] < case["price"] * count:
        return web.json_response({"ok": False, "error": "money"})
    prizes = []
    for _ in range(count):
        status, prize = cb.open_case(uid, case_key)
        if status != "ok":
            return web.json_response({"ok": False, "error": status})
        if prize.get("type") == "stars":
            prizes.append({"type": "stars", "amount": prize["amount"],
                           "price_rub": prize["amount"]})
        else:
            prizes.append({"type": "nft", **gift_payload(prize)})
    first_nft = next((p for p in prizes if p["type"] == "nft"), None)
    return web.json_response({"ok": True, "count": count, "prizes": prizes,
                              "prize": prizes[0], "gift": first_nft,
                              "total_cost": case["price"] * count,
                              **player_state(uid)})


async def handle_slots2_info(request):
    return web.json_response(cb.slots2_info())


async def handle_slots2(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    data = await request.json()
    result = cb.slots2(uid, data.get("game", ""), data.get("bet", 0), bool(data.get("buy")))
    return web.json_response(result)


async def handle_upgrade_targets(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    gift_id = request.query.get("gift_id", "")
    return web.json_response({"ok": True, "targets": cb.upgrade_targets(gift_id, uid)})


async def handle_upgrade_begin(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    data = await request.json()
    res = cb.upgrade_begin(uid, data.get("gift_id", ""), data.get("target_id", ""),
                           str(data.get("client_seed", ""))[:64])
    if not res.get("ok"):
        return web.json_response({"ok": False, "error": res.get("error")})
    return web.json_response({**res, **player_state(uid)})


async def handle_upgrade_finish(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    data = await request.json()
    res = cb.upgrade_finish(uid, int(data.get("round_id", 0)))
    if not res.get("ok"):
        return web.json_response({"ok": False, "error": res.get("error")})
    return web.json_response({**res, **player_state(uid)})


async def handle_upgrade_pending(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    return web.json_response(cb.upgrade_pending(uid))


async def handle_upgrade(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    if cb.is_blocked(uid):
        return web.json_response({"ok": False, "error": "blocked"}, status=403)
    data = await request.json()
    res = cb.upgrade(uid, data.get("gift_id", ""), float(data.get("mult", 2)))
    parts = res.split(":")
    if parts[0] == "ok":
        gid = parts[1]
        g = cb.conn.execute("SELECT emoji, price_rub, has_img FROM visible_gifts WHERE gift_id=?", (gid,)).fetchone()
        return web.json_response({"ok": True, "gift": {"gift_id": gid, "name": cb.gift_display_name(gid), "emoji": g["emoji"],
                                   "price_rub": g["price_rub"], "has_img": g["has_img"]},
                                  "chance": float(parts[2]),
                                  **player_state(uid)})
    if parts[0] == "burn":
        return web.json_response({"ok": True, "burn": True, "chance": float(parts[1]),
                                  **player_state(uid)})
    return web.json_response({"ok": False, "error": res})


async def handle_sell(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    data = await request.json()
    if uid==GUEST_UID:
        return web.json_response({"ok":False,"error":"guest"})
    res = cb.sell_item(uid, str(data.get("gift_id", "")))
    if res.startswith("ok:"):
        return web.json_response({"ok": True, "price": int(res.split(":")[1]), **player_state(uid)})
    return web.json_response({"ok": False, "error": res})


async def handle_withdraw(request):
    uid = auth(request)
    if uid == GUEST_UID:
        return web.json_response({"ok": False, "error": "guest"})
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    data = await request.json()
    gift_id = str(data.get("gift_id", ""))
    res = cb.order_withdraw(uid, gift_id)
    if res == "ok":
        order = cb.conn.execute("SELECT id FROM withdraw_orders WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
        oid = order["id"] if order else 0
        await tg_raw(AUTH_BOT_TOKEN, "sendMessage",
                     {"chat_id": cb.ADMIN_ID, "text": f"📤 Новый запрос вывода #{oid}: игрок {uid}, NFT {cb.gift_display_name(gift_id)}."})
        return web.json_response({"ok": True, "order_id": oid, **player_state(uid)})
    return web.json_response({"ok": False, "error": res})


async def handle_profile(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    data = await request.json()
    result = cb.save_keeper_address(uid, str(data.get("keeper_address", "")))
    if not result.get("ok"):
        return web.json_response(result)
    return web.json_response({"ok": True, **player_state(uid)})


async def handle_stars_withdraw(request):
    uid = auth(request)
    if uid == GUEST_UID:
        return web.json_response({"ok": False, "error": "guest"})
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    if request.method == "GET":
        return web.json_response({"ok": True, "payments":cb.payments.state(cb.conn), "withdrawals": cb.star_withdrawal_history(uid)})
    data = await request.json()
    address = str(data.get("address", ""))
    result = await asyncio.to_thread(cb.withdraw_stars, uid, address, data.get("amount", 0))
    if result.get("status") == "sent":
        amount = result["withdrawal"]["amount"]
        await tg_raw(cb.BOT_TOKEN, "sendMessage",
                     {"chat_id": cb.ADMIN_ID, "text": f"⭐ Вывод звёзд #{result['order_id']}: игрок {uid}, {amount} ⭐ → {address}."})
    elif result.get("status") == "processing":
        await tg_raw(cb.BOT_TOKEN, "sendMessage",
                     {"chat_id": cb.ADMIN_ID, "text": f"⚠️ Неизвестен статус вывода звёзд #{result['order_id']} у игрока {uid}. Автоповтор отключён, нужна сверка Keeper."})
    if result.get("ok"):
        return web.json_response({**result, **player_state(uid)})
    return web.json_response({**result, **player_state(uid)})


async def handle_logout(request):
    uid = auth(request)
    raw = request.query.get("t") or request.headers.get("X-Token")
    if uid and raw:
        cb.conn.execute("DELETE FROM app_tokens WHERE token=? AND user_id=?", (raw, uid))
        cb.conn.commit()
    return web.json_response({"ok": True})


async def handle_recent(request):
    rows = cb.recent_wins()
    return web.json_response({"ok": True, "wins": [
        {"name": r["name"], "game": r["game"], "bet": r["bet"], "win": r["result"]}
        for r in rows]})


async def handle_roulette(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    if cb.is_blocked(uid):
        return web.json_response({"ok": False, "error": "blocked"}, status=403)
    data = await request.json()
    res = cb.roulette(uid, int(data.get("bet", 0)), data.get("pick", ""))
    if res.startswith("ok:"):
        _, n, color, win = res.split(":")
        return web.json_response({"ok": True, "number": int(n), "color": color,
                                  "win": int(win), **player_state(uid)})
    return web.json_response({"ok": False, "error": res})


async def handle_crash_bet(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    if cb.is_blocked(uid):
        return web.json_response({"ok": False, "error": "blocked"}, status=403)
    data = await request.json()
    res = cb.crash_bet(uid, int(data.get("bet", 0)))
    if res == "ok":
        return web.json_response({"ok": True, **cb.crash_public_state(uid), **player_state(uid)})
    return web.json_response({"ok": False, "error": res})


async def handle_crash_state(request):
    uid = auth(request)  # состояние общего раунда видно всем, даже без токена
    st = cb.crash_public_state(uid or 0)
    if uid:
        st.update(player_state(uid))
    return web.json_response(st)


async def handle_crash_cashout(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    res = cb.crash_cashout(uid)
    if res.startswith("ok:"):
        _, mult, win = res.split(":")
        return web.json_response({"ok": True, "mult": float(mult), "win": int(win),
                                **cb.crash_public_state(uid), **player_state(uid)})
    if res in ("late", "no_bet"):
        return web.json_response({"ok": False, "error": res, **cb.crash_public_state(uid),
                                  **player_state(uid)})
    return web.json_response({"ok": False, "error": res})


async def handle_slots(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    if cb.is_blocked(uid):
        return web.json_response({"ok": False, "error": "blocked"}, status=403)
    data = await request.json()
    res = cb.slots(uid, int(data.get("bet", 0)))
    if res.startswith("ok:"):
        _, reels, win = res.split(":")
        return web.json_response({"ok": True, "reels": list(reels), "win": int(win),
                                  **player_state(uid)})
    return web.json_response({"ok": False, "error": res})


@web.middleware
async def gift_visibility(request, handler):
    if request.match_info.get("filename") and _Path(request.match_info["filename"]).stem in cb.HIDDEN_GIFTS:
        raise web.HTTPNotFound()
    return await handler(request)

app = web.Application(middlewares=[gift_visibility])
# ---------------- DESIGN API (read-only, no auth) ----------------
import os as _os
from pathlib import Path as _Path

DESIGN_ROOTS = {
    "static": _Path("/opt/casino-app/static"),
    "src": _Path("/opt/casino-app/design-src"),
}


def _safe_design_path(root_key: str, rel: str):
    root = DESIGN_ROOTS.get(root_key)
    if root is None or not rel:
        return None
    rel = rel.lstrip("/")
    p = (root / rel).resolve()
    if not str(p).startswith(str(root.resolve()) + _os.sep):
        return None
    if not p.is_file():
        return None
    return p


def _design_manifest():
    base = cb.APP_URL
    static = DESIGN_ROOTS["static"]
    assets = sorted("/assets/" + f.name for f in (static / "assets").iterdir()) if (static / "assets").is_dir() else []
    gifts = sorted("/gifts/" + f.name for f in (static / "gifts").iterdir() if f.stem not in cb.HIDDEN_GIFTS) if (static / "gifts").is_dir() else []
    src = sorted(str(f.relative_to(DESIGN_ROOTS["src"])) for f in DESIGN_ROOTS["src"].rglob("*") if f.is_file())
    return {
        "app": "OceanCasino design export",
        "pages": [
            {"name": "app", "url": base + "/", "html": base + "/design/file?root=static&path=index.html"},
            {"name": "login", "url": base + "/login.html", "html": base + "/design/file?root=static&path=login.html"},
        ],
        "built_assets": [base + u for u in assets + gifts],
        "source_files": [{"path": f, "url": base + "/design/file?root=src&path=" + f} for f in src],
        "endpoints": {
            "manifest": base + "/design/manifest",
            "file": base + "/design/file?root=<static|src>&path=<путь из манифеста>",
        },
        "notes": "SPA: все экраны в src/components/casino/screens.tsx; index.html и assets/* - собранный билд.",
    }


async def handle_design_manifest(request):
    return web.json_response(_design_manifest())


async def handle_design_file(request):
    p = _safe_design_path(request.query.get("root", ""), request.query.get("path", ""))
    if p is None or p.stem in cb.HIDDEN_GIFTS:
        return web.json_response({"ok": False, "error": "not found"}, status=404)
    ct = "text/plain; charset=utf-8"
    if p.suffix == ".html":
        ct = "text/html; charset=utf-8"
    elif p.suffix == ".css":
        ct = "text/css; charset=utf-8"
    elif p.suffix == ".js":
        ct = "application/javascript; charset=utf-8"
    elif p.suffix in (".tsx", ".ts"):
        ct = "application/typescript; charset=utf-8"
    elif p.suffix in (".png", ".jpg", ".jpeg", ".webp"):
        ct = "image/" + ("jpeg" if p.suffix in (".jpg", ".jpeg") else p.suffix.lstrip("."))
    return web.FileResponse(str(p), headers={"Content-Type": ct})


app.router.add_get("/design/manifest", handle_design_manifest)
app.router.add_get("/design/file", handle_design_file)
app.router.add_static("/assets/", "/opt/casino-app/static/assets/", name="assets")
app.router.add_static("/gifts/", "/opt/casino-app/static/gifts/", name="gifts")
app.router.add_get("/app.html", handle_app)
app.router.add_get("/login.html", handle_root)
app.router.add_get("/", handle_root)
app.router.add_get("/g/{key}", handle_guest)


# ---------------- админка ----------------
def admin_guard(request) -> int | None:
    uid = auth(request)
    if uid and cb.is_admin(uid):
        return uid
    return None


async def handle_admin_users(request):
    if not admin_guard(request):
        return web.json_response({"ok": False, "error": "forbidden"}, status=403)
    q = (request.query.get("q") or "").strip().lower()
    if q:
        rows = cb.conn.execute(
            "SELECT * FROM players WHERE user_id=? OR nick LIKE ? OR name LIKE ? ORDER BY balance DESC",
            (q if q.isdigit() else -1, f"%{q}%", f"%{q}%")).fetchall()
    else:
        rows = cb.conn.execute("SELECT * FROM players ORDER BY balance DESC").fetchall()
    users = [{"user_id": r["user_id"], "nick": r["nick"] or "", "name": r["name"] or "",
              "balance": r["balance"], "blocked": r["blocked"], "games_played": r["games_played"],
              "games_won": r["games_won"],
              **cb.user_flags(r["user_id"])} for r in rows]
    return web.json_response({"ok": True, "users": users})


async def handle_admin_user(request):
    if not admin_guard(request):
        return web.json_response({"ok": False, "error": "forbidden"}, status=403)
    if request.method == "GET":
        try:
            uid = int(request.query.get("uid", "0"))
        except ValueError:
            return web.json_response({"ok": False, "error": "uid"}, status=400)
        p = cb.get_player(uid)
        if not p:
            return web.json_response({"ok": False, "error": "not_found"}, status=404)
        inv = [{"gift_id": r["item"], "count": r["count"],
                "name": cb.gift_display_name(r["item"], json.loads(r["appearance"] or "{}"))}
               for r in cb.conn.execute(
                   "SELECT i.item, i.count, g.appearance FROM visible_inventory i "
                   "LEFT JOIN visible_gifts g ON g.gift_id=i.item "
                   "WHERE i.user_id=? AND i.count>0", (uid,))]
        return web.json_response({"ok": True,
                                  "user": {"user_id": p["user_id"], "nick": p["nick"] or "", "name": p["name"] or "",
                                           "balance": p["balance"], "blocked": p["blocked"],
                                           "games_played": p["games_played"], "games_won": p["games_won"],
                                           "earned_total": p["earned_total"], "lost_total": p["lost_total"],
                                           **cb.user_flags(uid)},
                                  "inventory": inv})
    data = await request.json()
    uid = int(data.get("uid", 0) or 0)
    if not cb.get_player(uid):
        return web.json_response({"ok": False, "error": "not_found"}, status=404)
    fields = []
    vals = []
    for key in ("balance", "games_played", "games_won", "earned_total", "lost_total"):
        if key in data:
            fields.append(key + "=?"); vals.append(max(0, int(data[key])))
    if "name" in data:
        fields.append("name=?"); vals.append(str(data["name"]).strip()[:128])
    if "blocked" in data:
        fields.append("blocked=?"); vals.append(1 if data["blocked"] else 0)
    if "freeze_dep" in data:
        fields.append("freeze_dep=?"); vals.append(1 if data["freeze_dep"] else 0)
    if "freeze_wd" in data:
        fields.append("freeze_wd=?"); vals.append(1 if data["freeze_wd"] else 0)
    if "win_chance" in data:
        fields.append("win_chance=?"); vals.append(max(5.0, min(500.0, float(data["win_chance"]))))
    if "nick" in data:
        fields.append("nick=?"); vals.append(str(data["nick"]).lower().lstrip("@")[:64])
    try:
        with bonuses.write(cb.DB_PATH) as db:
            if fields:
                db.execute(f"UPDATE players SET {', '.join(fields)} WHERE user_id=?", [*vals,uid])
            if isinstance(data.get("inventory"), list):
                for item in data["inventory"][:500]:
                    cb.admin_inventory(db,uid,str(item.get("gift_id","")),max(0,int(item.get("count",0))))
            gid=str(data.get("add_gift","")).strip()
            if gid:
                count=max(1,min(1000,int(data.get("add_count",1) or 1)))
                current=db.execute("SELECT count FROM visible_inventory WHERE user_id=? AND item=?",(uid,gid)).fetchone()
                cb.admin_inventory(db,uid,gid,(current[0] if current else 0)+count)
    except ValueError as exc:
        return web.json_response({"ok":False,"error":str(exc) if str(exc) in ("nft_busy","no_stock") else "args"},status=409)
    return web.json_response({"ok": True})


async def handle_admin_nft(request):
    if not admin_guard(request):
        return web.json_response({"ok": False, "error": "forbidden"}, status=403)
    if request.method == "GET":
        inv_counts = {r["item"]: r["c"] for r in cb.conn.execute(
            "SELECT item, SUM(count) c FROM visible_inventory GROUP BY item")}
        order_counts = {r["gift_id"]: r["c"] for r in cb.conn.execute(
            "SELECT gift_id, COUNT(*) c FROM withdraw_orders WHERE status IN ('pending','approved','processing','uncertain','error') GROUP BY gift_id")}
        rows = cb.conn.execute("SELECT * FROM visible_gifts ORDER BY price_rub DESC").fetchall()
        ready = forge.ready(cb.conn, cb.now())
        numbers = {}
        if ready:
            for gid, payload in cb.conn.execute("SELECT gift_id,gift_json FROM gift_stock_items WHERE status='available'"):
                number = (json.loads(payload or "{}").get("gift") or {}).get("number")
                if str(number).isdigit():
                    numbers.setdefault(gid,[]).append(int(number))
        out = [{"gift_id": r["gift_id"], "name": cb.gift_display_name(r["gift_id"]), "emoji": r["emoji"] or "", "stars": r["stars"] or 0,
                "price_rub": cb.eff_price(r["gift_id"]), "base_price": r["price_rub"],
                "manual_price": r["manual_price"] or 0, "has_img": r["has_img"],
                "stock": r["remaining_count"] if ready else 0, "numbers":numbers.get(r["gift_id"],[]), "total_count": r["total_count"] or 0,
                "in_inventories": inv_counts.get(r["gift_id"], 0),
                "in_orders": order_counts.get(r["gift_id"], 0)} for r in rows]
        out.sort(key=lambda x: not x["stock"])
        return web.json_response({"ok": True, "items": out, "ready":ready,
                                  "synced":int(cb._setting("stock_synced_at","0")),
                                  "auto_transfer":cb.delivery_ready(),
                                  "stock": sum(x["stock"] for x in out),
                                  "stock_stars": sum(x["stock"] * x["price_rub"] for x in out)})
    data = await request.json()
    if data.get("action") == "refresh":
        if data.get("confirmed") is not True:
            return web.json_response({"ok":False,"error":"confirm_refresh"},status=400)
        await asyncio.to_thread(cb.refresh_catalog)
        if not forge.ready(cb.conn,cb.now()):
            return web.json_response({"ok": False, "error": "refresh_failed"}, status=502)
        free,held=cb.conn.execute("SELECT SUM(remaining_count),SUM(reserved_count) FROM visible_gifts").fetchone()
        return web.json_response({"ok":True,"count":free or 0,"reserved":held or 0,
                                  "synced":int(cb._setting("stock_synced_at","0"))})
    gift_id = str(data.get("gift_id", ""))
    price = int(data.get("price_rub", 0) or 0)
    if not gift_id or gift_id in cb.HIDDEN_GIFTS or price < 0:
        return web.json_response({"ok": False, "error": "args"}, status=400)
    cb.conn.execute("UPDATE gifts_catalog SET price_rub=?, manual_price=? WHERE gift_id=?", (price, price, gift_id))
    cb.conn.commit()
    return web.json_response({"ok": True})


async def handle_admin_withdrawals(request):
    if not admin_guard(request):
        return web.json_response({"ok": False, "error": "forbidden"}, status=403)
    if request.method == "GET":
        rows = cb.conn.execute("SELECT * FROM withdraw_orders ORDER BY (status IN ('approved','pending','error','processing','uncertain')) DESC,id DESC LIMIT 100").fetchall()
        out = [{"id": r["id"], "user_id": r["user_id"], "gift_id": r["gift_id"],
                "name": cb.gift_display_name(r["gift_id"]),
                "price_rub": r["price_rub"], "status": r["status"],
                "created": r["created"], "sent": r["sent"]} for r in rows]
        for order in out:
            item=cb.stock_reserved(order["user_id"],order["gift_id"])
            order["reserved"]=bool(item)
            order["in_inventory"]=cb.inv_count(order["user_id"],order["gift_id"])>0
            if item:
                gift=json.loads(item["gift_json"] or "{}")
                order["number"]=(gift.get("gift") or {}).get("number")
                order["fee"]=int(gift.get("transfer_star_count") or 0)
        return web.json_response({"ok": True, "orders": out,"auto_transfer":cb.delivery_ready()})
    data = await request.json()
    oid = int(data.get("id", 0) or 0)
    action = str(data.get("action", ""))
    row = cb.conn.execute("SELECT * FROM withdraw_orders WHERE id=?", (oid,)).fetchone()
    if not row:
        return web.json_response({"ok": False, "error": "not_found"}, status=404)
    if action in ("approve","retry","decline"):
        expected={"approve":("pending",),"retry":("error",),"decline":("pending","approved","error")}[action]
        approve=action!="decline"
        if row["status"] not in expected:
            return web.json_response({"ok":False,"error":"already"},status=409)
        if approve:
            if cb.payments.paused(cb.conn,"withdrawals"):
                return web.json_response({"ok":False,"error":"withdrawals_paused"},status=409)
            if not cb.inv_count(row["user_id"],row["gift_id"]):
                return web.json_response({"ok":False,"error":"no_have"},status=409)
            if not forge.ready(cb.conn,cb.now()) or not cb.stock_reserved(row["user_id"],row["gift_id"]):
                return web.json_response({"ok":False,"error":"no_stock"},status=409)
            other=cb.active_withdrawal(cb.conn,row["user_id"],row["gift_id"])
            if other and other["id"]!=oid:
                return web.json_response({"ok":False,"error":"nft_busy"},status=409)
        status="approved" if approve else "declined"
        with bonuses.write(cb.DB_PATH) as db:
            outcome=cb.payments.set_order_status(db,oid,row["status"],status)
        if outcome!="ok":
            return web.json_response({"ok":False,"error":outcome},status=409)
        auto=cb.delivery_ready()
        return web.json_response({"ok":True,"status":status,"auto_transfer":auto})
    return web.json_response({"ok": False, "error": "bad_action"}, status=400)


async def handle_admin_stats(request):
    if not admin_guard(request):
        return web.json_response({"ok": False, "error": "forbidden"}, status=403)
    users = cb.conn.execute("SELECT COUNT(*) c, COALESCE(SUM(balance),0) s FROM players").fetchone()
    games = cb.conn.execute(
        "SELECT game, COUNT(*) n, SUM(CASE WHEN result>bet OR (result=bet AND game NOT IN ('slots','slots2','forge')) THEN 1 ELSE 0 END) wins,"
        " SUM(CASE WHEN result<bet THEN 1 ELSE 0 END) losses,"
        " COALESCE(SUM(bet),0) turnover, COALESCE(SUM(result),0) payouts"
        " FROM bets GROUP BY game ORDER BY n DESC").fetchall()
    gifts = cb.conn.execute(
        "SELECT i.item, SUM(i.count) c, g.emoji FROM visible_inventory i"
        " LEFT JOIN visible_gifts g ON g.gift_id=i.item GROUP BY i.item ORDER BY c DESC").fetchall()
    stock = cb.conn.execute("SELECT COALESCE(SUM(remaining_count),0) n, "
                            "COALESCE(SUM(remaining_count*stars),0) stars, "
                            "COALESCE(SUM(CASE WHEN remaining_count>0 THEN 1 ELSE 0 END),0) types FROM visible_gifts").fetchone()
    player_gifts = cb.conn.execute("SELECT COALESCE(SUM(count),0) n FROM visible_inventory").fetchone()["n"]
    queue = cb.conn.execute("SELECT COUNT(*) c FROM withdraw_orders WHERE status IN ('pending','approved','processing','uncertain','error')").fetchone()["c"]
    return web.json_response({"ok": True,
                              "users": users["c"], "balance_sum": users["s"],
                              "gram": round(cb.keeper_gram(), 3), "gram_rub": round(cb.gram_rub(), 2),
                              "stock_gifts": stock["n"], "stock_stars": stock["stars"],
                              "gift_types": stock["types"], "player_gifts": player_gifts,
                              "withdrawal_queue": queue,
                              "games": [{"game": g["game"], "n": g["n"], "wins": g["wins"],
                                         "losses": g["losses"], "turnover": g["turnover"],
                                         "payouts": g["payouts"]} for g in games],
                              "gifts": [{"gift_id": g["item"], "name": cb.gift_display_name(g["item"]), "emoji": g["emoji"] or "🎁", "count": g["c"]}
                                        for g in gifts]})


async def handle_bonus(request):
    from datetime import date
    uid = auth(request)
    if not uid:
        raise web.HTTPUnauthorized()
    if cb.is_blocked(uid):
        raise web.HTTPForbidden()
    params = request.query
    kind = params.get("kind", "")
    try:
        if kind and kind not in bonuses.WAIT:
            raise ValueError
        day = params.get("date")
        start = (date.fromisoformat(day)-date(1970,1,1)).days*86400-10800 if day else 0
        before = int(params.get("before",0))
        if not 0 <= before < 2**63:
            raise ValueError
        payout = None
        if request.method == 'POST':
            payout = (await request.json())['kind']
            if payout not in bonuses.WAIT:
                raise ValueError
    except (KeyError,ValueError,TypeError):
        raise web.HTTPBadRequest()
    with bonuses.write(cb.DB_PATH) as db:
        ts = cb.now()
        paid = bonuses.claim(db,uid,payout,ts) if payout else 0
        result = bonuses.state(db,uid,ts,kind,start,before)
        result["paid"] = paid
        result["balance"] = db.execute("SELECT balance FROM players WHERE user_id=?", (uid,)).fetchone()[0]
    return web.json_response(result, headers={"Cache-Control":"no-store"})


async def bonus_rules(request):
    if not admin_guard(request):
        raise web.HTTPForbidden()
    try:
        rules = await request.json() if request.method == 'POST' else None
        with bonuses.write(cb.DB_PATH) as db:
            if request.method == 'POST':
                bonuses.configure(db,rules)
            return web.json_response(bonuses.config(db))
    except (KeyError,TypeError,ValueError):
        raise web.HTTPBadRequest()


async def bonus_clock(app):
    async def close_days():
        while True:
            try:
                with bonuses.write(cb.DB_PATH) as db:
                    bonuses.settle(db,cb.now())
                await asyncio.sleep(max(1,bonuses.midnight(cb.now())+86400-cb.now()))
            except Exception:
                cb.logging.exception("Bonus settlement")
                await asyncio.sleep(30)
    task = asyncio.create_task(close_days())
    yield
    task.cancel()
    await asyncio.gather(task,return_exceptions=True)


app.cleanup_ctx.append(bonus_clock)
app.router.add_get("/api/bonus",handle_bonus)
app.router.add_post("/api/bonus/claim",handle_bonus)
app.router.add_get("/api/admin/bonus",bonus_rules)
app.router.add_post("/api/admin/bonus",bonus_rules)


async def nft_deposit_api(request):
    uid=auth(request)
    admin=request.path.startswith('/api/admin/')
    if not uid:
        raise web.HTTPUnauthorized()
    if cb.is_blocked(uid) or (admin and not admin_guard(request)):
        raise web.HTTPForbidden()
    data=await request.json() if request.method=='POST' else {}
    if not isinstance(data,dict):
        raise web.HTTPBadRequest()
    dep=cb.nft_deposits
    try:
        with bonuses.write(cb.DB_PATH) as db:
            ts=cb.now()
            ready=forge.ready(db,ts)
            if request.method=='POST':
                if not ready:
                    raise ValueError('Дождись обновления склада')
                if not admin:
                    raise web.HTTPForbidden()
                target=dep.positive(data.get('uid'))
                if data.get('confirmed') is not True or not target or target==cb.STOCK_OWNER_ID:
                    raise ValueError('Подтверди ID получателя')
                gid=dep.resolve(db,dep.positive(data.get('id')),target,uid,ts)
                cb._recount_stock_locked(gid,db)
            if admin:
                rows=db.execute("""SELECT r.id,r.gid,r.serial,r.created,r.reason,r.nick,
                    CAST(r.sender AS TEXT) sender,s.status='review' present
                    FROM nft_receipts r JOIN gift_stock_items s ON s.owned_gift_id=r.owned
                    WHERE r.gid NOT IN (SELECT gift_id FROM hidden_gifts) AND r.state='review' ORDER BY present DESC,r.id DESC""")
            else:
                rows=db.execute("""SELECT id,gid,serial,created,state FROM nft_receipts
                    WHERE gid NOT IN (SELECT gift_id FROM hidden_gifts) AND (recipient=? OR (sender=? AND state='review')) ORDER BY id DESC LIMIT 50""",(uid,uid))
            items=[dict(r,title=cb.gift_display_name(r['gid'],{})) for r in rows]
            paused=cb.payments.paused(db,"deposits")
            result=dict(ok=True,paused=paused,ready=ready and (admin or (not paused and cb.NFT_AUTO and uid!=cb.STOCK_OWNER_ID and dep.eligible(db,uid))),items=items)
    except ValueError as exc:
        result=dict(ok=False,error=str(exc))
    return web.json_response(result,headers={'Cache-Control':'no-store'})


app.router.add_get('/api/nft-deposits',nft_deposit_api)
app.router.add_get('/api/admin/nft-deposits',nft_deposit_api)
app.router.add_post('/api/admin/nft-deposits',nft_deposit_api)


async def handle_forge(request):
    uid=auth(request)
    if not uid:
        raise web.HTTPUnauthorized()
    if cb.is_blocked(uid):
        raise web.HTTPForbidden()
    data=await request.json() if request.method=='POST' else {}
    if not isinstance(data,dict):
        raise web.HTTPBadRequest()
    try:
        with bonuses.write(cb.DB_PATH) as db:
            ts=cb.now()
            if request.method=='GET':
                if not forge.ready(db,ts):
                    raise forge.Unavailable('offline')
                result={'items':forge.supplies(db,uid)}
            elif request.path.endswith('/quote'):
                result=forge.quote(db,uid,data.get('items'),ts)
            else:
                result={'prize':forge.craft(db,uid,data.get('key'),ts)}
        if 'prize' in result:
            result.update(player_state(uid))
        return web.json_response({'ok':True,**result},headers={'Cache-Control':'no-store'})
    except forge.Unavailable as exc:
        return web.json_response({'ok':False,'error':str(exc)},headers={'Cache-Control':'no-store'})


app.router.add_get('/api/forge',handle_forge)
app.router.add_post('/api/forge/quote',handle_forge)
app.router.add_post('/api/forge/craft',handle_forge)


async def payment_status(request):
    if not auth(request):
        raise web.HTTPUnauthorized()
    return web.json_response({"ok":True,"payments":cb.payments.state(cb.conn)},
                             headers={"Cache-Control":"no-store"})


app.router.add_get("/api/payments/status",payment_status)


async def change_payments(request):
    uid=admin_guard(request)
    if not uid or cb.is_blocked(uid):
        return web.json_response({"ok":False,"error":"forbidden"},status=403)
    data=await request.json()
    if (not isinstance(data,dict) or data.get("confirmed") is not True
            or not isinstance(data.get("operation"),str) or data["operation"] not in cb.payments.KEYS
            or type(data.get("paused")) is not bool):
        return web.json_response({"ok":False,"error":"bad_action"},status=400)
    with bonuses.write(cb.DB_PATH) as db:
        state=cb.payments.change(db,data["operation"],data["paused"],uid,cb.now())
    return web.json_response({"ok":True,"payments":state})


app.router.add_post("/api/admin/payments",change_payments)


async def handle_admin_settings(request):
    if not admin_guard(request):
        return web.json_response({"ok": False, "error": "forbidden"}, status=403)
    if request.method == "GET":
        return web.json_response({"ok": True, "payments":cb.payments.state(cb.conn), "settings": {
            "crash_step": cb._setting("crash_step", "0.25"),
            "scratch_price": cb._setting("scratch_price", "100"),
            "gram_rub": str(round(cb.gram_rub(), 2)),
            "deposit_fee": cb._setting("deposit_fee", "2"),
            "case_chance": cb._setting("case_chance", "100"),
            "crash_chance": cb._setting("crash_chance", "100"),
            "scratch_chance": cb._setting("scratch_chance", "100"),
            "upgrade_chance": cb._setting("upgrade_chance", "100"),
        }})
    data = await request.json()
    for key in ("crash_step", "scratch_price", "deposit_fee", "case_chance",
                "crash_chance", "scratch_chance", "upgrade_chance"):
        if key in data:
            value = str(data[key])
            if key.endswith("_chance"):
                value = str(max(5.0, min(500.0, float(value))))
            cb.conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES(?, ?)", (key, value))
    cb.conn.commit()
    return web.json_response({"ok": True})

app.router.add_get("/api/admin/users", handle_admin_users)
app.router.add_get("/api/admin/user", handle_admin_user)
app.router.add_post("/api/admin/user", handle_admin_user)
staff_api.mount(app,cb,auth)
app.router.add_get("/api/admin/nft", handle_admin_nft)
app.router.add_post("/api/admin/nft", handle_admin_nft)
app.router.add_get("/api/admin/withdrawals", handle_admin_withdrawals)
app.router.add_post("/api/admin/withdrawals", handle_admin_withdrawals)
app.router.add_get("/api/admin/stats", handle_admin_stats)
app.router.add_get("/api/admin/settings", handle_admin_settings)
app.router.add_post("/api/admin/settings", handle_admin_settings)
app.router.add_get("/api/auth", handle_auth)
app.router.add_post("/api/login/start", handle_login_start)
app.router.add_get("/api/login/status", handle_login_status)
app.router.add_post("/api/login/code", handle_login_code)
app.router.add_get("/api/state", handle_state)
app.router.add_get("/api/catalog", handle_catalog)
app.router.add_get("/api/recent", handle_recent)
app.router.add_post("/api/case", handle_case)
app.router.add_post("/api/slots2", handle_slots2)
app.router.add_get("/api/slots2/info", handle_slots2_info)
import star_upgrade
star_upgrade.install(cb.conn)


async def handle_star_upgrade(request):
    uid=auth(request)
    if not uid:
        raise web.HTTPUnauthorized()
    if uid==GUEST_UID:
        return web.json_response({"ok":False,"error":"guest"})
    headers={"Cache-Control":"no-store"}
    try:
        if request.method=="GET":
            result={"rules":star_upgrade.rules(cb.conn,cb.UP_MARGIN)}
            if 'request_id' in request.query:
                row=star_upgrade.lookup(cb.conn,uid,request.query['request_id'])
                result['round']=star_upgrade.payload(row) if row else None
        else:
            data=await request.json()
            if not isinstance(data,dict):
                raise star_upgrade.Invalid('bad_request')
            with bonuses.write(cb.DB_PATH) as db:
                result={"round":star_upgrade.play(db,uid,data,cb.UP_MARGIN,cb.now())}
        return web.json_response({"ok":True,**result,**player_state(uid)},headers=headers)
    except star_upgrade.Invalid as exc:
        return web.json_response({"ok":False,"error":str(exc)},headers=headers)
    except (json.JSONDecodeError,UnicodeDecodeError):
        raise web.HTTPBadRequest()


app.router.add_get("/api/upgrade/stars",handle_star_upgrade)
app.router.add_post("/api/upgrade/stars",handle_star_upgrade)


app.router.add_post("/api/upgrade", handle_upgrade)
app.router.add_get("/api/upgrade/targets", handle_upgrade_targets)
app.router.add_post("/api/upgrade/begin", handle_upgrade_begin)
app.router.add_post("/api/upgrade/finish", handle_upgrade_finish)
app.router.add_get("/api/upgrade/pending", handle_upgrade_pending)

app.router.add_post("/api/sell", handle_sell)
app.router.add_post("/api/withdraw", handle_withdraw)
app.router.add_post("/api/profile", handle_profile)
app.router.add_get("/api/withdraw/stars", handle_stars_withdraw)
app.router.add_post("/api/withdraw/stars", handle_stars_withdraw)
app.router.add_post("/api/logout", handle_logout)
app.router.add_post("/api/roulette", handle_roulette)
app.router.add_post("/api/crash/bet", handle_crash_bet)
app.router.add_get("/api/crash/state", handle_crash_state)
app.router.add_post("/api/crash/cashout", handle_crash_cashout)

async def handle_deposit_info(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    if cb.payments.paused(cb.conn,"deposits"):
        return web.json_response({"ok":False,"error":"deposits_paused"})
    rows = cb.conn.execute("SELECT id, amount_gram, rub, created FROM deposits "
                           "WHERE status='pending' AND user_id=? ORDER BY id", (uid,)).fetchall()
    return web.json_response({"ok": True, "currency": "stars", "rate": 1,
                              "address": cb._keeper_cfg().get("address", ""),
                              "pending": [{"id": r["id"], "amount_stars": int(round(r["amount_gram"])),
                                           "amount_gram": r["amount_gram"], "rub": r["rub"]} for r in rows]})


async def handle_deposit_create(request):
    uid = auth(request)
    if uid == GUEST_UID:
        return web.json_response({"ok": False, "error": "guest"})
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    if cb.is_blocked(uid):
        return web.json_response({"ok": False, "error": "blocked"}, status=403)
    if cb.payments.paused(cb.conn,"deposits"):
        return web.json_response({"ok": False, "error": "deposits_paused"})
    if cb.user_flags(uid)["freeze_dep"]:
        return web.json_response({"ok": False, "error": "frozen"})
    data = await request.json()
    try:
        amt = int(data.get("amount_stars", data.get("amount_gram", 0)))
        if amt < 1:
            raise ValueError
    except (TypeError, ValueError):
        return web.json_response({"ok": False, "error": "amount"}, status=400)
    dep = cb.create_deposit(uid, amt)
    if not dep.get("ok"):
        status = 429 if dep.get("error") == "limit" else 503 if dep.get("error") == "cashier" else 400
        return web.json_response({"ok": False, "error": dep.get("error", "amount")}, status=status)
    return web.json_response(dep)



async def handle_scratch(request):
    uid = auth(request)
    if not uid:
        return web.json_response({"ok": False, "error": "token"}, status=401)
    res = cb.scratch_card(uid)
    if "error" in res:
        return web.json_response({"ok": False, "error": res["error"]})
    return web.json_response({"ok": True, "price": res["price"], "tier": res["tier"],
                              "gift": res["gift"], "seed": res["seed"], "hash": res["hash"],
                              "balance": res["balance"],
                              **player_state(uid)})


app.router.add_post("/api/scratch", handle_scratch)
app.router.add_get("/api/deposit/info", handle_deposit_info)
app.router.add_post("/api/deposit/create", handle_deposit_create)
app.router.add_post("/api/slots", handle_slots)

async def _start_authbot(app):
    asyncio.ensure_future(authbot_worker())

app.on_startup.append(_start_authbot)

if __name__ == "__main__":
    app.middlewares.append(guest_middleware)
web.run_app(app, host="127.0.0.1", port=8098)
