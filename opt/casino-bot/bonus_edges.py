"""Estimated house advantage before observing the outcome of the wager."""

def weighted(values):
    return len(values)/sum(1/max(1,v) for v in values)


def case(pool, lo, hi, price, chance):
    coins = price*3//4
    values = [r['price_rub'] for r in pool if lo<=r['price_rub']<=hi]
    if not values:
        return 1-coins/price
    mean = weighted(values)
    if chance != 1:
        def alternate(v):
            choices = [x for x in values if (x<=max(lo,v//2) if chance<1 else x>=v)]
            return weighted(choices) if choices else v
        alt = sum(alternate(v)/max(1,v) for v in values)/sum(1/max(1,v) for v in values)
        mean += (alt-mean)*(1-min(chance,1/chance))
    return 1-(.35*coins+.65*mean)/price


def scratch(db, price, chance, value):
    """Модель скретча: все NFT, шанс ∝ price^-1.0023, суммарный вин-масс 0.785/chance."""
    K = 1.0023
    chance = max(0.1, chance)
    total = pay = 0.0
    for gid, p in db.execute("SELECT gift_id, COALESCE(NULLIF(manual_price,0), price_rub) FROM visible_gifts WHERE price_rub>0"):
        v = value(gid)
        w = max(1.0, float(p)) ** -K
        total += w
        if p:
            pay += w * v
    if not total:
        return 1.0
    win_mass = min(0.95, 1.0 - (1.0 - 0.785) / chance)
    ev = win_mass * pay / total
    return 1 - ev / price


def slots(game, buy):
    import spin_math
    return 1-(spin_math.PAID_RTP if buy else spin_math.NORMAL_RTP)[game]
