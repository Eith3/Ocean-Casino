import { useEffect, useRef, useState, type ReactNode } from "react";
import { api, giftLabel, giftSrc, rub, type DepositInfo } from "@/api";
import { tabOf, useCasino, type Tab } from "@/store";

export function GiftImg({ gift, className }: { gift: { gift_id: string; emoji?: string; has_img?: number; stars?: number }; className?: string }) {
  const src = gift.has_img ? giftSrc(gift) : "";
  if (src) return <img className={className} src={src} alt={giftLabel(gift)} loading="lazy" />;
  return (
    <div className={className} style={{ display: "grid", placeItems: "center", width: "100%", height: "100%" }}>
      <span className="emoji" style={{ fontSize: 42 }}>{gift.emoji || "🎁"}</span>
    </div>
  );
}

export function Sheet({ title, onClose, children }: { title: string; onClose(): void; children: ReactNode }) {
  return (
    <div className="sheet-veil" onClick={onClose}>
      <div className="sheet" onClick={(e) => e.stopPropagation()}>
        <div className="sheet-head">
          <h3>{title}</h3>
          <button onClick={onClose} aria-label="Закрыть">✕</button>
        </div>
        <div className="sheet-body">{children}</div>
      </div>
    </div>
  );
}

const TABS: { tab: Tab; ic: string; label: string }[] = [
  { tab: "lobby", ic: "⌂", label: "Лобби" },
  { tab: "cases", ic: "◈", label: "Кейсы" },
  { tab: "slots", ic: "▣", label: "Слоты" },
  { tab: "crash", ic: "↗", label: "Краш" },
  { tab: "scratch", ic: "▤", label: "Скретч" },
  { tab: "profile", ic: "▢", label: "Профиль" },
];

const DEP_ERRORS: Record<string, string> = {
  amount: "Минимум 1 GRAM",
  limit: "Максимум 3 неоплаченные заявки",
  cashier: "Кассир временно недоступен",
  blocked: "Аккаунт заблокирован",
  token: "Сессия устарела — открой миниапп заново",
  money: "Ошибка суммы",
};

function DepositSheet({ onClose }: { onClose(): void }) {
  const { showToast, refresh } = useCasino();
  const [info, setInfo] = useState<DepositInfo | null>(null);
  const [amount, setAmount] = useState("5");
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<{ id: number; amount_gram: number; rub: number; address: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const pendingCountRef = useRef(0);

  const load = async () => {
    const d = await api.depositInfo();
    if (d.ok) setInfo(d);
  };

  useEffect(() => {
    load();
    const t = window.setInterval(async () => {
      const d = await api.depositInfo();
      if (!d.ok) return;
      setInfo(d);
      if (pendingCountRef.current > 0 && d.pending.length < pendingCountRef.current) {
        showToast("Пополнение зачислено");
        refresh();
      }
      pendingCountRef.current = d.pending.length;
    }, 8000);
    return () => window.clearInterval(t);
  }, []);

  const grams = parseFloat(amount.replace(",", ".")) || 0;
  const rate = info?.rate ?? 0;
  const rubles = Math.round(grams * rate);

  const create = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const res = await api.depositCreate(grams);
      if (!res.ok) {
        showToast(DEP_ERRORS[res.error ?? ""] ?? "Ошибка создания заявки");
        return;
      }
      setCreated({ id: res.id!, amount_gram: res.amount_gram!, rub: res.rub!, address: res.address! });
      pendingCountRef.current += 1;
      await load();
    } finally {
      setBusy(false);
    }
  };

  const copy = async () => {
    if (!created) return;
    try {
      await navigator.clipboard.writeText(created.address);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = created.address;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  };

  return (
    <Sheet title="Пополнение" onClose={onClose}>
      {!created ? (
        <>
          <div className="dep-field">
            <input
              inputMode="decimal"
              value={amount}
              onChange={(e) => setAmount(e.target.value.replace(/[^0-9.,]/g, ""))}
              placeholder="Сумма"
            />
            <span className="unit">GRAM</span>
          </div>
          <div className="dep-chips">
            {[1, 5, 10, 25].map((v) => (
              <button key={v} className="chip-btn" onClick={() => setAmount(String(v))}>
                {v}
              </button>
            ))}
          </div>
          <button className="btn-main" disabled={busy || grams < 1} onClick={create}>
            Создать заявку{rubles > 0 ? ` · ≈ ${rub(rubles)} ₽` : ""}
          </button>
          <p className="dep-note">
            Курс: <b>1 GRAM = {rub(rate)} ₽</b>. Переведи GRAM на адрес кассира из заявки — баланс пополнится
            автоматически (комиссия 2%).
          </p>
          {info && info.pending.length > 0 && (
            <div className="dep-pending">
              {info.pending.map((p) => (
                <div className="p-row" key={p.id}>
                  <span>Заявка #{p.id}</span>
                  <b>
                    {p.amount_gram} GRAM ≈ {rub(p.rub)} ₽
                  </b>
                </div>
              ))}
            </div>
          )}
        </>
      ) : (
        <>
          <div className="dep-card">
            <div className="lbl">Адрес кассира · заявка #{created.id}</div>
            <div className="addr">
              <code>{created.address}</code>
              <button onClick={copy}>{copied ? "Готово" : "Копировать"}</button>
            </div>
          </div>
          <p className="dep-note">
            Отправь ровно <b>{created.amount_gram} GRAM</b> (≈ {rub(created.rub)} ₽) на этот адрес. Зачисление
            придёт автоматически после подтверждения сети.
          </p>
          <div style={{ height: 12 }} />
          <button className="btn-ghost" style={{ width: "100%" }} onClick={() => setCreated(null)}>
            Новая заявка
          </button>
        </>
      )}
    </Sheet>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const { screen, go, balance, blocked } = useCasino();
  const [depositOpen, setDepositOpen] = useState(false);
  const active = tabOf(screen);
  const isSub = screen.id === "caseopen" || screen.id === "upgrade" || screen.id === "admin";

  return (
    <div className="phone">
      <div className="p-head">
        {isSub ? (
          <button className="back-btn" onClick={() => go(screen.id === "caseopen" ? { id: "cases" } : { id: "profile" })}>
            <span className="arr">←</span>
            Назад
          </button>
        ) : (
          <div className="brand">
            Ocean <i>Casino</i>
          </div>
        )}
        <div className="balance">
          <span className="coin" />
          {rub(balance)}
          <button onClick={() => setDepositOpen(true)} aria-label="Пополнить">+</button>
        </div>
      </div>
      {blocked && (
        <p style={{ padding: "0 20px 8px", color: "var(--red)", fontSize: 13, fontWeight: 700 }}>
          Аккаунт заблокирован — доступны только просмотр и вывод.
        </p>
      )}
      <div className="p-body">{children}</div>
      <nav className="dock">
        {TABS.map((t) => (
          <button key={t.tab} className={active === t.tab ? "on" : ""} onClick={() => go({ id: t.tab } as never)}>
            <span className="ic">{t.ic}</span>
            {t.label}
          </button>
        ))}
      </nav>
      {depositOpen && <DepositSheet onClose={() => setDepositOpen(false)} />}
    </div>
  );
}
