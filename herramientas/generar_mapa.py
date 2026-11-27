import xml.etree.ElementTree as ET, math, json, random, heapq, sys
random.seed(7)
SRC = sys.argv[1]; OUT = sys.argv[2]
r = ET.parse(SRC).getroot()
lat0, lon0 = 17.60773, -93.19306
kx = 111320 * math.cos(math.radians(lat0)); kz = 110574
def P(lat, lon): return ((lon - lon0) * kx, -(lat - lat0) * kz)
NODES = {n.get('id'): P(float(n.get('lat')), float(n.get('lon'))) for n in r.findall('node')}
def tags(e): return {x.get('k'): x.get('v') for x in e.findall('tag')}
XMIN, XMAX, ZMIN, ZMAX = -1150, 1250, -950, 1150
def inb(p, m=0): return XMIN - m < p[0] < XMAX + m and ZMIN - m < p[1] < ZMAX + m

WIDTH = {'secondary': 9, 'secondary_link': 7, 'tertiary': 8, 'unclassified': 7, 'residential': 6,
         'service': 4, 'track': 3.5, 'footway': 2.5, 'path': 2}
CODE = {'secondary': 's', 'secondary_link': 's', 'tertiary': 's', 'unclassified': 'u', 'residential': 'r',
        'service': 'v', 'track': 'k', 'footway': 'f', 'path': 'f'}
ways = []
for w in r.findall('way'):
    ids = [n.get('ref') for n in w.findall('nd') if n.get('ref') in NODES]
    ways.append((tags(w), ids))

def poly_of(pred):
    return [[NODES[i] for i in ids] for t, ids in ways if pred(t)]

def pip(pt, poly):
    x, z = pt; ins = False
    for i in range(len(poly)):
        x1, z1 = poly[i]; x2, z2 = poly[i - 1]
        if (z1 > z) != (z2 > z) and x < (x2 - x1) * (z - z1) / (z2 - z1) + x1: ins = not ins
    return ins

def segdist(p, a, b):
    ax, az = a; bx, bz = b; px, pz = p
    dx, dz = bx - ax, bz - az; L = dx * dx + dz * dz
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (pz - az) * dz) / L))
    return math.hypot(px - ax - t * dx, pz - az - t * dz)

def simplify(pts, eps=0.8):
    if len(pts) < 3: return pts
    dmax, idx = 0, 0
    for i in range(1, len(pts) - 1):
        d = segdist(pts[i], pts[0], pts[-1])
        if d > dmax: dmax, idx = d, i
    if dmax > eps:
        return simplify(pts[:idx + 1], eps)[:-1] + simplify(pts[idx:], eps)
    return [pts[0], pts[-1]]

# ---- roads
names = []; roads = []; segs = []
GRID = 25; segGrid = {}
def gkey(x, z, g=GRID): return (int(math.floor(x / g)), int(math.floor(z / g)))
adj = {}
for t, ids in ways:
    hw = t.get('highway')
    if hw not in WIDTH: continue
    pts = [NODES[i] for i in ids]
    if not any(inb(p) for p in pts): continue
    # graph
    for a, b in zip(ids, ids[1:]):
        d = math.dist(NODES[a], NODES[b])
        adj.setdefault(a, []).append((b, d)); adj.setdefault(b, []).append((a, d))
    sp = simplify(pts)
    nm = t.get('name')
    ni = -1
    if nm:
        if nm not in names: names.append(nm)
        ni = names.index(nm)
    w = WIDTH[hw]
    roads.append({'t': CODE[hw], 'n': ni, 'p': [round(v, 1) for p in sp for v in p]})
    for a, b in zip(sp, sp[1:]):
        s = (a, b, w, CODE[hw]); segs.append(s)
        L = math.dist(a, b); n = max(1, int(L / 5))
        keys = set()
        for i in range(n + 1):
            x = a[0] + (b[0] - a[0]) * i / n; z = a[1] + (b[1] - a[1]) * i / n
            k = gkey(x, z)
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1): keys.add((k[0] + dx, k[1] + dz))
        for k in keys: segGrid.setdefault(k, []).append(s)

def near_road(p, extra):
    for a, b, w, c in segGrid.get(gkey(*p), []):
        if segdist(p, a, b) < w / 2 + extra: return True
    return False
def road_dist(p):
    best = 1e9
    for a, b, w, c in segGrid.get(gkey(*p), []):
        best = min(best, segdist(p, a, b) - w / 2)
    return best

rails = [[round(v, 1) for p in simplify(pl) for v in p] for pl in poly_of(lambda t: 'railway' in t)]
railpl = poly_of(lambda t: 'railway' in t)
town = poly_of(lambda t: t.get('landuse') == 'residential')
park = poly_of(lambda t: t.get('leisure') == 'park')
cem = poly_of(lambda t: t.get('landuse') == 'cemetery')
townhall = poly_of(lambda t: t.get('amenity') == 'townhall')
station = poly_of(lambda t: t.get('building') == 'station')
def near_rail(p, d):
    for pl in railpl:
        for a, b in zip(pl, pl[1:]):
            if abs(a[0] - p[0]) < 300 and abs(a[1] - p[1]) < 300 and segdist(p, a, b) < d: return True
    return False
def in_any(p, polys): return any(pip(p, pl) for pl in polys)
def cent(pl): return (sum(p[0] for p in pl) / len(pl), sum(p[1] for p in pl) / len(pl))

# ---- ranch site
best = None
for gx in range(-1000, 1150, 25):
    for gz in range(-850, 1050, 25):
        p = (gx, gz); d0 = math.hypot(gx - 100, gz - 250)
        if not (650 < d0 < 950): continue
        if in_any(p, town) or near_rail(p, 90): continue
        rd = 1e9
        for a, b, w, c in segs:
            if abs(a[0] - gx) < 400 and abs(a[1] - gz) < 400: rd = min(rd, segdist(p, a, b))
        if 70 < rd < 140:
            score = rd + abs(d0 - 750) * 0.1
            if best is None or score < best[0]: best = (score, p)
ranch = best[1]
# nearest road point for dirt lane
bp, bd = None, 1e9
for a, b, w, c in segs:
    if c not in 'surk': continue
    ax, az = a; bx, bz = b; dx, dz = bx - ax, bz - az; L = dx * dx + dz * dz
    t = 0 if L == 0 else max(0, min(1, ((ranch[0] - ax) * dx + (ranch[1] - az) * dz) / L))
    q = (ax + t * dx, az + t * dz); d = math.dist(q, ranch)
    if d < bd: bd, bp = d, q
lane = [round(bp[0], 1), round(bp[1], 1), ranch[0] - 26, ranch[1]]
def near_seg_point(p, codes):
    bp, bd = None, 1e9
    for a, b, w, c in segs:
        if c not in codes: continue
        if abs(a[0] - p[0]) > 500 and abs(b[0] - p[0]) > 500: continue
        ax, az = a; bx, bz = b; dx, dz = bx - ax, bz - az; L = dx * dx + dz * dz
        t = 0 if L == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - az) * dz) / L))
        q = (ax + t * dx, az + t * dz); d = math.dist(q, p)
        if d < bd: bd, bp = d, q
    return bp, bd
# extra ranches along dirt tracks / rural roads outside town
extras = []
cands = []
for gx in range(-1050, 1150, 30):
    for gz in range(-880, 1080, 30):
        p = (gx, gz)
        if in_any(p, town) or near_rail(p, 70): continue
        if math.dist(p, ranch) < 280: continue
        q, d = near_seg_point(p, 'kuvs')
        if q is None or not (45 < d < 95): continue
        d0 = math.hypot(gx - 100, gz - 250)
        if not (450 < d0 < 1150): continue
        cands.append((d + random.random() * 30, p, q))
cands.sort()
for d, p, q in cands:
    if len(extras) >= 4: break
    if all(math.dist(p, e['c']) > 320 for e in extras):
        extras.append({'c': p, 'lane': [round(q[0], 1), round(q[1], 1), p[0], p[1]]})
GJ = (454, 315)  # Calle Montebello meets the boulevard (Colonia Nuevo Progreso)
bseg = None
for a, b, w, c in segs:
    if c == 's' and segdist(GJ, a, b) < 2 and math.dist(b, GJ) > 50: bseg = (a, b) if math.dist(a, GJ) < math.dist(b, GJ) else (b, a)
ux, uz = (bseg[1][0] - bseg[0][0]), (bseg[1][1] - bseg[0][1]); ul = math.hypot(ux, uz); ux, uz = ux / ul, uz / ul
nx, nz = -uz, ux
if nz < 0: nx, nz = -nx, -nz   # south side (towards Nuevo Progreso)
gan = None
for sdist in list(range(20, 170, 3)) + list(range(-20, -170, -3)):
    fx, fz = GJ[0] + ux * sdist, GJ[1] + uz * sdist
    cx, cz = fx + nx * 30, fz + nz * 30
    ok = not near_rail((cx, cz), 40)
    lx = -27
    while ok and lx <= 27:
        lz = -19
        while lz <= 19:
            px, pz = cx + ux * lx + nx * lz, cz + uz * lx + nz * lz
            if near_road((px, pz), 1.0): ok = False; break
            lz += 4.75
        lx += 6.75
    if ok:
        gan = {'c': [round(cx, 1), round(cz, 1)], 'front': [round(fx + nx * 4, 1), round(fz + nz * 4, 1)], 'th': round(math.atan2(nx, nz), 4), 'u': [round(ux, 4), round(uz, 4)]}; break
print('ganadera', gan)
zones = [(ranch[0] + 10, ranch[1], 95, 85), (gan['c'][0], gan['c'][1], 32, 32)] + [(e['c'][0], e['c'][1], 60, 55) for e in extras]
def in_ranch(p, m=0): return any(abs(p[0] - zx) < hx + m and abs(p[1] - zz) < hz + m for zx, zz, hx, hz in zones)

# ---- houses
occ = set(); OC = 2.0
def cells(cx, cz, w, d, rot):
    c, s = math.cos(rot), math.sin(rot); out = []
    R = math.hypot(w, d) / 2
    for ix in range(int((cx - R) // OC), int((cx + R) // OC) + 1):
        for iz in range(int((cz - R) // OC), int((cz + R) // OC) + 1):
            px, pz = ix * OC + OC / 2 - cx, iz * OC + OC / 2 - cz
            lx = px * c - pz * s; lz = px * s + pz * c
            if abs(lx) < w / 2 + 0.6 and abs(lz) < d / 2 + 0.6: out.append((ix, iz))
    return out
houses = []; trees = []
specials = park + townhall + station + cem
for road in roads:
    if road['t'] not in 'sur': continue
    pts = list(zip(road['p'][0::2], road['p'][1::2]))
    w = {'s': 9, 'u': 7, 'r': 6}[road['t']]
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        if L < 12: continue
        ux, uz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        nx, nz = -uz, ux
        s = 6.0
        while s < L - 6:
            hw_ = random.uniform(7.5, 10.5); hd = random.uniform(8, 11)
            for side in (-1, 1):
                off = w / 2 + 1.6 + hd / 2
                cx = a[0] + ux * s + nx * off * side; cz = a[1] + uz * s + nz * off * side
                p = (cx, cz)
                if not inb(p, -20): continue
                intown = in_any(p, town)
                if not intown and (road['t'] == 's' and random.random() > 0.08 or random.random() > 0.3): continue
                if in_any(p, specials) or near_rail(p, 12) or in_ranch(p, 20): continue
                # corners must stay off roads
                rot = math.atan2(-nx * side, -nz * side)  # front (+z local) faces road
                c, sn = math.cos(rot), math.sin(rot)
                ok = True
                for lx, lz in ((-hw_ / 2, -hd / 2), (hw_ / 2, -hd / 2), (-hw_ / 2, hd / 2), (hw_ / 2, hd / 2), (0, 0)):
                    qx = cx + lx * c + lz * sn; qz = cz - lx * sn + lz * c
                    if near_road((qx, qz), 0.9): ok = False; break
                if not ok: continue
                cl = cells(cx, cz, hw_, hd, rot)
                if any(k in occ for k in cl): continue
                if random.random() < 0.1:
                    trees.append((round(cx, 1), round(cz, 1), 1 if random.random() < .5 else 0)); occ.update(cl); continue
                occ.update(cl)
                tall = random.random() < 0.16
                h = 6.2 if tall else random.uniform(3.2, 4.4)
                roof = random.choices([0, 1, 2], [0.42, 0.42, 0.16])[0]
                houses += [round(cx, 1), round(cz, 1), round(rot, 3), round(hw_, 1), round(hd, 1), round(h, 1), random.randrange(10), roof]
            s += random.uniform(10.5, 13)

# backyard & countryside trees
for i in range(9000):
    p = (random.uniform(XMIN, XMAX), random.uniform(ZMIN, ZMAX))
    intown = in_any(p, town)
    if intown and random.random() > 0.5: continue
    if not intown and random.random() > 0.35: continue
    if near_road(p, 3) or near_rail(p, 6) or in_any(p, specials) or in_ranch(p, -10): continue
    k = (int(p[0] // OC), int(p[1] // OC))
    if any((k[0] + dx, k[1] + dz) in occ for dx in (-1, 0, 1) for dz in (-1, 0, 1)): continue
    occ.add(k)
    trees.append((round(p[0], 1), round(p[1], 1), 1 if (intown and random.random() < .55) or random.random() < .25 else 0))
if len(trees) > 2600: random.shuffle(trees); trees = trees[:2600]

# lost calves in the monte: open land away from town and roads
calves = []
for i in range(4000):
    if len(calves) >= 8: break
    p = (random.uniform(-950, 1100), random.uniform(-800, 1000))
    d0 = math.hypot(p[0] - 100, p[1] - 250)
    if not (380 < d0 < 950) or in_any(p, town) or near_rail(p, 30) or in_ranch(p, 30): continue
    q, d = near_seg_point(p, 'surkv')
    if q is None or not (40 < d < 180): continue
    k = (int(p[0] // OC), int(p[1] // OC))
    if any((k[0] + dx, k[1] + dz) in occ for dx in range(-3, 4) for dz in range(-3, 4)): continue
    if all(math.dist(p, c) > 220 for c in calves): calves.append(p)

# ---- race route via Dijkstra
def nearest_node(p):
    return min(adj.keys(), key=lambda i: math.dist(NODES[i], p))
def path(a, b):
    dist = {a: 0}; prev = {}; pq = [(0, a)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == b: break
        if d > dist[u]: continue
        for v, w in adj[u]:
            nd = d + w
            if nd < dist.get(v, 1e18): dist[v] = nd; prev[v] = u; heapq.heappush(pq, (nd, v))
    out = [b]
    while out[-1] != a: out.append(prev[out[-1]])
    return [NODES[i] for i in reversed(out)]
pc = cent(park[-1]) if park else (0, 0)
start = nearest_node(tuple(gan['front']))
wps = [start, nearest_node((pc[0] + 25, pc[1] + 40)), nearest_node((-200, 520)), nearest_node((150, 430)), start]
route = []
for a, b in zip(wps, wps[1:]):
    seg = path(a, b)
    route += seg if not route else seg[1:]
route = simplify(route, 0.6)
rlen = sum(math.dist(a, b) for a, b in zip(route, route[1:]))
cps = route
spawnRoad = NODES[start]
# labels for named roads: midpoint of longest polyline per name
lab = {}
for road in roads:
    if road['n'] < 0: continue
    pts = list(zip(road['p'][0::2], road['p'][1::2]))
    L = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    if L > lab.get(road['n'], (0,))[0]:
        acc = 0; mid = pts[0]
        for a, b in zip(pts, pts[1:]):
            d = math.dist(a, b)
            if acc + d >= L / 2: t = (L / 2 - acc) / d; mid = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t); break
            acc += d
        lab[road['n']] = (L, mid)
labels = [[n, round(m[0], 1), round(m[1], 1)] for n, (L, m) in lab.items() if L > 60]

R1 = lambda pls: [[round(v, 1) for p in pl for v in p] for pl in pls]
data = dict(names=names, roads=roads, rails=rails, houses=houses, trees=[v for t in trees for v in t],
            town=R1(town), park=R1(park), cem=R1(cem), townhall=R1(townhall), station=R1(station),
            ranch=list(ranch), lane=lane, route=[round(v, 1) for p in cps for v in p],
            spawn=[round(spawnRoad[0], 1), round(spawnRoad[1], 1)], parkc=[round(pc[0], 1), round(pc[1], 1)],
            labels=labels, bounds=[XMIN, XMAX, ZMIN, ZMAX],
            ranches=[{'c': list(e['c']), 'lane': e['lane']} for e in extras], ganadera=gan, calves=[[round(c[0], 1), round(c[1], 1)] for c in calves])
json.dump(data, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
print('roads', len(roads), 'houses', len(houses) // 8, 'trees', len(trees), 'route pts', len(cps), 'route len', round(rlen), 'ranch', ranch, 'lane', lane,
      'spawn', spawnRoad, 'parkc', pc, 'labels', len(labels), 'extras', [e['c'] for e in extras], 'calves', len(calves))
