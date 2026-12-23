"""Normal spin outcomes. One independent uniform ticket per paid spin."""
import random
from bisect import bisect_right

# Cumulative limits in 1/10000. 40 feature rounds include the entire bonus.
LIMITS=(6000,8000,9000,9350,9740,9940,9960,10000)
AWARDS=(0,0.5,1,2,5,10,25,'feature')
PAYS=((.5,1,2),(.5,1,5),(1,2,10),(2,5,25),(5,10,25),(10,25,25),(25,25,25),(25,25,25))
# Redo has no fourth/fifth reel.
BUY={'rush':40,'redo':50}
PAID_RTP={'rush':.87,'redo':.875}
NORMAL_RTP={'rush':.8702,'redo':.89}

def ticket():
    return AWARDS[bisect_right(LIMITS,random.randrange(10000))]

def board(game,syms,bet,lines,evaluate,free,hold,buy=False):
    """Choose a paying pattern and fill unused cells. Validate all five lines.
    Conditional redraws change decoration only, never the ticket or its payout.
    """
    award='feature' if buy else ticket()
    regular=[s for s in syms['regular'] if s != syms.get('wild')]
    reels=len(lines[0])
    pool=regular+[syms['special']]
    hit=award not in (0,'feature')
    if hit:
        choices=[(symbol,n) for symbol,pays in zip(regular,PAYS)
                 for n,value in enumerate(pays[:reels-2],3) if value==award]
        symbol,n=random.choice(choices)
        pattern=random.choice(lines)
    for _ in range(128):
        cells=random.choices(pool,k=3*reels)
        if award=='feature':
            cells=random.choices(regular,k=3*reels)
            for i in random.sample(range(3*reels),3):
                cells[i]=syms['special']
        elif hit:
            for i in range(n):
                cells[3*i+pattern[i]]=symbol
            if n<reels and cells[3*n+pattern[n]]==symbol:
                continue
        if award!='feature' and cells.count(syms['special'])>=3:
            continue
        grid=[cells[i:i+3] for i in range(0,len(cells),3)]
        value,wins=evaluate(game,grid,syms,bet,base=True)
        if len(wins)==int(hit) and (not hit or value==award*bet):
            break
    else:
        raise ValueError('incompatible symbols')
    result=dict(ok=True,game=game,bet=bet,grid=grid,lines=wins,win=round(value))
    if award=='feature':
        if game=='rush':
            # 3 scatters pay 5x naturally, 1x on the dedicated feature purchase.
            result['win']=bet*(1 if buy else 5)
            result['bonus']=free(bet,syms,10)
            result['bonus']['sc']=3
        else:
            result['bonus']=hold(bet)
    if buy:
        result['buy']=BUY[game]
    result['total_win']=result['win']+result.get('bonus',{}).get('total',0)
    return result

def classic(bet):
    """Legacy three-reel game uses the same four outcome frequencies."""
    award=ticket()
    symbols=['🍋','🍒','🔔','⭐','💎','7️⃣']
    if award==0:
        return random.sample(symbols,3),0
    if award==.5:
        a,b=random.sample(symbols,2)
        return [a,a,b],round(bet*.5)
    value=40 if award=='feature' else award
    return [symbols[[1,2,5,10,25,40].index(value)]]*3,bet*value
