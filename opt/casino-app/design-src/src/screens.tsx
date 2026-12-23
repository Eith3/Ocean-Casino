import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, giftLabel, multLabel, rub, type CaseInfo, type GiftMeta, type SlotsInfo, type SpinResult } from "@/api";
import { useCasino } from "@/store";
import { GiftImg, Sheet } from "@/shell";

const ERRORS: Record<string, string> = {
  money: "Не хватает средств",
  blocked: "Аккаунт заблокирован",
  token: "Сессия устарела",
  limit: "Лимит запросов",
  already: "Раунд уже идёт",
  no_game: "Нет активного раунда",
  late: "Поздно — раунд крашнулся",
};

export function errText(e?: string) {
  return (e && ERRORS[e]) || "Ошибка, попробуй ещё раз";
}

const GAME_LABELS: Record<string, string> = {
  case: "Кейс",
  slots2: "Слоты",
  roulette: "Рулетка",
  crash: "Краш",
  upgrade: "Апгрейд",
  scratch: "Скретч",
};

/* ═══════════════ ЛОББИ ═══════════════ */

export function Lobby() {
  const { go } = useCasino();
  const [wins, setWins] = useState<{ name: string; game: string; bet: number; win: number }[]>([]);

  useEffect(() => {
    api.recent().then((r) => {
      if (r.ok) setWins(r.wins.slice(0, 8));
    });
  }, []);

  const marquee = useMemo(() => {
    if (!wins.length) return <span>Скоро здесь будут живые заносы…</span>;
    const items = wins.map((w, i) => (
      <span key={i}>
        <b>{w.name}</b> выиграл в {GAME_LABELS[w.game] ?? w.game} <span className="plus">+{rub(w.win)} ₽</span>
      </span>
    ));
    return (
      <>
        {items}
        {items}
      </>
    );
  }, [wins]);

  return (
    <div className="rise-in">
      <div className="season">
        <img src="/assets/oki_season.jpg" alt="" />
        <div className="veil" />
        <div className="season-tag">Ocean Casino</div>
        <div className="season-info">
          <div className="s-name">Океан заносов</div>
          <div className="s-meta">
            <span className="s-chip">кейсы · слоты · краш</span>
            <span className="s-chip">скретч · апгрейд</span>
          </div>
          <div className="s-reward">
            Главный приз · <b>Diamond Ring</b>
          </div>
        </div>
      </div>

      <div className="marquee">
        <div className="marquee-track">{marquee}</div>
      </div>

      <div className="sec-label">Игры</div>
      <div className="games-grid">
        <button className="game-tile wide" style={{ ["--rim" as never]: "var(--blue)", ["--glow" as never]: "rgba(79,140,255,.35)" }} onClick={() => go({ id: "cases" })}>
          <img src="/assets/gcases.jpg" alt="" />
          <div className="veil" />
          <span className="g-txt">
            <b>Кейсы</b>
            <small>поднимай тир подарков</small>
          </span>
          <span className="g-go">→</span>
        </button>
        <button className="game-tile" style={{ ["--rim" as never]: "var(--vio)", ["--glow" as never]: "rgba(139,92,246,.35)" }} onClick={() => go({ id: "slots" })}>
          <img src="/assets/gslots.jpg" alt="" />
          <div className="veil" />
          <span className="g-txt">
            <b>Слоты</b>
            <small>бонуска · фриспины</small>
          </span>
          <span className="g-go">→</span>
        </button>
        <button className="game-tile" style={{ ["--rim" as never]: "var(--green)", ["--glow" as never]: "rgba(47,208,127,.35)" }} onClick={() => go({ id: "crash" })}>
          <img src="/assets/gcrash.jpg" alt="" />
          <div className="veil" />
          <span className="g-txt">
            <b>Краш</b>
            <small>забирай вовремя</small>
          </span>
          <span className="g-go">→</span>
        </button>
        <button className="game-tile" style={{ ["--rim" as never]: "#ffc94d", ["--glow" as never]: "rgba(255,201,77,.35)" }} onClick={() => go({ id: "upgrade" })}>
          <img src="/assets/gupgrade.jpg" alt="" />
          <div className="veil" />
          <span className="g-txt">
            <b>Апгрейд</b>
            <small>прокачай подарок</small>
          </span>
          <span className="g-go">→</span>
        </button>
        <button className="game-tile" style={{ ["--rim" as never]: "var(--red)", ["--glow" as never]: "rgba(255,92,108,.35)" }} onClick={() => go({ id: "scratch" })}>
          <img src="/assets/gscratch.jpg" alt="" />
          <div className="veil" />
          <span className="g-txt">
            <b>Скретч</b>
            <small>стирай и забирай</small>
          </span>
          <span className="g-go">→</span>
        </button>
      </div>

      {wins.length > 0 && (
        <>
          <div className="sec-label" style={{ marginTop: 18 }}>
            Последние заносы
          </div>
          <div className="big-wins">
            {wins.slice(0, 3).map((w, i) => (
              <div className="win-row rise-in" key={i}>
                <GiftImg gift={{ gift_id: "win", emoji: "🏆" }} />
                <span className="w-txt">
                  <b>{w.name}</b> в {GAME_LABELS[w.game] ?? w.game}
                  <small>ставка {rub(w.bet)} ₽</small>
                </span>
                <span className="w-amt">+{rub(w.win)}</span>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

/* ═══════════════ КЕЙСЫ ═══════════════ */

const CASE_STYLE: { match: RegExp; rim: string; glow: string; art: string }[] = [
  { match: /start|старт/i, rim: "#4f8cff", glow: "rgba(79,140,255,.35)", art: "/assets/case_blue.jpg" },
  { match: /pro|про/i, rim: "#8b5cf6", glow: "rgba(139,92,246,.35)", art: "/assets/case_violet.jpg" },
  { match: /whale|океан|ocean/i, rim: "#2fd27f", glow: "rgba(47,208,127,.35)", art: "/assets/case_green.jpg" },
  { match: /.*/, rim: "#ffc94d", glow: "rgba(255,201,77,.35)", art: "/assets/case_gold.jpg" },
];

function caseStyle(c: CaseInfo) {
  return CASE_STYLE.find((s) => s.match.test(c.key)) ?? CASE_STYLE[3];
}

export function Cases() {
  const { cases, go } = useCasino();
  return (
    <div className="rise-in">
      <h2 className="screen-title">Кейсы</h2>
      <div className="case-list">
        {cases.map((c) => {
          const s = caseStyle(c);
          return (
            <button
              key={c.key}
              className="case-block"
              style={{ ["--rim" as never]: s.rim, ["--glow" as never]: s.glow }}
              onClick={() => go({ id: "caseopen", caseId: c.key })}
            >
              <img className="case-bg" src={s.art} alt="" />
              <div className="veil" />
              <span className="tier-tab">{c.name}</span>
              <span className="price-tab">{rub(c.price)} ₽</span>
              <div className="meta">
                <span className="nm">
                  {c.name}
                  <small>
                    {c.lo != null && c.hi != null ? `подарки ${rub(c.lo)}–${rub(c.hi)} ₽` : "океанский дроп"}
                  </small>
                </span>
                <span className="open">ОТКРЫТЬ →</span>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}

/* ═══════════════ ОТКРЫТИЕ КЕЙСА ═══════════════ */

function casePool(catalog: GiftMeta[], c?: CaseInfo): GiftMeta[] {
  let pool = catalog.filter((g) => g.price_rub > 0);
  if (c && c.lo != null && c.hi != null) {
    const ranged = pool.filter((g) => g.price_rub >= (c.lo ?? 0) && g.price_rub <= (c.hi ?? Infinity));
    if (ranged.length >= 4) pool = ranged;
  }
  return pool.slice(0, 12);
}

export function CaseOpen() {
  const { screen, cases, catalog, applyState, showToast, refresh } = useCasino();
  const caseId = screen.id === "caseopen" ? screen.caseId : "";
  const info = cases.find((c) => c.key === caseId);
  const style = info ? caseStyle(info) : CASE_STYLE[3];
  const pool = useMemo(() => casePool(catalog, info), [catalog, info]);

  const reelRef = useRef<HTMLDivElement>(null);
  const [spinning, setSpinning] = useState(false);
  const [tiles, setTiles] = useState<GiftMeta[]>([]);

  const TILE = 106; // 96 + gap 10
  const WIN_INDEX = 26;

  useEffect(() => {
    if (!pool.length) return;
    const base: GiftMeta[] = [];
    for (let i = 0; i < 40; i++) base.push(pool[i % pool.length]);
    setTiles(base);
    requestAnimationFrame(() => {
      const reel = reelRef.current;
      if (reel) {
        reel.style.transition = "none";
        reel.style.transform = `translateX(${-TILE * 2}px)`;
      }
    });
  }, [pool]);

  const open = async () => {
    if (spinning || !info) return;
    setSpinning(true);
    const res = await api.openCase(info.key);
    if (!res.ok || !res.gift) {
      showToast(errText(res.error));
      setSpinning(false);
      return;
    }
    const strip = [...tiles];
    strip[WIN_INDEX] = res.gift;
    setTiles(strip);
    requestAnimationFrame(() => {
      const reel = reelRef.current;
      if (!reel) return;
      const winX = WIN_INDEX * TILE + TILE / 2;
      const center = reel.parentElement!.clientWidth / 2;
      const target = -(winX - center);
      reel.style.transition = "none";
      reel.style.transform = `translateX(${-TILE * 2}px)`;
      void reel.offsetHeight;
      reel.style.transition = "transform 3.8s cubic-bezier(.12,.6,.08,1)";
      reel.style.transform = `translateX(${target}px)`;
    });
    window.setTimeout(() => {
      applyState(res);
      showToast(`Выпал подарок · ${giftLabel(res.gift)}`);
      refresh();
      setSpinning(false);
    }, 4000);
  };

  if (!info) return null;
  return (
    <div className="rise-in">
      <h2 className="screen-title">{info.name}</h2>
      <div className="case-hero">
        <img src={style.art} alt="" />
        <div>
          <div className="t">Удача уже близко</div>
          <div className="s">
            {pool.length} подарков внутри · {info.lo != null && info.hi != null ? `${rub(info.lo)}–${rub(info.hi)} ₽` : "океанский дроп"}
          </div>
        </div>
      </div>
      <div className="reel-wrap">
        <div className="reel-window">
          <div className="reel" ref={reelRef}>
            {tiles.map((g, i) => (
              <div className={`gift-tile${i === WIN_INDEX ? " legendary" : ""}`} key={i}>
                <GiftImg gift={g} />
              </div>
            ))}
          </div>
        </div>
        <div className="needle" />
      </div>
      <button className="btn-main" style={{ marginTop: 14 }} disabled={spinning || pool.length === 0} onClick={open}>
        {spinning ? "Крутим…" : `Открыть · ${rub(info.price)} ₽`}
      </button>
      <div className="sec-label" style={{ marginTop: 18 }}>
        Содержимое кейса
      </div>
      <div className="drop-log">
        {pool.slice(0, 6).map((g) => (
          <div className="row rise-in" key={g.gift_id}>
            <GiftImg gift={g} />
            <span className="who" style={{ color: "var(--mut)", flex: 1 }}>
              {giftLabel(g)}
            </span>
            <span className="win">{rub(g.price_rub)} ₽</span>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ═══════════════ ПРОФИЛЬ / ИНВЕНТАРЬ ═══════════════ */

export function Profile() {
  const { inventory, balance, gamesPlayed, gamesWon, go, setDeposit, showToast, refresh, applyState, isAdmin } = useCasino();
  const total = inventory.reduce((s, i) => s + i.price_rub * i.count, 0);
  const kinds = inventory.reduce((s, i) => s + i.count, 0);
  const [busyId, setBusyId] = useState<string | null>(null);

  const sell = async (giftId: string) => {
    if (busyId) return;
    setBusyId(giftId);
    try {
      const res = await api.sell(giftId);
      if (res.ok) {
        applyState(res);
        showToast(`Продано за ${rub(res.price ?? 0)} ₽`);
        refresh();
      } else {
        showToast(errText(res.error));
      }
    } finally {
      setBusyId(null);
    }
  };

  const withdraw = async (giftId: string) => {
    if (busyId) return;
    setBusyId(giftId);
    try {
      const res = await api.withdraw(giftId);
      if (res.ok) {
        applyState(res);
        showToast("Вывод отправлен в бот");
        refresh();
      } else {
        showToast(errText(res.error));
      }
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="rise-in">
      <h2 className="screen-title">Профиль</h2>
      <div className="stat-row">
        <div className="stat">
          <b>{rub(balance)}</b>
          <span>баланс ₽</span>
        </div>
        <div className="stat">
          <b>{gamesPlayed}</b>
          <span>игр</span>
        </div>
        <div className="stat">
          <b>{gamesWon}</b>
          <span>заносов</span>
        </div>
      </div>

      {isAdmin && (
        <button className="adm-entry" onClick={() => go({ id: "admin" })}>
          <span className="ae-ic">⚙</span>
          <span className="ae-txt">
            <b>Админ-меню</b>
            <small>пользователи · NFT · настройки · статистика</small>
          </span>
          <span className="ae-go">→</span>
        </button>
      )}

      <div className="sec-label">Инвентарь</div>
      {inventory.length === 0 ? (
        <p style={{ color: "var(--mut)", fontSize: 14, margin: "0 2px 14px" }}>
          Пока пусто — открой кейс или купи скретч-карту.
        </p>
      ) : (
        <>
          <p style={{ color: "var(--mut)", margin: "-8px 2px 16px", fontSize: 14 }}>
            {kinds} шт · <span className="price">{rub(total)} ₽</span>
          </p>
          <div className="inv-grid">
            {inventory.map((it) => (
              <div className="panel inv-card rise-in" key={it.gift_id}>
                <div className="gift-tile">
                  <span className="badge">x{it.count}</span>
                  <GiftImg gift={it} />
                </div>
                <div className="inv-name">{giftLabel(it)}</div>
                <div className="price">{rub(it.price_rub)} ₽</div>
                <div className="row">
                  <button className="btn-ghost sell" disabled={busyId === it.gift_id} onClick={() => sell(it.gift_id)}>
                    Продать
                  </button>
                  <button className="btn-ghost" disabled={busyId === it.gift_id} onClick={() => withdraw(it.gift_id)}>
                    Вывести
                  </button>
                </div>
                <button className="btn-ghost upg-cta" onClick={() => go({ id: "upgrade", targetId: it.gift_id })}>
                  Хочу подарок
                </button>
              </div>
            ))}
          </div>
        </>
      )}

      <div className="topup panel">
        <div className="txt">
          <b>Пополнение GRAM</b>
          на адрес кассы · зачисление автоматически
        </div>
        <button className="btn-main" onClick={() => setDeposit(true)}>
          Пополнить
        </button>
      </div>
    </div>
  );
}

