"""
Gerador de documentação CAD (v3) – usado pelo app.

processar(pasta) lê <pasta>/fonte.step (ou .stl), mede tudo e gera:
    conjunto.json  dados editáveis (o app salva aqui)
    medidas.json   medidas para o app
    medidas.md     medidas em texto
    imagens/       montado, explodido, peças, fixação
    folhas/        conjunto + uma folha por peça feita (DXF/PDF/PNG)
    modelo/        um STL por peça montada (para o visualizador 3D)
"""
import json, os, re, glob, shutil
from datetime import date
import numpy as np
import cadquery as cq

import base as B
import medir as M
from base import TA

COMPRADA = re.compile(r"^\s*(parafuso|porca|arruela|screw|bolt|nut|washer|rolamento|bearing|motor|sensor|placa|pcb|"
                      r"servo|bateria|battery|webcam|camera|câmera|ímã|ima|magnet|mola|spring|M\d)", re.I)
FIXADOR = re.compile(r"^\s*(parafuso|porca|arruela|screw|bolt|nut|washer|M\d)", re.I)
CORES = ["#3b82c4", "#e08a2c", "#4caf7a", "#b65fc7", "#d9534f", "#2bb3b1", "#c9a227", "#7a8bd6"]
CAMPOS_CONJUNTO = {"funcao": "", "onde": "", "situacao": "Projeto", "ordem": [], "cabos": [],
                   "observacoes": "", "revisoes": []}


def limpar_nome(n):
    n = re.sub(r":\d+$", "", n or "")
    n = re.sub(r"\s*\(\d+\)$", "", n)
    n = re.sub(r"\s+v\d+$", "", n)
    return n.strip() or "Peça"


def fonte(pasta):
    for ext in ("step", "stp", "STEP", "STP", "stl", "STL"):
        f = os.path.join(pasta, f"fonte.{ext}")
        if os.path.exists(f):
            return f
    return None


# ---------------------------------------------------------------- leitura
def ler_step(caminho):
    out = []
    try:
        asm = cq.Assembly.importStep(caminho)

        def andar(no, loc):
            l = loc * no.loc
            if no.obj is not None:
                forma = no.obj if isinstance(no.obj, cq.Shape) else no.obj.val()
                for s in (forma.Solids() or [forma]):
                    out.append((no.name, s.moved(l)))
            for c in no.children:
                andar(c, l)
        andar(asm, cq.Location())
    except Exception:
        pass
    if not out:
        forma = cq.importers.importStep(caminho).val()
        out = [(f"Peça {i + 1}", s) for i, s in enumerate(forma.Solids())]
    return out


def assinatura(s):
    bb = s.BoundingBox()
    return (round(s.Volume(), 0),) + tuple(sorted(round(v, 1) for v in (bb.xlen, bb.ylen, bb.zlen)))


def agrupar(solidos):
    tipos = {}
    for nome, s in solidos:
        chave = limpar_nome(nome)
        if chave.startswith("Peça") or chave.lower() in ("body", "corpo", "solid"):
            chave = "sig:" + "_".join(map(str, assinatura(s)))
        tipos.setdefault(chave, {"nome": limpar_nome(nome), "inst": []})["inst"].append(s)
    lista = list(tipos.values())
    lista.sort(key=lambda t: -t["inst"][0].Volume())
    return lista


def _atravessa(f, p):
    cx, cy = (f.xmin + f.xmax) / 2, (f.ymin + f.ymax) / 2
    return p.xmin <= cx <= p.xmax and p.ymin <= cy <= p.ymax and f.zmin <= p.zmax and p.zmin <= f.zmax


def explosao_auto(tipos):
    nao_fix = [t for t in tipos if not FIXADOR.search(t["nome"])]
    base = nao_fix[0] if nao_fix else tipos[0]
    alturas = [t["inst"][0].BoundingBox().zlen for t in tipos if t is not base] or [10]
    gap = 0.9 * max(alturas) + 5
    zc = lambda t: min(i.BoundingBox().center.z for i in t["inst"])
    exp = {id(base): 0.0}
    for k, t in enumerate(sorted([t for t in nao_fix if t is not base], key=zc)):
        exp[id(t)] = (k + 1) * gap
    for t in tipos:
        if id(t) in exp:
            continue
        toca = [exp[id(o)] for o in tipos if id(o) in exp and any(_atravessa(ii.BoundingBox(), i.BoundingBox())
                                                                  for i in o["inst"] for ii in t["inst"])]
        exp[id(t)] = (max(toca) if toca else 0) + gap
    return {id(t): [0, 0, round(exp[id(t)], 1)] for t in tipos}


def ler_json(pasta, nome, padrao=None):
    f = os.path.join(pasta, nome)
    return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else (padrao if padrao is not None else {})


def montar_cfg(tipos, pasta):
    antigo = ler_json(pasta, "conjunto.json")
    antigas = {p["nome"]: p for p in antigo.get("pecas", [])}
    exp = explosao_auto(tipos)
    cod = antigo.get("codigo", "CA-00-000")[:5]
    cfg = {"codigo": f"{cod}-000", "titulo": antigo.get("titulo") or os.path.basename(pasta),
           "projeto": "CARRO AUTÔNOMO – PROTÓTIPO", "autor": "Leonardo K. S. Miwa",
           "data": date.today().strftime("%d/%m/%Y"), "rev": "01", **CAMPOS_CONJUNTO}
    cfg.update({k: v for k, v in antigo.items() if k != "pecas"})
    cfg["pecas"] = []
    n_feita = 0; n_cor = 0
    usados = {p.get("codigo") for p in antigas.values()}
    for k, t in enumerate(tipos):
        comprada = bool(COMPRADA.search(t["nome"]))
        if not comprada:
            n_feita += 1
            while f"{cod}-{n_feita:03d}" in usados and t["nome"] not in antigas:
                n_feita += 1
        auto = {"nome": t["nome"], "item": k + 1, "codigo": "–" if comprada else f"{cod}-{n_feita:03d}",
                "descricao": t["nome"], "tipo": "comprada" if comprada else "feita",
                "material": "–" if comprada else "PLA", "processo": "", "detalhe": "",
                "cor": ("#3a3a3a" if FIXADOR.search(t["nome"]) else "#a7adb4") if comprada else CORES[n_cor % len(CORES)],
                "explodir": exp[id(t)], "notas": [], "cotas": {}}
        if not comprada:
            n_cor += 1
        p = {**auto, **{kk: v for kk, v in antigas.get(t["nome"], {}).items() if kk != "qtd"}}
        p["qtd"] = len(t["inst"]); p["_inst"] = t["inst"]
        cfg["pecas"].append(p)
    cfg["pecas"].sort(key=lambda p: p["item"])
    salvar_cfg(cfg, pasta)
    return cfg


def salvar_cfg(cfg, pasta):
    limpo = {**cfg, "pecas": [{k: v for k, v in p.items() if not k.startswith("_")} for p in cfg["pecas"]]}
    json.dump(limpo, open(os.path.join(pasta, "conjunto.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def montagem(cfg, fator=0.0):
    out = []
    for p in cfg["pecas"]:
        ex = cq.Vector(*p["explodir"]) * fator
        for s in p["_inst"]:
            out.append((p, s.translate(ex)))
    return out


# ---------------------------------------------------------------- medidas
def grupos_raios(an):
    g = {}
    for a in an["arcos"]:
        if a["r"] < 0.3:
            continue
        k = (a["tipo"], round(a["r"], 2), a["eixo"])
        g.setdefault(k, []).append(a)
    out = []
    for i, ((tipo, r, e), lst) in enumerate(sorted(g.items(), key=lambda x: -x[0][1])):
        out.append({"id": f"R{i + 1}", "r": r, "tipo": tipo, "eixo": e, "n": len(lst), "arcos": lst})
    return out


def medir_pecas(cfg):
    for p in cfg["pecas"]:
        s = p["_inst"][0]
        bb = s.BoundingBox()
        s0 = s.translate(cq.Vector(-bb.xmin, -bb.ymin, -bb.zmin))   # origem no canto da peça
        p["_s0"] = s0
        p["_tot"] = M.medidas_totais(s0)
        p["_an"] = M.analisar_step(s0) if p["tipo"] == "feita" else {"furos": [], "arcos": [], "pinos": []}
        p["_raios"] = grupos_raios(p["_an"])
        mat = (p.get("material") or "").upper().split()[0] if p.get("material") else ""
        p["_massa"] = s.Volume() / 1000 * B.DENSIDADE[mat] if mat in B.DENSIDADE else None


def medidas_json(cfg, pasta):
    out = {}
    for p in cfg["pecas"]:
        t = p["_tot"]
        out[p["nome"]] = {
            "totais": {"C": round(t["x"], 3), "L": round(t["y"], 3), "A": round(t["z"], 3)},
            "massa": round(p["_massa"], 2) if p["_massa"] else None,
            "furos": [{"id": h["id"], "d": round(h["d"], 3), "eixo": h["eixo"],
                       "pos": [round(float(v), 3) for v in h["pos"]], "prof": round(h["prof"], 3),
                       "passante": bool(h["passante"])} for h in p["_an"]["furos"]],
            "raios": [{"id": r["id"], "r": r["r"], "tipo": r["tipo"], "eixo": r["eixo"], "n": r["n"]} for r in p["_raios"]],
            "pinos": [{"d": round(q["d"], 3), "eixo": q["eixo"]} for q in p["_an"]["pinos"]],
        }
    json.dump(out, open(os.path.join(pasta, "medidas.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    # versão em texto
    L = [f"# Medidas – {cfg['codigo']} {cfg['titulo']}", "", "Origem de cada peça (0, 0, 0) = canto mínimo. Unidades em mm.", "",
         "| Item | Código | Peça | Qtd | C × L × A | Massa |", "| --- | --- | --- | --- | --- | --- |"]
    for p in cfg["pecas"]:
        t = p["_tot"]; m = f"{M.fmt(p['_massa'])} g" if p["_massa"] else "–"
        L.append(f"| {p['item']} | {p['codigo']} | {p['descricao']} | {p['qtd']} | {M.fmt(t['x'])} × {M.fmt(t['y'])} × {M.fmt(t['z'])} | {m} |")
    for p in cfg["pecas"]:
        if p["tipo"] != "feita":
            continue
        L += ["", f"## {p['codigo']} – {p['descricao']}", ""]
        if p["_an"]["furos"]:
            L += ["| Furo | Ø | X | Y | Z | Eixo | Profundidade |", "| --- | --- | --- | --- | --- | --- | --- |"]
            for h in p["_an"]["furos"]:
                L.append(f"| {h['id']} | {M.fmt(h['d'], 2)} | {M.fmt(h['pos'][0], 2)} | {M.fmt(h['pos'][1], 2)} | {M.fmt(h['pos'][2], 2)} | "
                         f"{h['eixo']} | {'passante' if h['passante'] else M.fmt(h['prof'], 2)} |")
        for r in p["_raios"]:
            L.append(f"- {r['id']}: {r['n']}× R{M.fmt(r['r'], 2)} ({r['tipo']}, eixo {r['eixo']})")
    open(os.path.join(pasta, "medidas.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    return out


# ---------------------------------------------------------------- saídas
def limpar(pasta, sub):
    d = os.path.join(pasta, sub)
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    return d


def gerar_modelo(cfg, pasta):
    d = limpar(pasta, "modelo")
    for p in cfg["pecas"]:
        for k, s in enumerate(p["_inst"]):
            cq.exporters.export(cq.Workplane().add(s), os.path.join(d, f"{p['item']}_{k}.stl"),
                                tolerance=0.05, angularTolerance=0.15)


def gerar_imagens(cfg, pasta):
    out = limpar(pasta, "imagens")
    nome = cfg["titulo"]
    mont = montagem(cfg, 0); ex = montagem(cfg, 1)
    B.imagem([(p["cor"], f) for p, f in mont], os.path.join(out, "01_montado.png"), f"{nome} – montado", zoom=1.1)
    if len(mont) > 1:
        vistos, bal = set(), []
        for p, f in ex:
            if p["item"] not in vistos:
                vistos.add(p["item"]); bal.append((p["item"], B._ancora(f)))
        B.imagem([(p["cor"], f) for p, f in ex], os.path.join(out, "02_explodido.png"), f"{nome} – vista explodida",
                 elev=15, azim=-60, baloes=bal, zoom=0.9, tam=(1200, 1300))
        B.imagem([(p["cor"], f) for p, f in mont], os.path.join(out, "04_fixacao.png"), f"{nome} – fixação",
                 elev=55, azim=-70, zoom=1.6)
    for p in cfg["pecas"]:
        if p["tipo"] == "feita":
            B.imagem([(p["cor"], p["_inst"][0])], os.path.join(out, f"03_peca_{p['codigo']}.png"),
                     f"{p['codigo']} – {p['descricao']}", elev=30, azim=-50, zoom=0.9)


def folha_conjunto(cfg, pasta, n_folhas):
    F = B.Folha()
    asm = cq.Compound.makeCompound([f for _, f in montagem(cfg, 0)])
    bb = asm.BoundingBox(); Lx, Ly, Lz = bb.xlen, bb.ylen, bb.zlen
    e = B._escala([Lx, Lz, Ly, Ly, Lx + Ly], [130, 75, 85, 120, 250])
    fx, fy = 30 + Lx * e / 2, 225
    Pf, _ = F.vista(asm, "frontal", e, fx, fy, "VISTA FRONTAL")
    F.vista(asm, "superior", e, fx, fy - Lz * e / 2 - Ly * e / 2 - 30, "VISTA SUPERIOR")
    lx = fx + Lx * e / 2 + 35 + Ly * e / 2
    Pl, _ = F.vista(asm, "lateral", e, lx, fy, "VISTA LATERAL ESQUERDA")
    yb = fy - Lz * e / 2 - 7
    F.cota(Pf((bb.xmin, 0, bb.zmin)), Pf((bb.xmax, 0, bb.zmin)), (fx, yb), esc=e)
    F.cota(Pf((bb.xmax, 0, bb.zmin)), Pf((bb.xmax, 0, bb.zmax)), (fx + Lx * e / 2 + 10, fy), ang=90, esc=e)
    F.cota(Pl((0, bb.ymax, bb.zmin)), Pl((0, bb.ymin, bb.zmin)), (lx, yb), esc=e)
    ex = montagem(cfg, 1); exc = cq.Compound.makeCompound([f for _, f in ex])
    ebb = exc.BoundingBox(); diag = max(ebb.xlen + ebb.ylen, ebb.zlen * 1.6)
    ei = min(130 / diag, 150 / (ebb.zlen + 0.5 * (ebb.xlen + ebb.ylen)) * 0.8)
    Pi, (lo, hi) = F.vista(exc, "iso", ei, 350, 200, None, ocultas=False)
    F.txt("VISTA EXPLODIDA", 350, 200 - (hi[1] - lo[1]) * ei / 2 - 12, 3.5, TA.CENTER)
    feitos = set()
    for p, f in ex:
        if p["item"] in feitos:
            continue
        feitos.add(p["item"]); a = Pi(B._ancora(f)); dx = -24 if a[0] < 350 else 24
        F.balao(a, (a[0] + dx, a[1] + 4), p["item"])
    linhas = [("ITEM", "CÓDIGO", "DESCRIÇÃO", "QTD", "MATERIAL / NORMA")]
    for p in sorted(cfg["pecas"], key=lambda q: -q["item"]):
        linhas.append((p["item"], p["codigo"], p["descricao"][:40], p["qtd"], p.get("material", "–")))
    F.tabela(230, 66, [11, 24, 76, 11, 58], linhas)
    massa = sum(p["_massa"] * p["qtd"] for p in cfg["pecas"] if p["_massa"] and p["tipo"] == "feita")
    F.carimbo(cfg, cfg["titulo"], cfg["codigo"], "Ver lista de peças", f"≈ {M.fmt(massa, 0)} g", B.esc_txt(e), f"1 / {n_folhas}")
    F.salvar(os.path.join(pasta, "folhas", f"{cfg['codigo']}_conjunto"))


VISTA_DO_EIXO = {"Z": "superior", "Y": "frontal", "X": "lateral"}
PLANO = {"superior": (0, 1), "frontal": (0, 2), "lateral": (1, 2)}


def _ponto_no_arco(s, arco, r):
    i = "XYZ".index(arco["eixo"]); k = [j for j in range(3) if j != i]
    c = np.array(arco["centro"], float)
    melhor = None
    casca = cq.Compound.makeCompound(arco.get("faces") or s.Faces())   # distância até a face do arco
    for a in np.linspace(0, 2 * np.pi, 24, endpoint=False):
        p = c.copy(); p[k[0]] += r * np.cos(a); p[k[1]] += r * np.sin(a)
        d = casca.distance(cq.Vertex.makeVertex(*p))
        if melhor is None or d < melhor[0]:
            melhor = (d, p)
    return melhor[1]


def folha_peca(cfg, p, pasta, n, n_folhas):
    F = B.Folha(); s = p["_s0"]
    bb = s.BoundingBox(); Lx, Ly, Lz = bb.xlen, bb.ylen, bb.zlen
    an = p["_an"]; cotas = p.get("cotas", {})
    ativa = lambda k: cotas.get(k, {}).get("on")
    tol = lambda k: (" " + cotas[k]["tol"]) if cotas.get(k, {}).get("tol") else ""
    # quantas cotas de posição em cada vista (para reservar espaço)
    sel = [h for h in an["furos"] if ativa(h["id"])]
    nvis = {v: sum(1 for h in sel if VISTA_DO_EIXO[h["eixo"]] == v) for v in PLANO}
    e = B._escala([Lx, Lz, Ly, Ly, Lx + Ly], [140, 70 - 6 * nvis["frontal"], 80, 110, 230])
    fx, fy = 35 + Lx * e / 2, 222 - 8 * nvis["frontal"]
    P = {}
    P["frontal"], _ = F.vista(s, "frontal", e, fx, fy, "VISTA FRONTAL")
    ty = fy - Lz * e / 2 - Ly * e / 2 - 32 - 8 * nvis["superior"]
    P["superior"], _ = F.vista(s, "superior", e, fx, ty, "VISTA SUPERIOR")
    lx = fx + Lx * e / 2 + 40 + Ly * e / 2 + 8 * nvis["frontal"]
    P["lateral"], _ = F.vista(s, "lateral", e, lx, fy, "VISTA LATERAL ESQUERDA")
    Pf, Pl, Pt = P["frontal"], P["lateral"], P["superior"]
    yb = fy - Lz * e / 2 - 7
    F.cota(Pf((0, 0, 0)), Pf((Lx, 0, 0)), (fx, yb), esc=e, texto="<>" + tol("C"))
    F.cota(Pf((Lx, 0, 0)), Pf((Lx, 0, Lz)), (fx + Lx * e / 2 + 10, fy), ang=90, esc=e, texto="<>" + tol("A"))
    F.cota(Pl((0, Ly, 0)), Pl((0, 0, 0)), (lx, yb), esc=e, texto="<>" + tol("L"))
    F.cota(Pt((0, 0, 0)), Pt((0, Ly, 0)), (fx - Lx * e / 2 - 10, ty), ang=90, esc=e)
    o = Pt((0, 0, 0)); F.m.add_circle(o, 1.2, dxfattribs={"layer": "COTA"}); F.txt("0", o[0] - 3, o[1] - 4, 2.5, layer="COTA")
    centro_vista = {"frontal": (fx, fy, Lx * e / 2, Lz * e / 2), "superior": (fx, ty, Lx * e / 2, Ly * e / 2),
                    "lateral": (lx, fy, Ly * e / 2, Lz * e / 2)}
    pilha = {(v, d): 0 for v in PLANO for d in ("h", "v")}
    nota_n = {v: 0 for v in PLANO}
    for h in an["furos"]:
        v = VISTA_DO_EIXO[h["eixo"]]; Pv = P[v]; c = Pv(h["centro"]); r = h["d"] / 2 * e
        for dx, dy in ((1, 0), (0, 1)):
            F.m.add_line((c[0] - dx * (r + 2), c[1] - dy * (r + 2)), (c[0] + dx * (r + 2), c[1] + dy * (r + 2)),
                         dxfattribs={"layer": "CENTRO"})
        F.txt(h["id"], c[0] + r + 0.8, c[1] + r + 0.5, 2.5, layer="COTA")
        if not ativa(h["id"]):
            continue
        cx, cy, hw, hh = centro_vista[v]
        for ax in PLANO[v]:
            p0 = np.array(h["centro"], float); p0[ax] = 0.0
            a, b = Pv(p0), c
            if abs(a[0] - b[0]) < 0.01 and abs(a[1] - b[1]) < 0.01:
                continue
            if abs(a[0] - b[0]) > abs(a[1] - b[1]):        # cota horizontal, em cima da vista
                pilha[(v, "h")] += 1
                F.cota(a, b, (cx, cy + hh + 8 * pilha[(v, "h")]), esc=e, texto="<>" + tol(h["id"] + "pos"))
            else:                                           # cota vertical, à direita
                pilha[(v, "v")] += 1
                F.cota(a, b, (cx + hw + 8 * pilha[(v, "v")] + (12 if v == "frontal" else 0), cy), ang=90, esc=e,
                       texto="<>" + tol(h["id"] + "pos"))
        nota_n[v] += 1
        if c[0] >= cx:   # chamada sai pela direita, depois das cotas verticais
            q = (c[0] + r * 0.7, c[1] - r * 0.7)
            fim = (cx + hw + 8 * pilha[(v, "v")] + (12 if v == "frontal" else 0) + 14, c[1] - 4 - 5 * nota_n[v])
        else:            # sai pela esquerda, depois da cota total
            q = (c[0] - r * 0.7, c[1] - r * 0.7)
            fim = (cx - hw - 24, c[1] - 4 - 5 * nota_n[v])
        F.nota(q, fim,
               f"{h['id']}: %%c{M.fmt(h['d'], 2)}{tol(h['id'])}" + ("" if h["passante"] else f" ↧{M.fmt(h['prof'], 1)}"))
    for rg in p["_raios"]:
        if not ativa(rg["id"]):
            continue
        v = VISTA_DO_EIXO[rg["eixo"]]
        pt = _ponto_no_arco(s, rg["arcos"][0], rg["r"]); q = P[v](pt)
        nota_n[v] += 1
        F.nota(q, (q[0] + 12, q[1] + 8 + 4 * nota_n[v]),
               (f"{rg['n']}× " if rg["n"] > 1 else "") + f"R{M.fmt(rg['r'], 2)}{tol(rg['id'])}")
    if an["furos"]:
        linhas = [("FURO", "Ø", "X", "Y", "Z", "PROF.")]
        for h in an["furos"][:16]:
            linhas.append((h["id"], M.fmt(h["d"], 2) + tol(h["id"]), M.fmt(h["pos"][0], 2), M.fmt(h["pos"][1], 2),
                           M.fmt(h["pos"][2], 2), "passante" if h["passante"] else M.fmt(h["prof"], 2)))
        cols = [12, 22, 13, 13, 13, 18]; h_l = 6
        y0 = 280 - h_l * len(linhas)
        F.tabela(410 - sum(cols), y0, cols, linhas[1:][::-1] + [linhas[0]], h=h_l)
        F.txt("TABELA DE FUROS (origem = 0)", 410 - sum(cols), 282, 2.8)
        iso_y = y0 - 45
    else:
        iso_y = 230
    F.vista(s, "iso", min(e, 100 / (Lx + Ly)), 350, max(iso_y, 120), None, ocultas=False)
    notas = [n for n in p.get("notas", []) if n]
    if p.get("processo"):
        notas.insert(0, p["processo"])
    rr = [f"{r['n']}× R{M.fmt(r['r'], 2)}" if r["n"] > 1 else f"R{M.fmt(r['r'], 2)}" for r in p["_raios"] if not ativa(r["id"])]
    if rr:
        notas.append("Raios não cotados: " + ", ".join(rr) + ".")
    F.txt("NOTAS:", 232, 72 + 6 * len(notas), 3.2)
    for i, t in enumerate(notas):
        F.txt(f"{i + 1}. {t}"[:95], 232, 72 + 6 * (len(notas) - 1 - i), 2.5)
    massa = f"{M.fmt(p['_massa'])} g" if p["_massa"] else "–"
    F.carimbo(cfg, p["descricao"], p["codigo"], p["material"], massa, B.esc_txt(e), f"{n} / {n_folhas}")
    F.salvar(os.path.join(pasta, "folhas", f"{p['codigo']}_{slug(p['descricao'])}"))


def slug(t):
    import unicodedata
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()


# ---------------------------------------------------------------- entrada
def processar(pasta, so_folhas=False):
    """Lê a fonte da pasta e gera tudo. Devolve o conjunto.json atualizado."""
    arq = fonte(pasta)
    if arq is None:
        raise FileNotFoundError("Sem arquivo fonte (fonte.step ou fonte.stl) na pasta.")
    if arq.lower().endswith(".stl"):
        import trimesh
        m = trimesh.load(arq, force="mesh")
        corpos = m.split(only_watertight=False); corpos = corpos if len(corpos) > 1 else [m]
        solidos = []
        for i, c in enumerate(corpos):
            tmp = os.path.join(pasta, f"_corpo{i}.stl"); c.export(tmp)
            solidos.append((f"Corpo {i + 1}", _stl_para_solido(tmp))); os.remove(tmp)
    else:
        solidos = ler_step(arq)
    cfg = montar_cfg(agrupar(solidos), pasta)
    medir_pecas(cfg)
    if arq.lower().endswith(".stl"):          # STL: furos pela malha
        _medir_stl(cfg, arq)
    medidas_json(cfg, pasta)
    if not so_folhas:
        gerar_modelo(cfg, pasta)
        gerar_imagens(cfg, pasta)
    limpar(pasta, "folhas")
    feitas = [p for p in cfg["pecas"] if p["tipo"] == "feita"]
    total = (1 if len(cfg["pecas"]) > 1 else 0) + len(feitas)
    n = 1
    if len(cfg["pecas"]) > 1:
        folha_conjunto(cfg, pasta, total); n = 2
    for p in feitas:
        folha_peca(cfg, p, pasta, n, total); n += 1
    return ler_json(pasta, "conjunto.json")


def _stl_para_solido(caminho):
    from OCP.StlAPI import StlAPI_Reader
    from OCP.TopoDS import TopoDS_Shape
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    from OCP.TopoDS import TopoDS
    sh = TopoDS_Shape(); StlAPI_Reader().Read(sh, caminho)
    sew = BRepBuilderAPI_Sewing(1e-3); sew.Add(sh); sew.Perform()
    casca = sew.SewedShape()
    try:
        solido = BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(casca)).Solid()
        u = ShapeUpgrade_UnifySameDomain(solido, True, True, True); u.Build()
        return cq.Solid(u.Shape())
    except Exception:
        return cq.Shape.cast(casca)


def _medir_stl(cfg, arq):
    med = M.analisar_stl(arq)
    for p, m in zip(cfg["pecas"], med):
        for h in m["furos"]:
            h["centro"] = h["pos"]
        p["_an"] = {"furos": m["furos"], "arcos": [], "pinos": []}
        p["_raios"] = []
