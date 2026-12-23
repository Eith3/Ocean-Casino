import { useEffect, useMemo, useRef, useState } from "react";
import { api, giftLabel, multLabel, rub, type GiftMeta } from "@/api";
import { useCasino } from "@/store";
import { GiftImg, Sheet } from "@/shell";
import { errText } from "@/screens";

type Pick = { fromId: string; toId: string };

export function Upgrade() {
  const { screen, inventory, catalog, showToast, applyState, refresh } = useCasino();
  const preTarget = screen.id === "upgrade" ? screen.targetId : undefined;

  const invItems = useMemo(
    () =>
      inventory
        .filter((i) => i.count > 0)
        .map((i) => ({ ...i, gift_id: i.gift_id }))
        .sort((a, b) => b.price_rub - a.price_rub),
    [inventory],
  );

  const [fromId, setFromId] = useState<string>("");
  const [toId, setToId] = useState<string>("");
  const [targets, setTargets] = useState<GiftMeta[]>([]);
  const [fromSheet, setFromSheet] = useState(false);
  const [toSheet, setToSheet] = useState(false);
  const [confirmSheet, setConfirmSheet] = useState(false);
  const [spinning, setSpinning] = useState(false);
  const [result, setResult] = useState<{ win: boolean; text: string; sub: string } | null>(null);
  const [ballAngle, setBallAngle] = useState(0);
  const ballAngleRef = useRef(0);
  const ringRef = useRef<HTMLDivElement>(null);

  const fromGift = useMemo(
    () => invItems.find((i) => i.gift_id === fromId) ?? invItems[0],
    [invItems, fromId],
  );
  const effFromId = fromGift?.gift_id ?? "";

  const toGift = useMemo(
    () => targets.find((t) => t.gift_id === toId) ?? targets[0],
    [targets, toId],
  );
  const effToId = toGift?.gift_id ?? "";

  // цели для выбранного подарка
  useEffect(() => {
    if (!effFromId) {
      setTargets([]);
      return;
    }
    api.upgradeTargets(effFromId).then((r) => {
      if (r.ok) {
        const sorted = [...r.targets].sort((a, b) => a.price_rub - b.price_rub);
        setTargets(sorted);
        if (preTarget && sorted.some((t) => t.gift_id === preTarget)) setToId(preTarget);
        else if (!sorted.some((t) => t.gift_id === toId)) setToId(sorted[0]?.gift_id ?? "");
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [effFromId]);

  // восстановление недокрученного раунда
  useEffect(() => {
    api.upgradePending().then((r) => {
      if (r.ok && r.pending && !spinning) {
        runSpin(r.pending.round_id, r.pending.chance, { fromId: r.pending.stake.gift_id, toId: r.pending.target.gift_id }, true);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const chance =
    fromGift && toGift && toGift.price_rub > 0
      ? Math.max(1, Math.min(95, Math.round((fromGift.price_rub / toGift.price_rub) * 95)))
      : 0;
  const mult = fromGift && toGift && fromGift.price_rub > 0 ? toGift.price_rub / fromGift.price_rub : 0;

  const C = 2 * Math.PI * 120;

  const runSpin = (roundId: number, pct: number, pick: Pick, isPending = false) => {
    setSpinning(true);
    setResult(null);
    setConfirmSheet(false);
    const doSpin = (targetFrac: number) =>
      new Promise<void>((resolve) => {
        const start = ballAngleRef.current % 360;
        const total = 3 * 360 + ((targetFrac * 360 - start + 360) % 360);
        const dur = 4200;
        const t0 = performance.now();
        const ease = (t: number) => 1 - Math.pow(1 - t, 3);
        const frame = (now: number) => {
          const p = Math.min(1, (now - t0) / dur);
          const a = start + total * ease(p);
          ballAngleRef.current = a;
          setBallAngle(a);
          if (p < 1) requestAnimationFrame(frame);
          else resolve();
        };
        requestAnimationFrame(frame);
      });

    (async () => {
      let win = false;
      let giftName = "";
      if (isPending) {
        // честный исход уже известен серверу — крутим к случайной точке, затем спрашиваем результат
        await doSpin(Math.random());
        const res = await api.upgradeFinish(roundId);
        if (res.ok) {
          win = Boolean(res.win);
          giftName = res.gift ? giftLabel(res.gift) : "";
          applyState(res);
          refresh();
        }
      } else {
        // крутим заранее к точке, соответствующей честному исходу из /finish после begin:
        // сначала begin → затем спин → затем finish (результат уже предопределён сервером)
        const begin = await api.upgradeBegin(pick.fromId, pick.toId, Math.random().toString(36).slice(2));
        if (!begin.ok || begin.round_id == null) {
          showToast(errText(begin.error));
          setSpinning(false);
          return;
        }
        const serverPct = begin.chance ?? pct;
        // угол определяется после finish, но чтобы не спойлерить — крутим к границе зоны выигрыша,
        // затем уточняем по roll из finish
        await doFracSpin(0.5);
        const res = await api.upgradeFinish(begin.round_id);
        if (!res.ok) {
          showToast(errText(res.error));
          setSpinning(false);
          return;
        }
        win = Boolean(res.win);
        giftName = res.gift ? giftLabel(res.gift) : "";
        applyState(res);
        refresh();
        void serverPct;
      }
      setResult({
        win,
        text: win ? "Выиграл" : "Проиграл",
        sub: win ? `${giftName} уже в инвентаре` : "подарок сгорел",
      });
      window.setTimeout(() => {
        setResult(null);
        setSpinning(false);
      }, 2400);
    })();

    function doFracSpin(frac: number) {
      return doSpin(frac);
    }
  };

  const spinTo = async () => {
    if (spinning || !effFromId || !effToId) return;
    if (!toGift || !fromGift) return;
    if (toGift.price_rub <= fromGift.price_rub) {
      showToast("Цель должна быть дороже твоего подарка");
      return;
    }
    runSpin(0, chance, { fromId: effFromId, toId: effToId });
  };

  const pickGrid = (
    items: { gift_id: string; emoji?: string; has_img?: number; price_rub: number; count?: number; stars?: number }[],
    activeId: string,
    onPick: (id: string) => void,
  ) => (
    <div className="pick-grid">
      {items.map((g) => (
        <button key={g.gift_id} className={`gp${g.gift_id === activeId ? " on" : ""}`} onClick={() => onPick(g.gift_id)}>
          <div className="ph">
            {g.count != null && <span className="badge">x{g.count}</span>}
            <GiftImg gift={g} />
          </div>
          <span className="gp-p">{rub(g.price_rub)} ₽</span>
        </button>
      ))}
    </div>
  );

  return (
    <div className="rise-in">
      <h2 className="screen-title">Апгрейд</h2>

      <div className="upg-io">
        <div className="col">
          <div className="gift-tile" onClick={() => !spinning && setFromSheet(true)}>
            {fromGift ? (
              <>
                {fromGift.count != null && <span className="badge">x{fromGift.count}</span>}
                <GiftImg gift={fromGift} />
                <span className="val">{rub(fromGift.price_rub)} ₽</span>
              </>
            ) : (
              <span className="emoji" style={{ fontSize: 30 }}>?</span>
            )}
          </div>
          <button className="pick-btn" disabled={spinning} onClick={() => setFromSheet(true)}>
            Выбрать подарок
          </button>
        </div>
        <div className="upg-arrow">➜</div>
        <div className="col">
          <div className="gift-tile to" onClick={() => !spinning && targets.length > 0 && setToSheet(true)}>
            {toGift ? (
              <>
                <GiftImg gift={toGift} />
                <span className="val">{rub(toGift.price_rub)} ₽</span>
              </>
            ) : (
              <span className="emoji" style={{ fontSize: 30 }}>?</span>
            )}
          </div>
          <button className="pick-btn" disabled={spinning || !targets.length} onClick={() => setToSheet(true)}>
            Хочу подарок
          </button>
        </div>
      </div>

      <div className="ring-zone" ref={ringRef}>
        <svg viewBox="0 0 270 270">
          <circle className="ring-bg" cx="135" cy="135" r="120" />
          <circle
            className="ring-win"
            cx="135"
            cy="135"
            r="120"
            strokeDasharray={`${(C * chance) / 100} ${C}`}
          />
        </svg>
        <div className="ring-center">
          <div className="pct">{chance}%</div>
          <div className="lbl">шанс успеха</div>
        </div>
        <div
          className="ring-ball"
          style={{
            transform: `rotate(${ballAngle}deg) translateY(calc(min(270px,74vw)/-2))`,
          }}
        />
        <div className={`ring-result${result ? " show" : ""}`}>
          <div className={`r ${result?.win ? "win" : "lose"}`}>{result?.text}</div>
          <div className="d">{result?.sub}</div>
        </div>
      </div>

      <div className="upg-foot">
        <span>
          Множитель: <b>x{multLabel(mult)}</b>
        </span>
        <span>
          Цель ≈ <b>{toGift ? `${rub(toGift.price_rub)} ₽` : "—"}</b>
        </span>
      </div>

      <button
        className="btn-main"
        disabled={spinning || !fromGift || !toGift}
        onClick={() => setConfirmSheet(true)}
      >
        {spinning ? "Крутим…" : `Улучшить · шанс ${chance}%`}
      </button>

      {invItems.length > 0 && (
        <>
          <div className="sec-label" style={{ marginTop: 16 }}>
            Твой подарок
          </div>
          <div className="gift-picker">
            {invItems.slice(0, 10).map((g) => (
              <button key={g.gift_id} className={`gp${g.gift_id === effFromId ? " on" : ""}`} disabled={spinning} onClick={() => setFromId(g.gift_id)}>
                <GiftImg gift={g} />
                <span className="gp-p">{rub(g.price_rub)} ₽</span>
              </button>
            ))}
          </div>
        </>
      )}
      {targets.length > 0 && (
        <>
          <div className="sec-label" style={{ marginTop: 10 }}>
            Подарок, который хочешь получить
          </div>
          <div className="gift-picker">
            {targets.slice(0, 10).map((g) => (
              <button key={g.gift_id} className={`gp${g.gift_id === effToId ? " on" : ""}`} disabled={spinning} onClick={() => setToId(g.gift_id)}>
                <GiftImg gift={g} />
                <span className="gp-p">{rub(g.price_rub)} ₽</span>
              </button>
            ))}
          </div>
        </>
      )}

      {fromSheet && (
        <Sheet title="Твой подарок" onClose={() => setFromSheet(false)}>
          {invItems.length === 0 ? (
            <p style={{ color: "var(--mut)", fontSize: 14 }}>Инвентарь пуст — открой кейс.</p>
          ) : (
            pickGrid(invItems, effFromId, (id) => {
              setFromId(id);
              setFromSheet(false);
            })
          )}
        </Sheet>
      )}
      {toSheet && (
        <Sheet title="Хочу подарок" onClose={() => setToSheet(false)}>
          {pickGrid(targets, effToId, (id) => {
            setToId(id);
            setToSheet(false);
          })}
        </Sheet>
      )}
      {confirmSheet && fromGift && toGift && (
        <Sheet title="Улучшение" onClose={() => setConfirmSheet(false)}>
          <div className="confirm-io">
            <div className="gift-tile">
              <GiftImg gift={fromGift} />
              <span className="val">{rub(fromGift.price_rub)} ₽</span>
            </div>
            <div className="upg-arrow">➜</div>
            <div className="gift-tile to">
              <GiftImg gift={toGift} />
              <span className="val">{rub(toGift.price_rub)} ₽</span>
            </div>
          </div>
          <div className="confirm-rows">
            <div className="cr">
              <span>Шанс успеха</span>
              <b className="hl">{chance}%</b>
            </div>
            <div className="cr">
              <span>Множитель</span>
              <b>x{multLabel(mult)}</b>
            </div>
            <div className="cr">
              <span>При проигрыше</span>
              <b style={{ color: "var(--red)" }}>подарок сгорит</b>
            </div>
          </div>
          <button className="btn-main" onClick={spinTo}>
            Крутить · {chance}%
          </button>
        </Sheet>
      )}
    </div>
  );
}
