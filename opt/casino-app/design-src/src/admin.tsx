import { useCallback, useEffect, useState } from "react";
import {
  adminApi,
  giftLabel,
  giftSrc,
  rub,
  type AdminNft,
  type AdminSettings,
  type AdminStats,
  type AdminUser,
  type AdminUserDetail,
  type AdminUserInv,
  type AdminWithdrawal,
} from "@/api";
import { useCasino } from "@/store";
import { GiftImg, Sheet } from "@/shell";

type Section = "users" | "nft" | "settings" | "stats";

const GAMES: Record<string, string> = {
  slots: "Слоты",
  slots2: "Слоты 2.0",
  case: "Кейсы",
  upgrade: "Апгрейдер",
  upgrade2: "Апгрейдер 2",
  roulette: "Рулетка",
  crash: "Краш",
  scratch: "Скретч",
};

function Toggle({ on, onClick, label }: { on: boolean; onClick(): void; label: string }) {
  return (
    <button type="button" className={"adm-toggle" + (on ? " on" : "")} onClick={onClick}>
      <span className="tt-track">
        <span className="tt-knob" />
      </span>
      {label}
    </button>
  );
}

// ── пользователи ──
function AdminUsers() {
  const { showToast, catalog } = useCasino();
  const [q, setQ] = useState("");
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [openUid, setOpenUid] = useState<number | null>(null);
  const [detail, setDetail] = useState<AdminUserDetail | null>(null);
  const [inv, setInv] = useState<AdminUserInv[]>([]);
  const [balance, setBalance] = useState("");
  const [nick, setNick] = useState("");
  const [chance, setChance] = useState("100");
  const [blocked, setBlocked] = useState(false);
  const [freezeDep, setFreezeDep] = useState(false);
  const [freezeWd, setFreezeWd] = useState(false);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (query: string) => {
    const r = await adminApi.users(query);
    if (r.ok) setUsers(r.users);
  }, []);

  useEffect(() => {
    load("");
  }, [load]);

  const search = () => load(q.trim());

  const open = async (u: AdminUser) => {
    setOpenUid(u.user_id);
    setBalance(String(u.balance));
    setNick(u.nick);
    setChance(String(u.win_chance));
    setBlocked(Boolean(u.blocked));
    setFreezeDep(Boolean(u.freeze_dep));
    setFreezeWd(Boolean(u.freeze_wd));
    setMsg("");
    const r = await adminApi.userGet(u.user_id);
    if (r.ok) {
      setDetail(r.user);
      setInv(r.inventory);
    } else {
      setDetail(null);
      setInv([]);
    }
  };

  const save = async () => {
    if (openUid == null || busy) return;
    setBusy(true);
    try {
      const r = await adminApi.userSave({
        uid: openUid,
        balance: Math.max(0, Math.round(Number(balance.replace(/\s/g, "")) || 0)),
        blocked,
        freeze_dep: freezeDep,
        freeze_wd: freezeWd,
        win_chance: Math.max(5, Math.min(500, Number(chance.replace(",", ".")) || 100)),
        nick: nick.trim().toLowerCase().replace(/^@/, ""),
      });
      showToast(r.ok ? "Сохранено" : "Ошибка сохранения");
      if (r.ok) load(q.trim());
    } finally {
      setBusy(false);
    }
  };

  const sendMsg = async () => {
    if (openUid == null || !msg.trim() || busy) return;
    setBusy(true);
    try {
      const r = await adminApi.message(openUid, msg.trim());
      showToast(r.ok ? "Отправлено от имени бота" : "Не удалось отправить");
      if (r.ok) setMsg("");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="adm-search">
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && search()}
          placeholder="ID, ник или имя…"
        />
        <button className="chip-btn" onClick={search}>Найти</button>
      </div>
      <div className="adm-list">
        {users.map((u) => (
          <button key={u.user_id} className="adm-row" onClick={() => open(u)}>
            <div className="ar-main">
              <b>@{u.nick || u.user_id}</b>
              <small>
                ID {u.user_id}
                {u.name ? ` · ${u.name}` : ""}
                {u.blocked ? " · ⛔" : ""}
                {u.freeze_dep ? " · 🧊ввод" : ""}
                {u.freeze_wd ? " · 🧊вывод" : ""}
                {u.win_chance !== 100 ? ` · шанс ${u.win_chance}%` : ""}
              </small>
            </div>
            <span className="ar-bal">{rub(u.balance)} ₽</span>
          </button>
        ))}
        {users.length === 0 && <p className="adm-empty">Никого не найдено</p>}
      </div>

      {openUid != null && (
        <Sheet title={`Пользователь ${openUid}`} onClose={() => setOpenUid(null)}>
          <div className="adm-form">
            <label className="adm-field">
              <span>Баланс, ₽</span>
              <input inputMode="numeric" value={balance} onChange={(e) => setBalance(e.target.value.replace(/[^0-9]/g, ""))} />
            </label>
            <label className="adm-field">
              <span>Ник</span>
              <input value={nick} onChange={(e) => setNick(e.target.value)} />
            </label>
            <label className="adm-field">
              <span>Шанс выигрыша, % (5–500)</span>
              <input inputMode="decimal" value={chance} onChange={(e) => setChance(e.target.value.replace(/[^0-9.,]/g, ""))} />
            </label>
            <div className="adm-toggles">
              <Toggle on={blocked} onClick={() => setBlocked(!blocked)} label={blocked ? "Заблокирован" : "Блокировка"} />
              <Toggle on={freezeDep} onClick={() => setFreezeDep(!freezeDep)} label={freezeDep ? "Ввод заморожен" : "Заморозить ввод"} />
              <Toggle on={freezeWd} onClick={() => setFreezeWd(!freezeWd)} label={freezeWd ? "Вывод заморожен" : "Заморозить вывод"} />
            </div>
            {detail && (
              <p className="adm-note">
                Сыграно {detail.games_played} · выиграно {rub(detail.earned_total)} ₽ · проиграно {rub(detail.lost_total)} ₽
              </p>
            )}
            <button className="btn-main" disabled={busy} onClick={save}>Сохранить</button>

            {inv.length > 0 && (
              <>
                <div className="sec-label" style={{ marginTop: 18 }}>Инвентарь пользователя</div>
                <div className="adm-inv">
                  {inv.map((i) => {
                    const meta = catalog.find((c) => c.gift_id === i.gift_id);
                    return (
                      <div key={i.gift_id} className="adm-inv-item">
                        {meta?.has_img ? (
                          <img src={giftSrc(meta)} alt="" loading="lazy" />
                        ) : (
                          <span>{meta?.emoji || "🎁"}</span>
                        )}
                        <small>{meta ? giftLabel(meta) : i.gift_id}</small>
                        <b>×{i.count}</b>
                      </div>
                    );
                  })}
                </div>
              </>
            )}

            <div className="sec-label" style={{ marginTop: 18 }}>Личное сообщение от бота</div>
            <textarea
              className="adm-textarea"
              rows={3}
              value={msg}
              onChange={(e) => setMsg(e.target.value)}
              placeholder="Текст уйдёт от имени бота казино…"
            />
            <button className="btn-ghost" style={{ width: "100%", marginTop: 8 }} disabled={busy || !msg.trim()} onClick={sendMsg}>
              Отправить сообщение
            </button>
          </div>
        </Sheet>
      )}
    </>
  );
}

// ── NFT ──
function AdminNftSection() {
  const { showToast } = useCasino();
  const [items, setItems] = useState<AdminNft[]>([]);
  const [prices, setPrices] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    const r = await adminApi.nft();
    if (r.ok) {
      setItems(r.items);
      setPrices(Object.fromEntries(r.items.map((i) => [i.gift_id, String(i.price_rub)])));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const save = async (g: AdminNft) => {
    const price = Math.max(0, Math.round(Number(prices[g.gift_id]?.replace(/\s/g, "")) || 0));
    const r = await adminApi.nftSave(g.gift_id, price);
    showToast(r.ok ? "Цена обновлена" : "Ошибка");
    if (r.ok) load();
  };

  return (
    <div className="adm-list">
      {items.map((g) => (
        <div key={g.gift_id} className="adm-row adm-nft">
          <div className="an-img">
            <GiftImg gift={g} />
          </div>
          <div className="ar-main">
            <b>{giftLabel(g)}</b>
            <small>
              склад: {g.in_inventories} · в выводах: {g.in_orders}
              {!g.has_img ? " · ⚠️ нет картинки" : ""}
            </small>
            <div className="an-price">
              <input
                inputMode="numeric"
                value={prices[g.gift_id] ?? ""}
                onChange={(e) => setPrices({ ...prices, [g.gift_id]: e.target.value.replace(/[^0-9]/g, "") })}
              />
              <span>₽</span>
              <button className="chip-btn" onClick={() => save(g)}>OK</button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

// ── настройки ──
function AdminSettingsSection() {
  const { showToast } = useCasino();
  const [orders, setOrders] = useState<AdminWithdrawal[]>([]);
  const [settings, setSettings] = useState<AdminSettings | null>(null);
  const [crashStep, setCrashStep] = useState("");
  const [scratchPrice, setScratchPrice] = useState("");
  const [depFee, setDepFee] = useState("");

  const load = useCallback(async () => {
    const [w, s] = await Promise.all([adminApi.withdrawals(), adminApi.settings()]);
    if (w.ok) setOrders(w.orders);
    if (s.ok) {
      setSettings(s.settings);
      setCrashStep(s.settings.crash_step);
      setScratchPrice(s.settings.scratch_price);
      setDepFee(s.settings.deposit_fee);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const act = async (id: number, action: "approve" | "decline" | "retry") => {
    const r = await adminApi.withdrawalAction(id, action);
    showToast(r.ok ? "Готово" : "Ошибка");
    if (r.ok) load();
  };

  const saveSettings = async () => {
    const r = await adminApi.settingsSave({
      crash_step: Number(crashStep.replace(",", ".")) || 0.25,
      scratch_price: Math.round(Number(scratchPrice) || 100),
      deposit_fee: Number(depFee.replace(",", ".")) || 2,
    });
    showToast(r.ok ? "Настройки сохранены" : "Ошибка");
  };

  const STATUS: Record<string, string> = {
    pending: "⏳ ждёт",
    approved: "✅ выдача",
    sent: "📤 отправлен",
    error: "⚠️ ошибка",
    declined: "❌ отклонён",
  };

  return (
    <>
      <div className="sec-label">Очередь вывода</div>
      <div className="adm-list">
        {orders.map((o) => (
          <div key={o.id} className="adm-row adm-wd">
            <div className="ar-main">
              <b>#{o.id} · {rub(o.price_rub)} ₽</b>
              <small>user {o.user_id} · {o.gift_id.slice(-4)} · {STATUS[o.status] ?? o.status}</small>
            </div>
            {["pending", "error", "declined"].includes(o.status) && (
              <div className="aw-actions">
                <button className="chip-btn sell" onClick={() => act(o.id, "approve")}>Одобрить</button>
                {o.status === "error" && (
                  <button className="chip-btn" onClick={() => act(o.id, "retry")}>Повтор</button>
                )}
                {o.status === "pending" && (
                  <button className="chip-btn aw-decline" onClick={() => act(o.id, "decline")}>✕</button>
                )}
              </div>
            )}
          </div>
        ))}
        {orders.length === 0 && <p className="adm-empty">Очередь пуста</p>}
      </div>

      <div className="sec-label" style={{ marginTop: 20 }}>Шансы и цены</div>
      <div className="adm-form">
        <label className="adm-field">
          <span>Шаг краша (0,05–1)</span>
          <input inputMode="decimal" value={crashStep} onChange={(e) => setCrashStep(e.target.value.replace(/[^0-9.,]/g, ""))} />
        </label>
        <label className="adm-field">
          <span>Цена скретча, ₽</span>
          <input inputMode="numeric" value={scratchPrice} onChange={(e) => setScratchPrice(e.target.value.replace(/[^0-9]/g, ""))} />
        </label>
        <label className="adm-field">
          <span>Комиссия пополнения, %</span>
          <input inputMode="decimal" value={depFee} onChange={(e) => setDepFee(e.target.value.replace(/[^0-9.,]/g, ""))} />
        </label>
        {settings && <p className="adm-note">Курс: 1 GRAM = {settings.gram_rub} ₽</p>}
        <button className="btn-main" onClick={saveSettings}>Сохранить настройки</button>
      </div>
    </>
  );
}

// ── статистика ──
function AdminStatsSection() {
  const { catalog } = useCasino();
  const [stats, setStats] = useState<AdminStats | null>(null);

  useEffect(() => {
    adminApi.stats().then((r) => r.ok && setStats(r));
  }, []);

  if (!stats) return <p className="adm-empty">Загрузка…</p>;

  const profit = stats.games.reduce((s, g) => s + (g.turnover - g.payouts), 0);
  const giftsTotal = stats.gifts.reduce((s, g) => s + g.count, 0);

  return (
    <>
      <div className="stat-row">
        <div className="stat">
          <b>{stats.users}</b>
          <span>игроков</span>
        </div>
        <div className="stat">
          <b>{rub(stats.balance_sum)}</b>
          <span>₽ на балансах</span>
        </div>
        <div className="stat">
          <b>{stats.gram}</b>
          <span>GRAM на кассе</span>
        </div>
      </div>
      <p className="adm-note" style={{ marginBottom: 14 }}>
        1 GRAM = {rub(stats.gram_rub)} ₽ · касса ≈ {rub(Math.round(stats.gram * stats.gram_rub))} ₽ · профит игр {rub(profit)} ₽
      </p>

      <div className="sec-label">Игры</div>
      <div className="adm-table">
        <div className="adm-tr adm-th">
          <span>Игра</span>
          <span>Партий</span>
          <span>В/П</span>
          <span>Оборот</span>
          <span>Профит</span>
        </div>
        {stats.games.map((g) => (
          <div key={g.game} className="adm-tr">
            <span>{GAMES[g.game] ?? g.game}</span>
            <span>{rub(g.n)}</span>
            <span>
              <b style={{ color: "var(--green)" }}>{g.wins}</b> / <b style={{ color: "var(--red)" }}>{g.losses}</b>
            </span>
            <span>{rub(g.turnover)}</span>
            <span style={{ color: g.turnover - g.payouts >= 0 ? "var(--green)" : "var(--red)" }}>
              {rub(g.turnover - g.payouts)}
            </span>
          </div>
        ))}
      </div>

      <div className="sec-label" style={{ marginTop: 20 }}>Подарки на складе ({giftsTotal} шт)</div>
      <div className="adm-inv">
        {stats.gifts.map((g) => {
          const meta = catalog.find((c) => c.gift_id === g.gift_id);
          return (
            <div key={g.gift_id} className="adm-inv-item">
              {meta?.has_img ? <img src={giftSrc(meta)} alt="" loading="lazy" /> : <span>{g.emoji}</span>}
              <small>{meta ? giftLabel(meta) : g.gift_id}</small>
              <b>×{g.count}</b>
            </div>
          );
        })}
      </div>
    </>
  );
}

export function Admin() {
  const { go } = useCasino();
  const [section, setSection] = useState<Section>("users");
  const sections: { id: Section; label: string }[] = [
    { id: "users", label: "Пользователи" },
    { id: "nft", label: "NFT" },
    { id: "settings", label: "Настройки" },
    { id: "stats", label: "Статистика" },
  ];

  return (
    <div className="rise-in">
      <h2 className="screen-title">Админка</h2>
      <div className="mode-switch">
        {sections.map((s) => (
          <button key={s.id} className={section === s.id ? "on" : ""} onClick={() => setSection(s.id)}>
            {s.label}
          </button>
        ))}
      </div>
      {section === "users" && <AdminUsers />}
      {section === "nft" && <AdminNftSection />}
      {section === "settings" && <AdminSettingsSection />}
      {section === "stats" && <AdminStatsSection />}
      <div style={{ height: 12 }} />
      <button className="btn-ghost" style={{ width: "100%" }} onClick={() => go({ id: "profile" })}>
        Вернуться в профиль
      </button>
    </div>
  );
}
