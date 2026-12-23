import { useEffect, useMemo, useRef, useState } from "react";
import { api, giftLabel, multLabel, rub, type GiftMeta, type SlotSymbol, type SlotsInfo } from "@/api";
import { useCasino } from "@/store";
import { GiftImg, Sheet } from "@/shell";
import { errText } from "@/screens";

const CELL = 88;
const VISIBLE = 3;

function symCell(sym: SlotSymbol | null, emoji?: string) {
  if (!sym) return <div className="s-cell"><span className="emoji">{emoji ?? "🎁"}</span></div>;
  if (sym.kind === "wild")
    return <div className="s-cell sym-wild">WILD</div>;
  if (sym.kind === "scatter")
    return <div className="s-cell sym-scatter">★ SCATTER</div>;
  if (sym.kind === "bonus")
    return <div className="s-cell sym-bonus">★ БОНУС</div>;
  return (
    <div className="s-cell">
      <GiftImg gift={sym} />
    </div>
  );
}

/* ═══════════════ СЛОТЫ ═══════════════ */

export function Slots() {
  const { showToast, applyState } = useCasino();
  const [info, setInfo] = useState<SlotsInfo | null>(null);
  const [game, setGame] = useState("rush");
  const [bet, setBet] = useState(50);
  const [busy, setBusy] = useState(false);
  const [buyBusy, setBuyBusy] = useState(false);
  const [result, setResult] = useState<{ win: number; total: number; bonus: number } | null>(null);
  const stripsRef = useRef<(HTMLDivElement | null)[]>([]);
  const symMapRef = useRef<Map<string, SlotSymbol>>(new Map());

  useEffect(() => {
    api.slotsInfo().then((r) => {
      if (r.ok) {
        setInfo(r);
        const g = Object.keys(r.games)[0];
        if (g) setGame(g);
      }
    });
  }, []);

  const cfg = info?.games[game];
  const reels = cfg?.reels ?? 3;
  const buyCost = cfg?.buy ? bet * cfg.buy : 0;

  const rndSym = useCallbackFor(game, info);

  function spin(buy: boolean) {
    if (busy || buyBusy || !cfg) return;
    if (buy) setBuyBusy(true);
    else setBusy(true);
    setResult(null);
    api.slots2(game, bet, buy).then((res) => {
      if (!res.ok) {
        showToast(errText(res.error));
        setBusy(false);
        setBuyBusy(false);
        return;
      }
      const symbols = cfg.symbols;
      symMapRef.current = new Map(symbols.map((s) => [s.gift_id, s]));
      const grid = res.grid; // grid[reel][row]
      const order = Array.from({ length: reels }, (_, i) => i);
      order.forEach((ri, ci) => {
        const strip = stripsRef.current[ci];
        if (!strip) return;
        const filler = Array.from({ length: 9 }, rndSym);
        const col = (grid[ri] ?? []).map((id) => symMapRef.current.get(id) ?? null);
        const seq = [...filler, ...col];
        strip.dataset.len = String(seq.length);
        // render через innerHTML нельзя — React; используем ключи: пересоздаём полосу
        strip.innerHTML = "";
        seq.forEach((s, idx) => {
          const el = document.createElement("div");
          el.style.height = `${CELL}px`;
          el.style.display = "grid";
          el.style.placeItems = "center";
          el.dataset.idx = String(idx);
          strip.appendChild(el);
        });
        stripRender(strip, seq);
        strip.style.transition = "none";
        strip.style.transform = "translateY(0)";
        void strip.offsetHeight;
        strip.style.transition = `transform ${1.5 + ci * 0.35}s cubic-bezier(.12,.55,.08,1)`;
        strip.style.transform = `translateY(-${(seq.length - VISIBLE) * CELL}px)`;
      });
      const total = 1500 + (reels - 1) * 350 + 150;
      window.setTimeout(() => {
        setBusy(false);
        setBuyBusy(false);
        applyState(res);
        const bonusTotal = res.bonus?.total ?? 0;
        setResult({ win: res.win, total: res.total_win, bonus: bonusTotal });
        if (res.total_win > 0) showToast(`Занос +${rub(res.total_win)} ₽`);
      }, total);
    });
  }

  if (!info || !cfg)
    return (
      <div className="rise-in">
        <h2 className="screen-title">Слоты</h2>
        <div className="spinner" />
      </div>
    );

  return (
    <div className="rise-in">
      <h2 className="screen-title">Слоты</h2>
      <div className="mode-switch">
        {Object.entries(info.games).map(([key, g]) => (
          <button key={key} className={game === key ? "on" : ""} onClick={() => !busy && setGame(key)}>
            {g.name}
          </button>
        ))}
      </div>

      <div className="slot-machine panel" style={{ gridTemplateColumns: `repeat(${reels},1fr)` }}>
        {Array.from({ length: reels }, (_, i) => (
          <div className="s-col" key={i}>
            <div
              className="s-strip"
              ref={(el) => {
                stripsRef.current[i] = el;
              }}
            />
          </div>
        ))}
      </div>

      {result && (
        <div className="slot-status show">
          <span className="fs">{result.total > 0 ? `ВЫИГРЫШ +${rub(result.total)} ₽` : "БЕЗ ВЫИГРЫША"}</span>
          <span className="ml">{result.bonus > 0 ? `БОНУС ${rub(result.bonus)} ₽` : `СТАВКА ${rub(bet)} ₽`}</span>
        </div>
      )}

      <div className="panel" style={{ marginTop: 14, padding: 16, display: "flex", flexDirection: "column", gap: 12 }}>
        <div className="bet-row">
          {[10, 50, 100, 500].map((v) => (
            <div key={v} className={`chip-btn${bet === v ? " on" : ""}`} onClick={() => !busy && setBet(v)}>
              {v}
            </div>
          ))}
        </div>
        <button className="btn-main" disabled={busy || buyBusy} onClick={() => spin(false)}>
          {busy ? "Крутим…" : `Крутить · ${rub(bet)} ₽`}
        </button>
        {cfg.buy > 0 && (
          <button className="btn-ghost" disabled={busy || buyBusy} onClick={() => spin(true)}>
            {buyBusy ? "Крутим бонус…" : `Купить бонус · ${rub(buyCost)} ₽`}
          </button>
        )}
        <button className="btn-ghost" onClick={() => showToast(paytableText(cfg.symbols))}>
          Таблица выплат
        </button>
      </div>
    </div>
  );
}

function useCallbackFor(game: string, info: SlotsInfo | null): () => SlotSymbol {
  const cfg = info?.games[game];
  return () => {
    const symbols = cfg?.symbols ?? [];
    if (!symbols.length) return null as unknown as SlotSymbol;
    return symbols[Math.floor(Math.random() * symbols.length)];
  };
}

function stripRender(strip: HTMLDivElement, seq: (SlotSymbol | null)[]) {
  // Рендерим ячейки напрямую в DOM — вне React-дерева, чтобы анимация была плавной
  const cells = strip.children;
  for (let i = 0; i < seq.length; i++) {
    const host = cells[i] as HTMLElement;
    if (!host) continue;
    const s = seq[i];
    host.className = "s-cell";
    host.innerHTML = "";
    if (!s) {
      host.innerHTML = `<span class="emoji" style="font-size:44px">🎁</span>`;
    } else if (s.kind === "wild") {
      host.classList.add("sym-wild");
      host.textContent = "WILD";
    } else if (s.kind === "scatter") {
      host.classList.add("sym-scatter");
      host.textContent = "★ SCATTER";
    } else if (s.kind === "bonus") {
      host.classList.add("sym-bonus");
      host.textContent = "★ БОНУС";
    } else {
      const img = document.createElement("img");
      img.src = `/gifts/${s.gift_id}.png`;
      img.style.width = "100%";
      img.style.height = "100%";
      img.style.objectFit = "cover";
      host.appendChild(img);
    }
  }
}

function paytableText(symbols: SlotSymbol[]) {
  const parts = symbols
    .filter((s) => s.kind === "reg" || s.kind === "wild")
    .map((s) => `${giftLabel(s)}: ×3=${s.pay3} ×4=${s.pay4} ×5=${s.pay5}`);
  return parts.join(" · ") || "Нет данных";
}

/* ═══════════════ КРАШ ═══════════════ */

type CrashPhase = "idle" | "flying" | "crashed";

export function Crash() {
  const { showToast, applyState } = useCasino();
  const [bet, setBet] = useState(50);
  const [phase, setPhase] = useState<CrashPhase>("idle");
  const [mult, setMult] = useState(1);
  const [crashAt, setCrashAt] = useState(0);
  const [cashWin, setCashWin] = useState(0);
  const [history, setHistory] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const cvRef = useRef<HTMLCanvasElement>(null);
  const ptsRef = useRef<{ t: number; m: number }[]>([]);
  const startRef = useRef(0);
  const rafRef = useRef(0);
  const phaseRef = useRef<CrashPhase>("idle");
  phaseRef.current = phase;

  // polling состояния раунда
  useEffect(() => {
    let alive = true;
    const tick = async () => {
      const res = await api.crashState();
      if (!alive) return;
      if (res.ok && res.status === "alive") {
        setPhase((p) => (p === "idle" ? "flying" : p));
        setMult(res.mult);
        applyState(res);
      } else if (res.ok && res.status === "crashed") {
        setPhase((p) => {
          if (p !== "crashed") {
            setCrashAt(res.crash_at);
            setHistory((h) => [res.crash_at, ...h].slice(0, 10));
            applyState(res);
            return "crashed";
          }
          return p;
        });
      } else if (!res.ok && res.error === "no_game") {
        setPhase((p) => (p === "crashed" ? "idle" : p));
      }
    };
    const t = window.setInterval(tick, 200);
    tick();
    return () => {
      alive = false;
      window.clearInterval(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // canvas
  useEffect(() => {
    const cv = cvRef.current;
    if (!cv) return;
    const ctx = cv.getContext("2d")!;
    const size = () => {
      cv.width = cv.clientWidth * 2;
      cv.height = cv.clientHeight * 2;
      ctx.setTransform(2, 0, 0, 2, 0, 0);
    };
    size();
    const onResize = () => size();
    window.addEventListener("resize", onResize);

    let last = performance.now();
    const draw = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      const w = cv.clientWidth;
      const h = cv.clientHeight;
      ctx.clearRect(0, 0, w, h);
      ctx.strokeStyle = "rgba(35,53,92,.6)";
      ctx.lineWidth = 1;
      for (let y = 20; y < h; y += 46) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
      }
      const ph = phaseRef.current;
      if (ph === "flying") {
        if (!startRef.current) startRef.current = now;
        const t = (now - startRef.current) / 1000;
        const m = Math.pow(Math.E, 0.22 * t);
        ptsRef.current.push({ t, m });
      }
      const pts = ptsRef.current;
      if (pts.length > 1) {
        const maxT = Math.max(6, pts[pts.length - 1].t + 1);
        const maxM = Math.max(3, pts[pts.length - 1].m + 0.5);
        ctx.beginPath();
        pts.forEach((p, i) => {
          const x = (p.t / maxT) * w;
          const y = h - (p.m / maxM) * (h - 24) - 8;
          i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
        });
        ctx.strokeStyle = ph === "crashed" ? "#ff5c6c" : "#2fd27f";
        ctx.lineWidth = 3;
        ctx.shadowColor = ph === "crashed" ? "rgba(255,92,108,.7)" : "rgba(47,208,127,.7)";
        ctx.shadowBlur = 14;
        ctx.stroke();
        ctx.shadowBlur = 0;
        const lastP = pts[pts.length - 1];
        const lx = (lastP.t / maxT) * w;
        const ly = h - (lastP.m / maxM) * (h - 24) - 8;
        ctx.fillStyle = ph === "crashed" ? "#ff5c6c" : "#2fd27f";
        ctx.beginPath();
        ctx.arc(lx, ly, 5, 0, 7);
        ctx.fill();
        ctx.fillStyle = ph === "crashed" ? "rgba(255,92,108,.2)" : "rgba(47,208,127,.22)";
        ctx.beginPath();
        ctx.moveTo(0, h);
        ctx.lineTo(lx, ly);
        ctx.lineTo(lx, h);
        ctx.closePath();
        ctx.fill();
      }
      rafRef.current = requestAnimationFrame(draw);
    };
    rafRef.current = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(rafRef.current);
      window.removeEventListener("resize", onResize);
    };
  }, []);

  useEffect(() => {
    if (phase === "flying" && !startRef.current) {
      // старт отрисовки при первом полёте
      startRef.current = 1;
    }
    if (phase === "idle") {
      ptsRef.current = [];
      startRef.current = 0;
      setMult(1);
    }
  }, [phase]);

  const placeBet = async () => {
    if (busy || phase === "flying") return;
    setBusy(true);
    const res = await api.crashBet(bet);
    setBusy(false);
    if (!res.ok) {
      showToast(errText(res.error));
      return;
    }
    setCashWin(0);
    ptsRef.current = [];
    startRef.current = 0;
    setPhase("flying");
  };

  const cashout = async () => {
    const res = await api.crashCashout();
    if (!res.ok) {
      showToast(errText(res.error));
      if (res.error === "late") setPhase("idle");
      return;
    }
    applyState(res);
    setCashWin(res.win ?? 0);
    showToast(`Забрано +${rub(res.win ?? 0)} ₽ (x${multLabel(res.mult ?? 1)})`);
    setPhase("idle");
  };

  const statusText =
    phase === "flying" ? "летит · забирай вовремя" : phase === "crashed" ? `краш x${multLabel(crashAt)} · сгорело` : "ставка принимается";

  return (
    <div className="rise-in">
      <h2 className="screen-title">Краш</h2>
      <div className="crash-chart">
        <canvas ref={cvRef} />
        <div className="crash-mult">
          <div>
            <span id="crashVal" style={{ color: phase === "crashed" ? "#ff5c6c" : mult > 2 ? "var(--green)" : "var(--txt)" }}>
              x{multLabel(phase === "crashed" ? crashAt : mult)}
            </span>
            <small>{statusText}</small>
          </div>
        </div>
      </div>
      <div className="bet-panel panel">
        <div className="bet-row">
          {[10, 50, 100, 500].map((v) => (
            <div key={v} className={`chip-btn${bet === v ? " on" : ""}`} onClick={() => phase !== "flying" && setBet(v)}>
              {v}
            </div>
          ))}
        </div>
        {phase === "flying" ? (
          <button className="cashout show" onClick={cashout}>
            Забрать · {rub(Math.round(bet * mult))} ₽
          </button>
        ) : (
          <button className="btn-main" disabled={busy} onClick={placeBet}>
            {busy ? "Ставим…" : `Ставка · ${rub(bet)} ₽`}
          </button>
        )}
        {cashWin > 0 && phase === "idle" && (
          <p style={{ textAlign: "center", color: "var(--green)", fontWeight: 800, fontSize: 14 }}>
            Забрано +{rub(cashWin)} ₽
          </p>
        )}
      </div>
      {history.length > 0 && (
        <>
          <div className="sec-label" style={{ marginTop: 18 }}>
            Последние множители
          </div>
          <div className="crash-hist">
            {history.map((m, i) => (
              <span key={i} className={m >= 2 ? "hot" : ""}>
                x{multLabel(m)}
              </span>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

/* ═══════════════ СКРЕТЧ ═══════════════ */

export function Scratch() {
  const { showToast, applyState } = useCasino();
  const [card, setCard] = useState<{ tier: string | null; gift: GiftMeta | null; price: number } | null>(null);
  const [revealed, setRevealed] = useState(false);
  const [busy, setBusy] = useState(false);
  const cvRef = useRef<HTMLCanvasElement>(null);
  const drawingRef = useRef(false);
  const readyRef = useRef(false);

  const paintFoil = () => {
    const cv = cvRef.current;
    if (!cv) return;
    const ctx = cv.getContext("2d")!;
    const w = cv.width;
    const h = cv.height;
    const g = ctx.createLinearGradient(0, 0, w, h);
    g.addColorStop(0, "#3d5f9e");
    g.addColorStop(0.28, "#8fb2e8");
    g.addColorStop(0.5, "#54749f");
    g.addColorStop(0.72, "#a8c4ea");
    g.addColorStop(1, "#3a5a96");
    ctx.globalCompositeOperation = "source-over";
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "rgba(255,255,255,.10)";
    for (let i = 0; i < 40; i++) {
      ctx.fillRect(Math.random() * w, Math.random() * h, Math.random() * 60 + 10, 3);
    }
    ctx.fillStyle = "rgba(238,243,255,.9)";
    ctx.font = `italic 700 ${Math.round(h * 0.14)}px "Roboto Condensed", sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.shadowColor = "rgba(0,0,0,.35)";
    ctx.shadowBlur = 14;
    ctx.fillText("С Т Е Р Е Т Ь", w / 2, h / 2);
    ctx.shadowBlur = 0;
    cv.style.transition = "none";
    cv.style.opacity = "1";
    cv.style.pointerEvents = "auto";
  };

  const buy = async () => {
    if (busy) return;
    setBusy(true);
    const res = await api.scratch();
    setBusy(false);
    if (!res.ok) {
      showToast(errText(res.error));
      return;
    }
    applyState(res);
    setCard({ tier: res.tier ?? null, gift: res.gift ?? null, price: res.price ?? 100 });
    setRevealed(false);
    readyRef.current = true;
    requestAnimationFrame(() => {
      const cv = cvRef.current;
      if (cv) {
        cv.width = cv.clientWidth * 2;
        cv.height = cv.clientHeight * 2;
      }
      paintFoil();
    });
  };

  const scratchRatio = () => {
    const cv = cvRef.current;
    if (!cv) return 0;
    const ctx = cv.getContext("2d")!;
    const step = 24;
    const data = ctx.getImageData(0, 0, cv.width, cv.height).data;
    let clear = 0;
    let total = 0;
    for (let i = 3; i < data.length; i += 4 * step) {
      total++;
      if (data[i] === 0) clear++;
    }
    return clear / total;
  };

  const reveal = () => {
    if (revealed) return;
    setRevealed(true);
    readyRef.current = false;
    const cv = cvRef.current;
    if (cv) {
      cv.style.transition = "opacity .6s ease";
      cv.style.opacity = "0";
      cv.style.pointerEvents = "none";
    }
    if (card?.gift) showToast(`Выпал ${giftLabel(card.gift)}`);
  };

  const erase = (e: React.PointerEvent) => {
    const cv = cvRef.current;
    if (!cv || !drawingRef.current || !readyRef.current) return;
    const r = cv.getBoundingClientRect();
    const ctx = cv.getContext("2d")!;
    ctx.globalCompositeOperation = "destination-out";
    ctx.beginPath();
    ctx.arc((e.clientX - r.left) * (cv.width / r.width), (e.clientY - r.top) * (cv.height / r.height), cv.width * 0.045, 0, 7);
    ctx.fill();
  };

  useEffect(() => {
    const up = () => {
      if (!drawingRef.current) return;
      drawingRef.current = false;
      if (readyRef.current && scratchRatio() > 0.42) reveal();
    };
    window.addEventListener("pointerup", up);
    return () => window.removeEventListener("pointerup", up);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [card, revealed]);

  const tierName = card?.tier === "super" ? "супер редкое" : card?.tier === "rare" ? "редкое" : card?.tier === "common" ? "обычный подарок" : null;

  return (
    <div className="rise-in">
      <h2 className="screen-title">Скретч</h2>
      <div className="scratch-panel panel">
        <div className="scratch-prize">
          {!card ? (
            <>
              <div className="p-empty">Карта ждёт</div>
              <div className="p-sub">купи и стирай слой</div>
            </>
          ) : card.gift ? (
            <>
              <GiftImg gift={card.gift} />
              <div className="p-name">{giftLabel(card.gift)}</div>
              <div className="p-sub">
                {tierName} · {rub(card.gift.price_rub)} ₽
              </div>
            </>
          ) : (
            <>
              <div className="p-empty">Пусто…</div>
              <div className="p-sub">повезёт в следующий раз</div>
            </>
          )}
        </div>
        <canvas
          id="scratchCanvas"
          ref={cvRef}
          style={{ opacity: card && !revealed ? 1 : 0, pointerEvents: card && !revealed ? "auto" : "none" }}
          onPointerDown={(e) => {
            if (!readyRef.current) return;
            drawingRef.current = true;
            erase(e);
          }}
          onPointerMove={erase}
        />
      </div>
      <div className="upg-foot">
        <span>
          Карта · <b>{card?.price ?? 100} ₽</b>
        </span>
        <span>
          приз до <b>700 ₽</b>
        </span>
      </div>
      <button className="btn-main" disabled={busy} onClick={buy}>
        {busy ? "Покупаем…" : card ? (revealed ? "Купить карту · 100 ₽" : "Новая карта · 100 ₽") : "Стереть слой · 100 ₽"}
      </button>
      <div className="sec-label" style={{ marginTop: 16 }}>
        Что внутри
      </div>
      <div className="odds">
        <div className="o gold">
          <span className="emoji">💎</span>Супер редкое · 400–700 ₽<b>до 700 ₽</b>
        </div>
        <div className="o">
          <span className="emoji">🎁</span>Редкое · 150–400 ₽<b>до 400 ₽</b>
        </div>
        <div className="o">
          <span className="emoji">🌊</span>Обычный подарок · 30–150 ₽<b>до 150 ₽</b>
        </div>
        <div className="o">
          <span style={{ width: 26, textAlign: "center" }}>∅</span>Ничего<b>0 ₽</b>
        </div>
      </div>
    </div>
  );
}
