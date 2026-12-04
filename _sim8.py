def ray(p):
    cash = 8 + 22*p
    gold = 10 + 30*p
    bonds = 32 - 12*p
    eq = 50 - 38*p
    s = cash+gold+bonds+eq
    cash=round(cash/s*100); gold=round(gold/s*100); bonds=round(bonds/s*100)
    eq=100-cash-gold-bonds
    return cash,gold,bonds,eq

names=['NewOrder','Rise','Top','Decline','Bottom']
for p in [0,0.1,0.25,0.5,0.75,0.9,1.0]:
    c,g,b,e = ray(p)
    d={'cash':c,'gold':g,'bonds':b,'equities':e}
    largest=max(d,key=d.get)
    ph=names[min(4,int(p*5))]
    print(f"phase={p:.2f} [{ph:8}] cash={c:3} gold={g:3} bonds={b:3} eq={e:3} sum={c+g+b+e} LARGEST={largest}")
