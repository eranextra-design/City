#!/usr/bin/env python3
"""Turn the moving things in life/*.glb into one Roblox-friendly file, Life.glb, plus the
LocalScript that moves them around the city (CityLife.client.lua).

Roblox can only play a skeleton animation after it has been uploaded as an asset, which is a
lot of clicking per character. So instead the walk cycle of each character is baked here into a
few still poses (F1..F6); the script shows one pose at a time, like a flip book.
Cars and spaceships have no animation and get a single pose.

Usage: python3 -I build_life.py CITY_REPO_DIR OUT_DIR [STUDS_PER_UNIT]
"""
import json, math, os, struct, sys
import numpy as np

SRC, OUT = sys.argv[1], sys.argv[2]
SCALE = float(sys.argv[3]) if len(sys.argv) > 3 else 120.0
FRAMES = 6
HERE = os.path.dirname(os.path.abspath(__file__))

# Same list as index.html: [file, Hebrew name, size in city units, speed, extra]
WALKERS = [['c_ninja', "נינג'ה", .045, 2.2], ['c_mage', 'קוסם', .045, .75], ['c_witch', 'מכשפה', .045, .75], ['c_bear', 'דוב', .05, .75],
           ['c_yeti', 'יטי', .055, .75], ['c_orc', 'אורק', .05, .75], ['c_stone', 'איש האבן', .05, .75], ['c_fireman', 'איש האש', .045, .75],
           ['c_silver', 'הכסוף', .045, .75], ['c_firekid', 'ילד האש', .04, 2.2]]
ANIMALS = [['a_panther', 'פנתר', .075, .14], ['a_olef', 'זאב', .07, .13], ['a_pig', 'חזיר בר', .06, .08]]
CARS = [['car', 'מכונית מרוץ', .075, .3, 0], ['car1', 'מכונית ספורט', .075, .36, 0], ['car2', 'מכונית צבעונית', .075, .28, 0], ['car3', 'מכונית מרחפת', .08, .25, .02]]
FLYERS = [['plane', 'מטוס', .22, .55, .3], ['ship', 'ספינת כדורים', .22, .42, .25], ['speship', 'חללית ארוכה', .24, .62, .3], ['ship3d', 'חללית קרב', .2, .48, .25],
          ['a_eagle', 'נשר', .24, .3, .35], ['a_griffin', 'גריפין', .2, .26, .2], ['a_snik', 'דרקון', .3, .14, 0]]

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def load(path):
    b = open(path, 'rb').read()
    jl = struct.unpack('<I', b[12:16])[0]
    g = json.loads(b[20:20 + jl])
    bin_ = b[20 + jl + 8:]
    return g, bin_


def accessor(g, bin_, i):
    a = g['accessors'][i]
    v = g['bufferViews'][a['bufferView']]
    dt, n, cnt = np.dtype(CT[a['componentType']]), NC[a['type']], a['count']
    off = v.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = v.get('byteStride', dt.itemsize * n)
    raw = np.frombuffer(bin_, np.uint8, stride * (cnt - 1) + dt.itemsize * n, off)
    arr = np.lib.stride_tricks.as_strided(raw, (cnt, dt.itemsize * n), (stride, 1)).copy().view(dt).reshape(cnt, n)
    if a.get('normalized'):
        arr = arr.astype(np.float32) / np.iinfo(dt).max
    return arr


def quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def trs(t, r, s):
    m = np.eye(4)
    m[:3, :3] = quat_mat(r) * np.array(s)
    m[:3, 3] = t
    return m


def slerp(a, b, t):
    d = np.dot(a, b)
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        q = a + (b - a) * t
    else:
        th = math.acos(d)
        q = (math.sin((1 - t) * th) * a + math.sin(t * th) * b) / math.sin(th)
    return q / np.linalg.norm(q)


def sample(g, bin_, anim, time):
    """Local TRS of every animated node at the given time."""
    out = {}
    for ch in anim['channels']:
        s = anim['samplers'][ch['sampler']]
        tin = accessor(g, bin_, s['input']).ravel()
        val = accessor(g, bin_, s['output']).astype(np.float64)
        path = ch['target']['path']
        if path == 'weights':
            continue
        cubic = s.get('interpolation') == 'CUBICSPLINE'
        if cubic:
            val = val.reshape(len(tin), 3, -1)[:, 1]
        t = min(max(time, tin[0]), tin[-1])
        k = int(np.clip(np.searchsorted(tin, t, 'right') - 1, 0, len(tin) - 1))
        k2 = min(k + 1, len(tin) - 1)
        f = 0.0 if k2 == k or s.get('interpolation') == 'STEP' else (t - tin[k]) / (tin[k2] - tin[k])
        if path == 'rotation':
            v = slerp(val[k], val[k2], f)
        else:
            v = val[k] + (val[k2] - val[k]) * f
        out.setdefault(ch['target']['node'], {})[path] = v
    return out


def world_mats(g, over):
    nodes = g['nodes']
    parent = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}
    cache = {}

    def local(i):
        n, o = nodes[i], over.get(i, {})
        if 'matrix' in n and not o:
            return np.array(n['matrix']).reshape(4, 4).T
        return trs(o.get('translation', n.get('translation', [0, 0, 0])),
                   o.get('rotation', n.get('rotation', [0, 0, 0, 1])),
                   o.get('scale', n.get('scale', [1, 1, 1])))

    def world(i):
        if i not in cache:
            cache[i] = (world(parent[i]) if i in parent else np.eye(4)) @ local(i)
        return cache[i]
    return world


def pose(g, bin_, time):
    """Every primitive of the file in world space at the given animation time: list of (pos, nrm, uv, idx, material)."""
    anim = g['animations'][0] if g.get('animations') else None
    world = world_mats(g, sample(g, bin_, anim, time) if anim else {})
    res = []
    for ni, n in enumerate(g['nodes']):
        if 'mesh' not in n:
            continue
        for p in g['meshes'][n['mesh']]['primitives']:
            at = p['attributes']
            P = accessor(g, bin_, at['POSITION']).astype(np.float64)
            N = accessor(g, bin_, at['NORMAL']).astype(np.float64) if 'NORMAL' in at else np.zeros_like(P)
            UV = accessor(g, bin_, at['TEXCOORD_0']).astype(np.float32) if 'TEXCOORD_0' in at else None
            I = accessor(g, bin_, p['indices']).ravel().astype(np.uint32) if 'indices' in p else np.arange(len(P), dtype=np.uint32)
            if 'skin' in n and 'JOINTS_0' in at:
                sk = g['skins'][n['skin']]
                ibm = accessor(g, bin_, sk['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1)
                J = np.array([world(j) @ ibm[k] for k, j in enumerate(sk['joints'])])
                jn = accessor(g, bin_, at['JOINTS_0']).astype(np.int64)
                w = accessor(g, bin_, at['WEIGHTS_0']).astype(np.float64)
                w /= np.maximum(w.sum(1, keepdims=True), 1e-9)
                M = (J[jn] * w[:, :, None, None]).sum(1)              # per-vertex skin matrix
                P = np.einsum('vij,vj->vi', M[:, :3, :3], P) + M[:, :3, 3]
                N = np.einsum('vij,vj->vi', M[:, :3, :3], N)
            else:
                M = world(ni)
                P = P @ M[:3, :3].T + M[:3, 3]
                N = N @ np.linalg.inv(M[:3, :3])
            N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
            res.append((P, N, UV, I, p.get('material')))
    return res


# ---------- build Life.glb ----------
bin_out = bytearray()
views, accs, meshes, nodes, mats_out, textures, images = [], [], [], [], [], [], []


def pad4(b, fill=b'\0'):
    return b + fill * ((4 - len(b) % 4) % 4)


def view(data, target=None):
    off = len(bin_out)
    bin_out.extend(pad4(data))
    v = {'buffer': 0, 'byteOffset': off, 'byteLength': len(data)}
    if target:
        v['target'] = target
    views.append(v)
    return len(views) - 1


def acc(arr, ctype, typ, target, minmax=False):
    a = {'bufferView': view(arr.tobytes(), target), 'componentType': ctype, 'count': int(len(arr)), 'type': typ}
    if minmax:
        a['min'] = arr.min(0).tolist()
        a['max'] = arr.max(0).tolist()
    accs.append(a)
    return len(accs) - 1


def copy_material(g, bin_, mi, tag):
    m = g['materials'][mi] if mi is not None else {}
    pbr = m.get('pbrMetallicRoughness', {})
    out = {'name': tag, 'pbrMetallicRoughness': {'metallicFactor': 0.0, 'roughnessFactor': pbr.get('roughnessFactor', 0.8)}}
    if 'baseColorFactor' in pbr:
        out['pbrMetallicRoughness']['baseColorFactor'] = pbr['baseColorFactor']
    if 'baseColorTexture' in pbr:
        tex = g['textures'][pbr['baseColorTexture']['index']]
        img = g['images'][tex['source']]
        v = g['bufferViews'][img['bufferView']]
        data = bin_[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']]
        images.append({'bufferView': view(data), 'mimeType': img.get('mimeType', 'image/jpeg'), 'name': tag})
        textures.append({'sampler': 0, 'source': len(images) - 1})
        out['pbrMetallicRoughness']['baseColorTexture'] = {'index': len(textures) - 1}
    if m.get('alphaMode') in ('MASK', 'BLEND'):
        out['alphaMode'] = m['alphaMode']
    mats_out.append(out)
    return len(mats_out) - 1


ROT = np.diag([-1.0, 1.0, -1.0])        # turn 180 degrees: the web models face +Z, Roblox faces -Z
life_info = []
for group, kind in ((WALKERS, 'walk'), (ANIMALS, 'animal'), (CARS, 'car'), (FLYERS, 'sky')):
    for d in group:
        file, name, size, speed = d[0], d[1], d[2], d[3]
        extra = d[4] if len(d) > 4 else 0
        g, b = load(os.path.join(SRC, 'life', file + '.glb'))
        anim = g['animations'][0] if g.get('animations') else None
        dur = 0.0
        if anim:
            dur = max(float(accessor(g, b, s['input']).max()) for s in anim['samplers'])
        nf = FRAMES if anim else 1
        mat_cache, frame_nodes, offsets = {}, [], []
        shared_idx, shared_uv = {}, {}
        for f in range(nf):
            prims = pose(g, b, dur * f / nf)
            for pi, (P, N, UV, I, mi) in enumerate(prims):
                P = (P @ ROT.T) * size * SCALE
                N = N @ ROT.T
                lo, hi = P.min(0), P.max(0)
                c = (lo + hi) / 2                      # Roblox puts a MeshPart's position at the centre of its box
                P = (P - c).astype(np.float32)
                if mi not in mat_cache:
                    mat_cache[mi] = copy_material(g, b, mi, file)
                if pi not in shared_idx:
                    shared_idx[pi] = acc(I.astype(np.uint16) if I.max() < 65535 else I, 5123 if I.max() < 65535 else 5125, 'SCALAR', 34963)
                    shared_uv[pi] = acc(UV, 5126, 'VEC2', 34962) if UV is not None else None
                attrs = {'POSITION': acc(P, 5126, 'VEC3', 34962, True), 'NORMAL': acc(N.astype(np.float32), 5126, 'VEC3', 34962)}
                if shared_uv[pi] is not None:
                    attrs['TEXCOORD_0'] = shared_uv[pi]
                tag = '%s_F%d' % (file, f + 1) + ('' if len(prims) == 1 else '_%d' % (pi + 1))
                meshes.append({'name': tag, 'primitives': [{'attributes': attrs, 'indices': shared_idx[pi], 'material': mat_cache[mi]}]})
                nodes.append({'name': tag, 'mesh': len(meshes) - 1})
                frame_nodes.append(len(nodes) - 1)
                offsets.append((tag, c))
        nodes.append({'name': file, 'children': frame_nodes})
        life_info.append(dict(file=file, name=name, kind=kind, size=size, speed=speed, extra=extra,
                              frames=nf, dur=dur, offsets=offsets, node=len(nodes) - 1))
        print('%-10s %-6s frames %d  %d tris' % (file, kind, nf, sum(len(p[3]) // 3 for p in pose(g, b, 0))))

gl = {'asset': {'version': '2.0', 'generator': 'city build_life.py'}, 'scene': 0,
      'scenes': [{'name': 'Life', 'nodes': [len(nodes)]}],
      'nodes': nodes + [{'name': 'Life', 'children': [i['node'] for i in life_info]}],
      'meshes': meshes, 'materials': mats_out, 'accessors': accs, 'bufferViews': views,
      'buffers': [{'byteLength': len(bin_out)}],
      'samplers': [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 10497, 'wrapT': 10497}],
      'images': images, 'textures': textures}
js = pad4(json.dumps(gl, separators=(',', ':'), ensure_ascii=False).encode(), b' ')
bn = bytes(bin_out)
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, 'Life.glb'), 'wb') as fh:
    fh.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bn)))
    fh.write(struct.pack('<II', len(js), 0x4E4F534A) + js)
    fh.write(struct.pack('<II', len(bn), 0x004E4942) + bn)
print('Life.glb %.1f MB, %d meshes' % (os.path.getsize(os.path.join(OUT, 'Life.glb')) / 1e6, len(meshes)))


# ---------- the LocalScript ----------
def v3(v):
    return 'Vector3.new(%.2f, %.2f, %.2f)' % tuple(v)


city = json.load(open(os.path.join(SRC, 'city.json')))
walks = json.load(open(os.path.join(SRC, 'walks.json')))
L = ['local LIFE = {']
for i in life_info:
    offs = ', '.join('["%s"] = %s' % (t, v3(c)) for t, c in i['offsets'])
    L.append('\t{ file = "%s", name = "%s", kind = "%s", size = %.4f, speed = %.4f, extra = %.4f, frames = %d, duration = %.4f, offsets = { %s } },'
             % (i['file'], i['name'], i['kind'], i['size'], i['speed'], i['extra'], i['frames'], i['dur'], offs))
L.append('}')
L.append('local ROADS = {')
for k, pts in city['roads'].items():
    L.append('\t%s = { %s },' % (k, ', '.join('{ %s, %.2f }' % (v3(np.array(p[:3]) * SCALE), p[3] * SCALE) for p in pts)))
L.append('}')
L.append('local WALKS = {')
for w in walks:
    L.append('\t{ %s },' % ', '.join(v3(np.array(p[:3]) * SCALE) for p in w))
L.append('}')
lo = np.min([np.array(m['pmin']) for m in city['meshes'] if city['materials'][m['mat']]['name'] != 'cloud'], 0)
hi = np.max([np.array(m['pmin']) + m['psc'] for m in city['meshes'] if city['materials'][m['mat']]['name'] != 'cloud'], 0)
ctr = (lo + hi) / 2
ctr[1] = .25
L.append('local SCALE = %g' % SCALE)
L.append('local CENTER = %s' % v3(ctr * SCALE))
tpl = open(os.path.join(HERE, 'CityLife.template.lua'), encoding='utf-8').read()
with open(os.path.join(OUT, 'CityLife.lua'), 'w', encoding='utf-8') as fh:
    fh.write(tpl.replace('--DATA--', '\n'.join(L)))
print('CityLife.lua %.0f KB' % (os.path.getsize(os.path.join(OUT, 'CityLife.lua')) / 1e3))
