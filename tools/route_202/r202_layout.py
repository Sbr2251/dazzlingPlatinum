"""Route 202 v3 layout: single source of truth for heights, permissions, grass and trail (LOCAL tiles; world = +160,+800)."""
from collections import deque
W,G,B,L,S,R,T,M='.','"','#','v','S','~','T','='
STAIRS_W=(3,5,17,18)      # x0,x1,z0,z1: h1 at z=17.0 -> h0 at z=19.0
STAIRS_E=(27,29,10,11)    # h2 at z=10.0 -> h1 at z=12.0
BRIDGE=(13,15,9,13)       # deck rows 9..13, crown rows 10.5-12
RAMP=(10,17,3,6)          # h1 at z=7.0 -> h0 at z=3.0
WATER={(x,z) for x in range(2,13) for z in(10,11)}|{(x,12) for x in range(6,13)}|{(x,z) for x in range(13,21) for z in(10,11,12)}
SPRING={(x,z) for x in(18,19,20) for z in(8,9)}   # terrace pool, water at h1.85, falls over x=18..19 at z=10
def height(x,z):
    """height at a point (tile fractions allowed); cliff bands belong to the lower level"""
    xi,zi=int(x),int(z)
    if STAIRS_W[0]<=xi<=STAIRS_W[1] and 17<=z<19: return (19-z)/2
    if STAIRS_E[0]<=xi<=STAIRS_E[1] and 10<=z<12: return 1+(12-z)/2
    if xi<=7:
        if z>=18: return 0.
    else:
        lip=23 if xi<=12 else 24 if xi<=20 else 23 if xi<=24 else 22
        if z>=lip: return 0.
    if 10<=xi<=17 and z<7: return max(0.,(z-3)/4)
    if z<10 and xi>=18:
        if xi<=19 and z<4: return 0.
        return 2. if z>=2 else 1.
    if z<2: return 0.
    return 1.
def surface(x,z):
    'height() with the crest ramp continuous at its ends, and level ground beyond the chunk'
    if z<=3 or z>=32: return 0.
    if 9.5<=x<=18 and z<7: return (z-3)/4
    return height(x,z)
def perms():
    P={}
    for z in range(32):
        for x in range(32): P[x,z]=W
    def f(x0,x1,z0,z1,v):
        for z in range(z0,z1+1):
            for x in range(x0,x1+1): P[x,z]=v
    f(0,1,0,31,B); f(30,31,0,31,B); f(0,9,0,3,B); f(18,31,0,3,B); f(0,19,30,31,B)
    f(9,9,4,6,B)                      # wedge bank beside the ramp
    f(18,18,4,9,B); f(17,17,4,6,B)    # terrace west cliff foot / rim
    for t in SPRING: P[t]=B
    P[21,9]=B                         # rock beside the falls
    f(19,20,5,6,B)                    # the leaning blossom at the spring; z=7 stays open as the lookout
    P[9,8]=P[10,8]=B                  # the brook-side blossom
    P[17,9]=B                         # west stone cheek of the falls
    for t in((2,17),(6,17),(26,11)): P[t]=B   # stair cheeks: no sideways entry
    for t in WATER: P[t]=R
    f(17,20,13,16,B); f(17,19,17,18,B) # low rockery
    f(0,2,18,18,B); f(6,7,18,24,B)    # west cliff + trees
    f(13,20,23,24,B)                  # tree-crowned promontory
    f(8,12,23,23,L); f(21,24,23,23,L); f(25,29,22,22,L); f(22,25,10,10,L); P[21,10]=P[26,10]=B
    f(30,31,10,21,B)
    f(*STAIRS_W,S); f(*STAIRS_E,S); f(13,15,9,13,M)
    for t in((12,9),(16,9),(12,13),(16,13)): P[t]=B   # bridge newels
    P[11,15]=P[12,15]=P[10,15]=B; P[16,18]=B
    g=set()
    def gr(z,*runs):
        for a,b in runs: g.update((x,z) for x in range(a,b+1))
    # entry band: 3 deep on the trail line, wider at the rims
    gr(25,(14,18));gr(26,(15,17));gr(27,(15,17));gr(28,(15,17));gr(29,(14,19))
    # west column; mandatory band z=21..23
    gr(19,(2,2));gr(20,(2,2));gr(21,(2,5));gr(22,(2,5));gr(23,(2,5));gr(24,(2,2));gr(25,(2,2));gr(26,(2,2));gr(27,(2,2));gr(28,(2,3));gr(29,(2,8))
    # NW meadow (h1)
    gr(4,(2,7));gr(5,(2,7));gr(6,(3,8));gr(7,(2,8));gr(8,(2,7));gr(9,(2,5))
    # terrace (h2)
    gr(4,(22,25));gr(5,(21,26));gr(6,(21,26));gr(7,(22,25))
    # east meadow (h1)
    gr(11,(23,25));gr(12,(22,26));gr(13,(21,26),(29,29));gr(14,(21,25),(28,29));gr(15,(21,24),(27,29));gr(16,(21,25),(27,29));gr(17,(22,29));gr(18,(22,29));gr(19,(23,29));gr(20,(24,29));gr(21,(25,29))
    for t in g:
        assert P[t]==W,(t,P[t]); P[t]=G
    for z in range(25,30):
        assert P[20,z]==W; P[20,z]=T
    return P
EV={'Tristan':(6,13),'Natalie':(21,18),'Logan':(12,8),'Alice':(10,27),'SignSandgem':(25,25),'SignJubilife':(16,2),'SignTips':(16,15),'Potion':(2,6),'OldMan':(10,20),'Father':(17,8)}
def bfs(P,start,block=()):
    seen={start};q=deque(seen)
    while q:
        x,z=q.popleft()
        for dx,dz in((1,0),(-1,0),(0,1),(0,-1)):
            n=(x+dx,z+dz)
            if n not in P or n in block: continue
            if P[n]==L:
                if dz!=1: continue
                n=(n[0],n[1]+1)
            elif P[n] in(B,R): continue
            elif abs(height(x+.5,z+.5)-height(n[0]+.5,n[1]+.5))>0.5+1e-6: print('STEP',(x,z),n)
            if n not in seen: seen.add(n);q.append(n)
    return seen
if __name__=='__main__':
    P=perms(); inv={v:k[0] for k,v in EV.items()}
    print('     '+''.join(str(i//10) for i in range(32))); print('     '+''.join(str(i%10) for i in range(32)))
    for z in range(32): print('%3d  '%z+''.join(inv.get((x,z),P[x,z]) for x in range(32))+'   h '+''.join('%d'%round(2*height(x+.5,z+.5)) for x in range(32)))
    a=bfs(P,(24,31)); g={t for t in P if P[t]==G}; trig={t for t in P if P[t]==T}
    print('grass',len(g),'reach',len(a),'north',(14,0) in a,'no-grass north',(14,0) in bfs(P,(24,31),g),'no-trigger north',(14,0) in bfs(P,(24,31),trig),'terrace',(24,8) in a)
    print('unreached walkable',[t for t in P if P[t] in(W,G,S,M) and t not in a][:20]); print({k:(P[v],v in a) for k,v in EV.items()})
    occ={v for k,v in EV.items() if k!='Alice'}; sg=lambda c,n:{(c[0],c[1]+d) for d in range(1,n+1)}
    print('all reach w/ occupied',(14,0) in bfs(P,(24,31),occ),'| Tristan bypass',(14,0) in bfs(P,(24,31),occ|sg(EV['Tristan'],3)),'| Natalie bypass (want True)',(14,0) in bfs(P,(24,31),occ|sg(EV['Natalie'],2)),'| terrace',(20,7) in bfs(P,(24,31),occ))
