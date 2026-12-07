#!/usr/bin/env python3
"""Turn the web city (city.json + geo.json + tex/) into files Roblox Studio can import.

Output (in OUT_DIR):
  City_1.glb .. City_4.glb  the city, split into four quarters
  Clouds.glb                the clouds, on their own
  CitySetup.lua             paste into Studio's Command Bar: puts the pieces in place, adds sea, sky, spawn
  CityPaths.lua             road loops and walking routes, in studs (for cars and people later)

Every mesh inside a file stays under Roblox's 20,000 triangle limit, positions are already
in studs, and faces that pointed the wrong way are turned around so no "Double Sided" is needed.

Usage: python3 -I build_roblox.py CITY_REPO_DIR OUT_DIR [STUDS_PER_UNIT]
"""
import base64, gzip, json, math, os, struct, sys
import numpy as np

SRC, OUT = sys.argv[1], sys.argv[2]
SCALE = float(sys.argv[3]) if len(sys.argv) > 3 else 120.0   # a walker (0.045 units) becomes ~5.4 studs, like a Roblox avatar
MAX_TRIS = 18000

os.makedirs(OUT, exist_ok=True)
city = json.load(open(os.path.join(SRC, 'city.json')))
g64 = json.load(open(os.path.join(SRC, 'geo.json')))
buf = gzip.decompress(base64.b64decode(g64['b64gz'])) if 'b64gz' in g64 else base64.b64decode(g64['b64'])
mats = city['materials']


def decode(r):
    nv, ni = r['nv'], r['ni']
    q = np.frombuffer(buf, np.uint16, nv * 3, r['op']).reshape(-1, 3).astype(np.float64)
    pos = np.array(r['pmin']) + q / 65535.0 * np.array(r['psc'])
    nrm = np.frombuffer(buf, np.int8, nv * 3, r['on']).reshape(-1, 3).astype(np.float32) / 127.0
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-6)
    uv = None
    if 'ou' in r:
        u = np.frombuffer(buf, np.uint16, nv * 2, r['ou']).reshape(-1, 2).astype(np.float64)
        uv = np.array(r['umin']) + u / 65535.0 * np.array(r['usc'])
        uv[:, 1] = 1.0 - uv[:, 1]           # the web viewer flips textures; glTF does not
    idx = np.frombuffer(buf, np.uint32 if r['i32'] else np.uint16, ni, r['oi']).astype(np.int64).reshape(-1, 3)
    return pos * SCALE, nrm, uv, idx


def fix_winding(pos, nrm, tri):
    """Turn around triangles whose winding disagrees with their stored normals."""
    a, b, c = pos[tri[:, 0]], pos[tri[:, 1]], pos[tri[:, 2]]
    fn = np.cross(b - a, c - a)
    vn = nrm[tri[:, 0]] + nrm[tri[:, 1]] + nrm[tri[:, 2]]
    bad = (fn * vn).sum(1) < 0
    tri = tri.copy()
    tri[bad] = tri[bad][:, [0, 2, 1]]
    return tri, int(bad.sum())


MAX_EXTENT = 160      # studs. Long thin roads in one piece turn into flat sheets when Roblox simplifies them


def split(tri, cen, compact=False):
    """Split triangles along the longest axis until every piece fits the limits."""
    c = cen[tri]
    ext = (c.max(0) - c.min(0)) if len(tri) else np.zeros(3)
    if len(tri) <= MAX_TRIS and not (compact and ext[[0, 2]].max() > MAX_EXTENT and len(tri) > 50):
        return [tri]
    ax = int(np.argmax(ext))
    order = np.argsort(c[:, ax], kind='stable')
    h = len(tri) // 2
    return split(tri[order[:h]], cen, compact) + split(tri[order[h:]], cen, compact)


# ---- build all chunks ----
chunks = []            # dict(mat, pos, nrm, uv, idx, centre)
flipped = 0
for r in city['meshes']:
    pos, nrm, uv, tri = decode(r)
    tri, nb = fix_winding(pos, nrm, tri)
    flipped += nb
    cen_all = pos[tri].mean(1)                 # triangle centres
    tri_ids = np.arange(len(tri))
    for part in split(tri_ids, cen_all, compact=not mats[r['mat']].get('tex')):
        t = tri[part]
        used, inv = np.unique(t.ravel(), return_inverse=True)
        chunks.append(dict(mat=r['mat'], pos=pos[used].astype(np.float32), nrm=nrm[used],
                           uv=None if uv is None else uv[used].astype(np.float32),
                           idx=inv.reshape(-1, 3).astype(np.uint32), centre=cen_all[part].mean(0)))

# ---- group them into files ----
solid = [c for c in chunks if mats[c['mat']]['name'] != 'cloud']
allc = np.array([c['centre'] for c in solid])
mx, mz = np.median(allc[:, 0]), np.median(allc[:, 2])
files = {'City_%d' % (i + 1): [] for i in range(4)}
for c in chunks:
    if mats[c['mat']]['name'] == 'cloud':
        files.setdefault('Clouds', []).append(c)
    else:
        q = (c['centre'][0] >= mx) * 1 + (c['centre'][2] >= mz) * 2
        files['City_%d' % (q + 1)].append(c)


def pad4(b, fill=b'\0'):
    return b + fill * ((4 - len(b) % 4) % 4)


def write_glb(path, name, parts):
    bin_ = bytearray()
    views, accs, meshes, nodes = [], [], [], []
    mat_map, gmats, textures, images, samplers = {}, [], [], [], []

    def view(data, target=None):
        off = len(bin_)
        bin_.extend(pad4(data))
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

    def material(mi):
        if mi in mat_map:
            return mat_map[mi]
        d = mats[mi]
        m = {'name': d['name'], 'pbrMetallicRoughness': {'metallicFactor': 0.0, 'roughnessFactor': max(0.45, d.get('rough', 0.8))}}
        if d.get('tex'):
            data = open(os.path.join(SRC, d['tex']), 'rb').read()
            if not samplers:
                samplers.append({'magFilter': 9729, 'minFilter': 9987, 'wrapS': 10497, 'wrapT': 10497})
            images.append({'bufferView': view(data), 'mimeType': 'image/jpeg', 'name': os.path.basename(d['tex'])})
            textures.append({'sampler': 0, 'source': len(images) - 1})
            m['pbrMetallicRoughness']['baseColorTexture'] = {'index': len(textures) - 1}
        else:
            col = d.get('color', [0.6, 0.6, 0.6])
            m['pbrMetallicRoughness']['baseColorFactor'] = [col[0], col[1], col[2], 1.0]
        gmats.append(m)
        mat_map[mi] = len(gmats) - 1
        return mat_map[mi]

    counter = {}
    for c in parts:
        base = mats[c['mat']]['name'].split('_')[0].split('.')[0]
        base = {'tripo': 'Building'}.get(base, base.capitalize())
        counter[base] = counter.get(base, 0) + 1
        attrs = {'POSITION': acc(c['pos'], 5126, 'VEC3', 34962, True), 'NORMAL': acc(c['nrm'].astype(np.float32), 5126, 'VEC3', 34962)}
        if c['uv'] is not None:
            attrs['TEXCOORD_0'] = acc(c['uv'], 5126, 'VEC2', 34962)
        ix = c['idx'].ravel()
        ix_acc = acc(ix.astype(np.uint16), 5123, 'SCALAR', 34963) if ix.max() < 65535 else acc(ix, 5125, 'SCALAR', 34963)
        lo_, hi_ = c['pos'].min(0), c['pos'].max(0)
        PARTS.setdefault(name, []).append(('%s_%d' % (base, counter[base]), (lo_ + hi_) / 2, hi_ - lo_,
                                           None if mats[c['mat']].get('tex') else mats[c['mat']].get('color')))
        meshes.append({'name': '%s_%d' % (base, counter[base]),
                       'primitives': [{'attributes': attrs, 'indices': ix_acc, 'material': material(c['mat'])}]})
        nodes.append({'name': meshes[-1]['name'], 'mesh': len(meshes) - 1})

    gl = {'asset': {'version': '2.0', 'generator': 'city build_roblox.py'},
          'scene': 0, 'scenes': [{'name': name, 'nodes': [len(nodes)]}],
          'nodes': nodes + [{'name': name, 'children': list(range(len(nodes)))}],
          'meshes': meshes, 'materials': gmats, 'accessors': accs, 'bufferViews': views,
          'buffers': [{'byteLength': len(bin_)}]}
    if images:
        gl.update(images=images, textures=textures, samplers=samplers)
    js = pad4(json.dumps(gl, separators=(',', ':')).encode(), b' ')
    bn = bytes(bin_)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bn)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A) + js)
        f.write(struct.pack('<II', len(bn), 0x004E4942) + bn)


def lua_v3(v):
    return 'Vector3.new(%.3f, %.3f, %.3f)' % tuple(v)


placement = []
PARTS = {}
print('studs per unit: %g, faces turned around: %d' % (SCALE, flipped))
for name, parts in files.items():
    write_glb(os.path.join(OUT, name + '.glb'), name, parts)
    lo = np.min([p['pos'].min(0) for p in parts], 0)
    hi = np.max([p['pos'].max(0) for p in parts], 0)
    tris = sum(len(p['idx']) for p in parts)
    placement.append((name, (lo + hi) / 2, hi - lo))
    print('%-9s %3d meshes %7d tris  %6.1f MB  size %s studs' % (
        name, len(parts), tris, os.path.getsize(os.path.join(OUT, name + '.glb')) / 1e6, np.round(hi - lo).astype(int).tolist()))

def srgb(c):
    c = np.clip(np.array(c[:3], float), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def lua_c3(c):
    return 'Color3.new(%.3f, %.3f, %.3f)' % tuple(srgb(c))


sky = city['sky']
sea = city.get('sea')
sea_c = (np.array(sea[0][0][1:]) * 0.45 + np.array(sea[0][1][1:]) * 0.55) if sea else np.array([.015, .2, .33])
road0 = np.array(city['roads']['A'][0][:3]) * SCALE
lines = ['{']
for name, centre, size in placement:
    lines.append('\t%s = { centre = %s, size = %s, parts = {' % (name, lua_v3(centre), lua_v3(size)))
    for pn, pc, ps, col in PARTS[name]:
        lines.append('\t\t%s = { %s, %s%s },' % (pn, lua_v3(pc), lua_v3(ps), (', ' + lua_c3(col)) if col else ''))
    lines.append('\t} },')
lines += ['\tsunDirection = %s,' % lua_v3(city['sunDir']),
          '\tskyHorizon = %s,' % lua_c3(sky['horizon']),
          '\tskyZenith = %s,' % lua_c3(sky['zenith']),
          '\tambient = %s,' % lua_c3(sky['amb']),
          '\tseaColor = %s,' % lua_c3(sea_c),
          '\tseaLevel = %.3f,' % (-0.002 * SCALE),
          '\tspawn = %s,' % lua_v3(road0 + [0, 3, 0]),
          '\tscale = %g,' % SCALE, '}']
tpl = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'CitySetup.template.lua')).read()
with open(os.path.join(OUT, 'CitySetup.lua'), 'w') as f:
    f.write(tpl.replace('--PLACEMENT--', '\n'.join(lines)))

walks = json.load(open(os.path.join(SRC, 'walks.json')))
with open(os.path.join(OUT, 'CityPaths.lua'), 'w') as f:
    f.write('-- Road loops (cars) and walking routes (people), in studs. Made by build_roblox.py.\n'
            '-- roads[name] = list of { position, width }; walks = list of routes, each a list of positions.\nreturn {\n\troads = {\n')
    for k, pts in city['roads'].items():
        f.write('\t\t%s = {\n' % k)
        for p in pts:
            f.write('\t\t\t{ %s, %.2f },\n' % (lua_v3(np.array(p[:3]) * SCALE), p[3] * SCALE))
        f.write('\t\t},\n')
    f.write('\t},\n\twalks = {\n')
    for w in walks:
        f.write('\t\t{ ' + ', '.join(lua_v3(np.array(p[:3]) * SCALE) for p in w) + ' },\n')
    f.write('\t},\n}\n')
