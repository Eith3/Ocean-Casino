import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, setToken, type GiftMeta, type PlayerState } from "@/api";

export type Screen =
  | { id: "lobby" }
  | { id: "cases" }
  | { id: "caseopen"; caseId: string }
  | { id: "slots" }
  | { id: "crash" }
  | { id: "scratch" }
  | { id: "profile" }
  | { id: "admin" }
  | { id: "upgrade"; targetId?: string };

export type Tab = "lobby" | "cases" | "slots" | "crash" | "scratch" | "profile";

export function tabOf(screen: Screen): Tab {
  switch (screen.id) {
    case "caseopen":
      return "cases";
    case "upgrade":
    case "admin":
      return "profile";
    default:
      return screen.id;
  }
}

type Status = "loading" | "ready" | "auth_error";

type CasinoValue = {
  status: Status;
  isAdmin: boolean;
  blocked: boolean;
  balance: number;
  cur: string;
  gamesPlayed: number;
  gamesWon: number;
  inventory: PlayerState["inventory"];
  cases: PlayerState["cases"];
  catalog: GiftMeta[];
  screen: Screen;
  toast: string | null;
  depositOpen: boolean;
  setDeposit: (open: boolean) => void;
  go: (screen: Screen) => void;
  showToast: (text: string) => void;
  refresh: () => Promise<void>;
  applyState: (partial: Partial<PlayerState>) => void;
};

const CasinoContext = createContext<CasinoValue | null>(null);

export function CasinoProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [isAdmin, setIsAdmin] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const [balance, setBalance] = useState(0);
  const [cur, setCur] = useState("₽");
  const [gamesPlayed, setGamesPlayed] = useState(0);
  const [gamesWon, setGamesWon] = useState(0);
  const [inventory, setInventory] = useState<PlayerState["inventory"]>([]);
  const [cases, setCases] = useState<PlayerState["cases"]>([]);
  const [catalog, setCatalog] = useState<GiftMeta[]>([]);
  const [screen, setScreen] = useState<Screen>({ id: "lobby" });
  const [toast, setToast] = useState<string | null>(null);
  const [depositOpen, setDeposit] = useState(false);
  const toastTimer = useRef(0);

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(null), 2600);
  }, []);

  const applyState = useCallback((partial: Partial<PlayerState>) => {
    if (typeof partial.balance === "number") setBalance(partial.balance);
    if (partial.inventory) setInventory(partial.inventory);
    if (partial.cases) setCases(partial.cases);
    if (typeof partial.blocked === "boolean") setBlocked(partial.blocked);
    if (partial.cur) setCur(partial.cur);
    if (typeof partial.games_played === "number") setGamesPlayed(partial.games_played);
    if (typeof partial.games_won === "number") setGamesWon(partial.games_won);
    if (typeof partial.is_admin === "boolean") setIsAdmin(partial.is_admin);
  }, []);

  const refresh = useCallback(async () => {
    const st = await api.state();
    if (st.ok) applyState(st);
  }, [applyState]);

  useEffect(() => {
    (async () => {
      const params = new URLSearchParams(window.location.search);
      const t = params.get("t") ?? "";
      if (!t) {
        setStatus("auth_error");
        return;
      }
      const auth = await api.auth(t);
      if (!auth.ok || !auth.token) {
        setStatus("auth_error");
        return;
      }
      setToken(auth.token);
      setBlocked(Boolean(auth.blocked));
      const [st, cat] = await Promise.all([api.state(), api.catalog()]);
      if (st.ok) {
        applyState(st);
        setStatus("ready");
      } else {
        setStatus("auth_error");
        return;
      }
      if (cat.ok) setCatalog(cat.gifts);
    })().catch(() => setStatus("auth_error"));
  }, [applyState]);

  const value = useMemo<CasinoValue>(
    () => ({
      status,
      isAdmin,
      blocked,
      balance,
      cur,
      gamesPlayed,
      gamesWon,
      inventory,
      cases,
      catalog,
      screen,
      toast,
      depositOpen,
      setDeposit,
      go: setScreen,
      showToast,
      refresh,
      applyState,
    }),
    [status, isAdmin, blocked, balance, cur, gamesPlayed, gamesWon, inventory, cases, catalog, screen, toast, depositOpen, showToast, refresh, applyState],
  );

  return <CasinoContext.Provider value={value}>{children}</CasinoContext.Provider>;
}

export function useCasino() {
  const value = useContext(CasinoContext);
  if (!value) throw new Error("Casino missing");
  return value;
}
