// Клиент к API казино (aiohttp server + casino_bot engine).

export type GiftMeta = {
  gift_id: string;
  emoji: string;
  price_rub: number;
  stars: number;
  has_img: number;
};

export type CaseInfo = { key: string; name: string; price: number; emoji: string; lo?: number; hi?: number };

export type DepositPending = { id: number; amount_gram: number; rub: number };
export type DepositInfo = { ok: boolean; rate: number; address: string; pending: DepositPending[] };
export type DepositCreate = {
  ok: boolean;
  error?: string;
  id?: number;
  amount_gram?: number;
  rub?: number;
  address?: string;
};

export type InventoryItem = { gift_id: string; count: number } & Pick<GiftMeta, "emoji" | "price_rub" | "has_img">;

export type PlayerState = {
  balance: number;
  blocked: boolean;
  games_played: number;
  games_won: number;
  rate: number;
  cur: string;
  inventory: InventoryItem[];
  cases: CaseInfo[];
  uid?: number;
  is_admin?: boolean;
};

// ── админка ──
export type AdminUser = {
  user_id: number;
  nick: string;
  name: string;
  balance: number;
  blocked: number;
  games_played: number;
  games_won: number;
  freeze_dep: number;
  freeze_wd: number;
  win_chance: number;
};

export type AdminUserDetail = AdminUser & { earned_total: number; lost_total: number };
export type AdminUserInv = { gift_id: string; count: number };

export type AdminNft = GiftMeta & { in_inventories: number; in_orders: number };

export type AdminWithdrawal = {
  id: number;
  user_id: number;
  gift_id: string;
  price_rub: number;
  status: string;
  created: number;
  sent: number;
};

export type AdminStats = {
  ok: boolean;
  users: number;
  balance_sum: number;
  gram: number;
  gram_rub: number;
  games: { game: string; n: number; wins: number; losses: number; turnover: number; payouts: number }[];
  gifts: { gift_id: string; emoji: string; count: number }[];
};

export type AdminSettings = {
  crash_step: string;
  scratch_price: string;
  gram_rub: string;
  deposit_fee: string;
};

export type SlotSymbol = GiftMeta & { kind: "reg" | "wild" | "scatter" | "bonus"; pay3: number; pay4: number; pay5: number };
export type SlotsInfo = {
  ok: boolean;
  minbet: number;
  maxbet: number;
  games: Record<string, { name: string; reels: number; rows: number; buy: number; symbols: SlotSymbol[] }>;
};

export type SpinResult = {
  ok: boolean;
  game: string;
  bet: number;
  grid: string[][]; // grid[reel][row]
  lines: unknown[];
  win: number;
  bonus?: { total: number; [k: string]: unknown } | null;
  total_win: number;
  balance: number;
  error?: string;
};

export type UpgradeTarget = GiftMeta;

export type UpgradeBegin = {
  ok?: boolean;
  error?: string;
  round_id?: number;
  hash?: string;
  chance?: number;
  stake?: GiftMeta;
  target?: GiftMeta;
};

export type UpgradeResult = {
  ok?: boolean;
  error?: string;
  round_id?: number;
  win?: boolean;
  chance?: number;
  roll?: number;
  seed?: string;
  hash?: string;
  stake?: GiftMeta;
  gift?: GiftMeta | null;
};

export type ScratchResult = {
  ok: boolean;
  error?: string;
  price?: number;
  tier?: "common" | "rare" | "super" | null;
  gift?: GiftMeta | null;
  seed?: string;
  hash?: string;
} & Partial<PlayerState>;

export type CaseResult = { ok: boolean; error?: string; gift?: GiftMeta } & Partial<PlayerState>;
export type SellResult = { ok: boolean; error?: string; price?: number } & Partial<PlayerState>;
export type GenericResult = { ok: boolean; error?: string; price?: number; hash?: string } & Partial<PlayerState>;

export type CrashState =
  | ({ ok: true; status: "alive"; mult: number } & Partial<PlayerState>)
  | ({ ok: true; status: "crashed"; crash_at: number; hash: string } & Partial<PlayerState>)
  | { ok: false; error: string };

let token = "";

export function setToken(t: string) {
  token = t;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = { "X-Token": token };
  if (init?.body) headers["Content-Type"] = "application/json";
  const res = await fetch(path, { ...init, headers: { ...headers, ...(init?.headers as object) } });
  return (await res.json()) as T;
}

export const api = {
  auth: (t: string) => fetch(`/api/auth?t=${encodeURIComponent(t)}`).then((r) => r.json()) as Promise<
    { ok: boolean; uid?: number; token?: string; blocked?: boolean; error?: string }
  >,
  state: () => req<{ ok: boolean; error?: string } & PlayerState>("/api/state"),
  catalog: () => req<{ ok: boolean; rate: number; gifts: GiftMeta[] }>("/api/catalog"),
  recent: () => req<{ ok: boolean; wins: { name: string; game: string; bet: number; win: number }[] }>("/api/recent"),
  openCase: (caseKey: string) =>
    req<CaseResult>("/api/case", { method: "POST", body: JSON.stringify({ case: caseKey }) }),
  slotsInfo: () => req<SlotsInfo>("/api/slots2/info"),
  slots2: (game: string, bet: number, buy = false) =>
    req<SpinResult>("/api/slots2", { method: "POST", body: JSON.stringify({ game, bet, buy }) }),
  upgradeTargets: (giftId: string) =>
    req<{ ok: boolean; targets: UpgradeTarget[] }>(`/api/upgrade/targets?gift_id=${encodeURIComponent(giftId)}`),
  upgradeBegin: (giftId: string, targetId: string, clientSeed: string) =>
    req<UpgradeBegin>("/api/upgrade/begin", {
      method: "POST",
      body: JSON.stringify({ gift_id: giftId, target_id: targetId, client_seed: clientSeed }),
    }),
  upgradeFinish: (roundId: number) =>
    req<UpgradeResult>("/api/upgrade/finish", { method: "POST", body: JSON.stringify({ round_id: roundId }) }),
  upgradePending: () =>
    req<{ ok: boolean; pending: null | { round_id: number; hash: string; chance: number; stake: GiftMeta; target: GiftMeta } }>(
      "/api/upgrade/pending",
    ),
  sell: (giftId: string) => req<SellResult>("/api/sell", { method: "POST", body: JSON.stringify({ gift_id: giftId }) }),
  withdraw: (giftId: string) =>
    req<GenericResult>("/api/withdraw", { method: "POST", body: JSON.stringify({ gift_id: giftId }) }),
  crashBet: (bet: number) =>
    req<GenericResult & { hash?: string }>("/api/crash/bet", { method: "POST", body: JSON.stringify({ bet }) }),
  crashState: () => req<CrashState>("/api/crash/state"),
  crashCashout: () =>
    req<GenericResult & { mult?: number; win?: number }>("/api/crash/cashout", { method: "POST", body: "{}" }),
  scratch: () => req<ScratchResult>("/api/scratch", { method: "POST", body: "{}" }),
  depositInfo: () => req<DepositInfo>("/api/deposit/info"),
  depositCreate: (amountGram: number) =>
    req<DepositCreate>("/api/deposit/create", { method: "POST", body: JSON.stringify({ amount_gram: amountGram }) }),
};

export const adminApi = {
  users: (q: string) => req<{ ok: boolean; users: AdminUser[] }>(`/api/admin/users?q=${encodeURIComponent(q)}`),
  userGet: (uid: number) =>
    req<{ ok: boolean; user: AdminUserDetail; inventory: AdminUserInv[] }>(`/api/admin/user?uid=${uid}`),
  userSave: (data: {
    uid: number;
    balance?: number;
    blocked?: boolean;
    freeze_dep?: boolean;
    freeze_wd?: boolean;
    win_chance?: number;
    nick?: string;
  }) => req<{ ok: boolean; error?: string }>("/api/admin/user", { method: "POST", body: JSON.stringify(data) }),
  message: (uid: number, text: string) =>
    req<{ ok: boolean; error?: string }>("/api/admin/message", { method: "POST", body: JSON.stringify({ uid, text }) }),
  nft: () => req<{ ok: boolean; items: AdminNft[] }>("/api/admin/nft"),
  nftSave: (giftId: string, priceRub: number) =>
    req<{ ok: boolean; error?: string }>("/api/admin/nft", {
      method: "POST",
      body: JSON.stringify({ gift_id: giftId, price_rub: priceRub }),
    }),
  withdrawals: () => req<{ ok: boolean; orders: AdminWithdrawal[] }>("/api/admin/withdrawals"),
  withdrawalAction: (id: number, action: "approve" | "decline" | "retry") =>
    req<{ ok: boolean; error?: string }>("/api/admin/withdrawals", {
      method: "POST",
      body: JSON.stringify({ id, action }),
    }),
  stats: () => req<AdminStats>("/api/admin/stats"),
  settings: () => req<{ ok: boolean; settings: AdminSettings }>("/api/admin/settings"),
  settingsSave: (data: { crash_step?: number; scratch_price?: number; deposit_fee?: number }) =>
    req<{ ok: boolean; error?: string }>("/api/admin/settings", { method: "POST", body: JSON.stringify(data) }),
};

export function rub(value: number) {
  return Math.round(value).toLocaleString("ru-RU");
}

export function multLabel(value: number) {
  const digits = value >= 10 ? 1 : 2;
  return value.toFixed(digits).replace(".", ",");
}

export function giftSrc(g: Pick<GiftMeta, "gift_id" | "has_img">) {
  return g.has_img ? `/gifts/${g.gift_id}.png` : "";
}

export function giftLabel(g: Pick<GiftMeta, "gift_id" | "emoji"> & { stars?: number }) {
  if (g.stars && g.stars > 0) return `Подарок ${g.stars}⭐`;
  return g.emoji || g.gift_id;
}
