"""
Medição automática de peças.

- STEP (exato): medidas totais, furos (Ø, posição, profundidade, passante), raios e massa.
- STL (aproximado): medidas totais e furos achados por cortes na malha.
"""
import math
import numpy as np
import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepTools import BRepTools

EIXOS = "XYZ"


def _eixo_idx(d):
    d = np.abs(np.array(d))
    i = int(np.argmax(d))
    return i if d[i] > 0.999 else None


def medidas_totais(solid):
    bb = solid.BoundingBox()
    return {"x": bb.xlen, "y": bb.ylen, "z": bb.zlen,
            "min": (bb.xmin, bb.ymin, bb.zmin), "max": (bb.xmax, bb.ymax, bb.zmax)}


def analisar_step(solid):
    """Devolve furos, arcos (raios) e pinos de uma peça B-Rep."""
    bb = solid.BoundingBox()
    lo = np.array([bb.xmin, bb.ymin, bb.zmin]); hi = np.array([bb.xmax, bb.ymax, bb.zmax])
    grupos = {}
    for f in solid.Faces():
        if f.geomType() != "CYLINDER":
            continue
        cyl = BRepAdaptor_Surface(f.wrapped).Cylinder()
        r = cyl.Radius(); ax = cyl.Axis()
        d = np.array([ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z()])
        o = np.array([ax.Location().X(), ax.Location().Y(), ax.Location().Z()])
        i = _eixo_idx(d)
        if i is None:
            continue
        d = np.zeros(3); d[i] = 1.0
        umin, umax, vmin, vmax = BRepTools.UVBounds_s(f.wrapped)
        span = umax - umin
        # ponto no meio da face e normal para fora do material
        surf = BRepAdaptor_Surface(f.wrapped)
        p = surf.Value((umin + umax) / 2, (vmin + vmax) / 2)
        p = np.array([p.X(), p.Y(), p.Z()])
        n = f.normalAt(cq.Vector(*p)); n = np.array([n.x, n.y, n.z])
        q = o + d * np.dot(p - o, d)                       # ponto do eixo na altura de p
        concavo = np.dot(n, q - p) > 0                     # normal aponta para o eixo = furo / berço
        # extensão ao longo do eixo (pelos vértices da face)
        ts = [np.dot(np.array(v.toTuple()), d) for v in f.Vertices()] or [np.dot(p, d)]
        c2 = tuple(round(float(x), 2) for k, x in enumerate(q) if k != i)
        chave = (i, c2, round(r, 3), bool(concavo))
        g = grupos.setdefault(chave, {"eixo": EIXOS[i], "i": i, "r": r, "concavo": bool(concavo),
                                       "centro": q, "span": 0.0, "t0": 1e9, "t1": -1e9, "faces": []})
        g["faces"].append(f)
        g["span"] += span; g["t0"] = min(g["t0"], min(ts)); g["t1"] = max(g["t1"], max(ts))
    furos, arcos, pinos = [], [], []
    for g in grupos.values():
        i = g["i"]; prof = g["t1"] - g["t0"]
        cheio = g["span"] >= 2 * math.pi - 0.01
        centro = g["centro"].copy(); centro[i] = g["t1"]
        if g["concavo"] and cheio:
            eixo_v = np.zeros(3); eixo_v[i] = 1
            c0 = g["centro"].copy(); c0[i] = g["t0"] - 0.05
            c1 = g["centro"].copy(); c1[i] = g["t1"] + 0.05
            passante = (not solid.isInside(cq.Vector(*c0))) and (not solid.isInside(cq.Vector(*c1)))
            furos.append({"eixo": g["eixo"], "d": 2 * g["r"], "centro": centro, "prof": prof, "passante": passante,
                          "pos": centro - lo})
        elif g["concavo"]:
            arcos.append({"eixo": g["eixo"], "r": g["r"], "centro": g["centro"], "tipo": "interno", "faces": g["faces"]})
        elif cheio:
            pinos.append({"eixo": g["eixo"], "d": 2 * g["r"], "centro": centro, "prof": prof})
        else:
            arcos.append({"eixo": g["eixo"], "r": g["r"], "centro": g["centro"], "tipo": "externo", "faces": g["faces"]})
    furos.sort(key=lambda h: (h["eixo"], -h["d"], round(h["pos"][0], 1), round(h["pos"][1], 1)))
    for k, h in enumerate(furos):
        h["id"] = f"F{k + 1}"
    return {"furos": furos, "arcos": arcos, "pinos": pinos}


def _profundidade_stl(malha, h, lo, hi, passo=0.1):
    """Mede a profundidade do furo andando pelo eixo e vendo onde há material em volta."""
    i = h["i"]; r = h["d"] / 2
    ts = np.arange(lo[i] + passo / 2, hi[i], passo)
    k = [j for j in range(3) if j != i]
    ang = np.linspace(0, 2 * np.pi, 8, endpoint=False)
    pts_c, pts_a = [], []
    for t in ts:
        c = h["c"].copy(); c[i] = t; pts_c.append(c.copy())
        for a in ang:
            p = c.copy(); p[k[0]] += (r + 0.4) * np.cos(a); p[k[1]] += (r + 0.4) * np.sin(a); pts_a.append(p)
    dentro_c = malha.contains(np.array(pts_c))
    anel = malha.contains(np.array(pts_a)).reshape(len(ts), len(ang)).mean(1) > 0.6
    nivel = lo[i] + (hi[i] - lo[i]) * min(h["niveis"])
    j0 = int(np.clip(np.searchsorted(ts, nivel), 0, len(ts) - 1))
    a = b = j0
    while a > 0 and anel[a - 1] and not dentro_c[a - 1]:
        a -= 1
    while b < len(ts) - 1 and anel[b + 1] and not dentro_c[b + 1]:
        b += 1
    fundo = a > 0 and dentro_c[a - 1]
    topo = b < len(ts) - 1 and dentro_c[b + 1]
    h["prof"] = (b - a + 1) * passo
    h["passante"] = not fundo and not topo
    h["c"][i] = ts[b] + passo / 2 if not topo else ts[a] - passo / 2


def analisar_stl(caminho):
    """Medidas aproximadas de um STL: uma entrada por corpo separado."""
    import trimesh
    m = trimesh.load(caminho, force="mesh")
    corpos = m.split(only_watertight=False) if len(m.split(only_watertight=False)) > 1 else [m]
    saida = []
    for c in corpos:
        lo, hi = c.bounds
        furos = []
        for i in range(3):
            normal = np.zeros(3); normal[i] = 1
            achados = []
            for frac in (0.2, 0.5, 0.8):
                origem = lo + (hi - lo) * 0.5; origem[i] = lo[i] + (hi[i] - lo[i]) * frac
                sec = c.section(plane_origin=origem, plane_normal=normal)
                if sec is None:
                    continue
                plano, T = sec.to_2D()
                for poly in plano.polygons_full:
                    for anel in poly.interiors:
                        xy = np.array(anel.coords)[:-1]
                        cen = xy.mean(0); rr = np.linalg.norm(xy - cen, axis=1)
                        if rr.mean() > 0.3 and rr.std() / rr.mean() < 0.06:
                            p3 = (T @ np.array([cen[0], cen[1], 0, 1]))[:3]
                            achados.append((frac, p3, 2 * rr.mean()))
            # junta o mesmo furo em níveis diferentes
            for frac, p3, dd in achados:
                k = [j for j in range(3) if j != i]
                for h in furos:
                    if h["i"] == i and np.allclose(h["c"][k], p3[k], atol=0.3) and abs(h["d"] - dd) < 0.3:
                        h["niveis"].add(frac); break
                else:
                    furos.append({"i": i, "eixo": EIXOS[i], "c": p3, "d": dd, "niveis": {frac}})
        for k, h in enumerate(furos):
            h["id"] = f"F{k + 1}"
            _profundidade_stl(c, h, lo, hi)
            h["pos"] = h["c"] - lo
        saida.append({"x": hi[0] - lo[0], "y": hi[1] - lo[1], "z": hi[2] - lo[2],
                      "volume_mm3": float(c.volume) if c.is_watertight else None, "furos": furos})
    return saida


def fmt(v, casas=1):
    s = f"{v:.{casas}f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")
