"""
Gerador automático de documentação CAD – v2

Você manda a montagem (STEP) ou as peças (STL) e ele faz o resto.

    python gerar.py montagem.step --codigo CA-01 --titulo "Suporte do motor"
    python gerar.py peca.stl

STEP (recomendado, medidas exatas):
    - separa as peças da montagem pelos nomes do Fusion / SolidWorks
    - conta as peças repetidas (parafusos etc.)
    - mede tudo: comprimento, largura, altura, furos (Ø, posição, profundidade, passante), raios, massa
    - monta a vista explodida sozinho
    - gera imagens, folha do conjunto, folha de cada peça feita (com tabela de furos) e medidas.md

STL (aproximado):
    - mede comprimento, largura, altura e furos (Ø, posição, profundidade) por cortes na malha
    - gera imagens e medidas.md (sem folha de desenho: STL não tem as arestas exatas)

Saída numa pasta com o nome do arquivo, ao lado dele. Na primeira vez ele cria o conjunto.json
com o que adivinhou (códigos, material, feita/comprada, explosão). Corrija o que precisar
nesse arquivo e rode de novo: suas correções são mantidas.
"""
import argparse, json, os, re, sys
from datetime import date
import numpy as np
import cadquery as cq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import base as B
import medir as M
from base import TA

# a primeira palavra do nome decide: "Motor DC" = comprada, "Suporte do motor" = feita
COMPRADA = re.compile(r"^\s*(parafuso|porca|arruela|screw|bolt|nut|washer|rolamento|bearing|motor|sensor|placa|pcb|"
                      r"servo|bateria|battery|webcam|camera|câmera|ímã|ima|magnet|mola|spring|M\d)", re.I)
FIXADOR = re.compile(r"^\s*(parafuso|porca|arruela|screw|bolt|nut|washer|M\d)", re.I)
CORES = ["#3b82c4", "#e08a2c", "#4caf7a", "#b65fc7", "#d9534f", "#2bb3b1", "#c9a227", "#7a8bd6"]


def limpar_nome(n):
    n = re.sub(r":\d+$", "", n or "")
    n = re.sub(r"\s*\(\d+\)$", "", n)
    n = re.sub(r"\s+v\d+$", "", n)
    return n.strip() or "Peça"


# ---------------------------------------------------------------- leitura
def ler_step(caminho):
    """Lista de (nome, solid já na posição da montagem)."""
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
    """Junta instâncias iguais. Usa o nome; se não tiver nome, usa volume + medidas."""
    tipos = {}
    for nome, s in solidos:
        chave = limpar_nome(nome)
        if chave.startswith("Peça") or chave.lower() in ("body", "corpo", "solid"):
            chave = "sig:" + "_".join(map(str, assinatura(s)))
        tipos.setdefault(chave, {"nome": limpar_nome(nome), "inst": []})["inst"].append(s)
    lista = list(tipos.values())
    # peça maior primeiro (base da montagem)
    lista.sort(key=lambda t: -t["inst"][0].Volume())
    return lista


def explosao_auto(tipos):
    """Base (maior peça feita) parada; o resto sobe em ordem de altura; fixadores vão acima do que atravessam."""
    nao_fix = [t for t in tipos if not FIXADOR.search(t["nome"])]
    base = nao_fix[0] if nao_fix else tipos[0]
    alturas = [t["inst"][0].BoundingBox().zlen for t in tipos if t is not base] or [10]
    gap = 0.9 * max(alturas) + 5
    zc = lambda t: min(i.BoundingBox().center.z for i in t["inst"])
    ordem = sorted([t for t in nao_fix if t is not base], key=zc)
    exp = {id(base): 0.0}
    for k, t in enumerate(ordem):
        exp[id(t)] = (k + 1) * gap
    for t in tipos:
        if id(t) in exp:
            continue
        # o fixador sobe junto com a peça mais alta que ele atravessa (centro dele dentro da peça, no plano)
        toca = [exp[id(o)] for o in tipos if id(o) in exp and any(_atravessa(ii.BoundingBox(), i.BoundingBox())
                                                                  for i in o["inst"] for ii in t["inst"])]
        exp[id(t)] = (max(toca) if toca else 0) + gap
    return {id(t): [0, 0, round(exp[id(t)], 1)] for t in tipos}


def _atravessa(f, p):
    cx, cy = (f.xmin + f.xmax) / 2, (f.ymin + f.ymax) / 2
    return p.xmin <= cx <= p.xmax and p.ymin <= cy <= p.ymax and f.zmin <= p.zmax and p.zmin <= f.zmax


def _sobrepoe(a, b):
    return (a.xmin <= b.xmax and b.xmin <= a.xmax and a.ymin <= b.ymax and b.ymin <= a.ymax
            and a.zmin <= b.zmax and b.zmin <= a.zmax)


def montar_cfg(tipos, pasta, args):
    arq = os.path.join(pasta, "conjunto.json")
    antigo = json.load(open(arq, encoding="utf-8")) if os.path.exists(arq) else {}
    antigas = {p["nome"]: p for p in antigo.get("pecas", [])}
    exp = explosao_auto(tipos)
    cod = args.codigo or antigo.get("codigo", "CA-00-000")[:5]
    cfg = {"codigo": f"{cod}-000", "titulo": args.titulo or antigo.get("titulo") or os.path.basename(pasta),
           "projeto": antigo.get("projeto", "CARRO AUTÔNOMO – PROTÓTIPO"),
           "autor": antigo.get("autor", "Leonardo K. S. Miwa"),
           "data": antigo.get("data", date.today().strftime("%d/%m/%Y")), "rev": antigo.get("rev", "01"), "pecas": []}
    n_feita = 0; n_cor = 0
    for k, t in enumerate(tipos):
        comprada = bool(COMPRADA.search(t["nome"]))
        if not comprada:
            n_feita += 1
        auto = {"nome": t["nome"], "item": k + 1,
                "codigo": "–" if comprada else f"{cod}-{n_feita:03d}",
                "descricao": t["nome"], "tipo": "comprada" if comprada else "feita",
                "material": "–" if comprada else "PLA",
                "cor": ("#3a3a3a" if FIXADOR.search(t["nome"]) else "#a7adb4") if comprada else CORES[n_cor % len(CORES)],
                "explodir": exp[id(t)], "notas": []}
        if not comprada:
            n_cor += 1
        p = {**auto, **{kk: v for kk, v in antigas.get(t["nome"], {}).items() if kk not in ("qtd",)}}
        p["qtd"] = len(t["inst"])
        cfg["pecas"].append(p)
        p["_inst"] = t["inst"]
    cfg["pecas"].sort(key=lambda p: p["item"])
    salvar = {**cfg, "pecas": [{k: v for k, v in p.items() if not k.startswith("_")} for p in cfg["pecas"]]}
    json.dump(salvar, open(arq, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return cfg


def montagem(cfg, fator=0.0):
    out = []
    for p in cfg["pecas"]:
        ex = cq.Vector(*p["explodir"]) * fator
        for s in p["_inst"]:
            out.append((p, s.translate(ex)))
    return out


# ---------------------------------------------------------------- medidas
def medir_pecas(cfg):
    for p in cfg["pecas"]:
        s = p["_inst"][0]
        p["_tot"] = M.medidas_totais(s)
        p["_an"] = M.analisar_step(s) if p["tipo"] == "feita" else {"furos": [], "arcos": [], "pinos": []}
        mat = (p.get("material") or "").upper().split()[0] if p.get("material") else ""
        p["_massa"] = s.Volume() / 1000 * B.DENSIDADE[mat] if mat in B.DENSIDADE else None


def resumo_raios(an):
    g = {}
    for a in an["arcos"]:
        if a["r"] < 0.3:
            continue
        g.setdefault((a["tipo"], round(a["r"], 2), a["eixo"]), 0)
        g[(a["tipo"], round(a["r"], 2), a["eixo"])] += 1
    out = []
    for (tipo, r, e), n in sorted(g.items(), key=lambda x: -x[0][1]):
        out.append(f"{n}× R{M.fmt(r, 2)} ({'côncavo' if tipo == 'interno' else 'arredondamento'}, eixo {e})"
                   if n > 1 else f"R{M.fmt(r, 2)} ({'côncavo' if tipo == 'interno' else 'arredondamento'}, eixo {e})")
    return out


def escrever_medidas(cfg, pasta):
    L = [f"# Medidas – {cfg['codigo']} {cfg['titulo']}", "",
         "Gerado automaticamente a partir do STEP. Origem de cada peça (0, 0, 0) = canto mínimo "
         "(esquerda, frente, base). Unidades em mm.", ""]
    L += ["| Item | Código | Peça | Qtd | C × L × A | Massa |", "| --- | --- | --- | --- | --- | --- |"]
    for p in cfg["pecas"]:
        t = p["_tot"]; m = f"{M.fmt(p['_massa'])} g" if p["_massa"] else "–"
        L.append(f"| {p['item']} | {p['codigo']} | {p['descricao']} | {p['qtd']} | "
                 f"{M.fmt(t['x'])} × {M.fmt(t['y'])} × {M.fmt(t['z'])} | {m} |")
    for p in cfg["pecas"]:
        if p["tipo"] != "feita":
            continue
        an = p["_an"]
        L += ["", f"## {p['codigo']} – {p['descricao']}", ""]
        if an["furos"]:
            L += ["| Furo | Ø | X | Y | Z | Eixo | Profundidade |", "| --- | --- | --- | --- | --- | --- | --- |"]
            for h in an["furos"]:
                L.append(f"| {h['id']} | {M.fmt(h['d'], 2)} | {M.fmt(h['pos'][0], 2)} | {M.fmt(h['pos'][1], 2)} | "
                         f"{M.fmt(h['pos'][2], 2)} | {h['eixo']} | {'passante' if h['passante'] else M.fmt(h['prof'], 2)} |")
        else:
            L.append("Sem furos.")
        rr = resumo_raios(an)
        if rr:
            L += ["", "Raios: " + "; ".join(rr)]
        if an["pinos"]:
            L += ["", "Pinos / ressaltos: " + "; ".join(f"Ø{M.fmt(q['d'], 2)} (eixo {q['eixo']})" for q in an["pinos"])]
    open(os.path.join(pasta, "medidas.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")


# ---------------------------------------------------------------- imagens
def gerar_imagens(cfg, pasta):
    out = os.path.join(pasta, "imagens"); os.makedirs(out, exist_ok=True)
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
    for p in cfg["pecas"]:
        if p["tipo"] == "feita":
            B.imagem([(p["cor"], p["_inst"][0])], os.path.join(out, f"03_peca_{p['codigo']}.png"),
                     f"{p['codigo']} – {p['descricao']}", elev=30, azim=-50, zoom=0.9)
    if len(mont) > 1:
        B.imagem([(p["cor"], f) for p, f in mont], os.path.join(out, "04_fixacao.png"),
                 f"{nome} – fixação", elev=55, azim=-70, zoom=1.6)


# ---------------------------------------------------------------- folhas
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


def folha_peca(cfg, p, pasta, n, n_folhas):
    F = B.Folha(); s = p["_inst"][0]
    # leva a peça para a origem (canto mínimo) para a folha
    bb0 = s.BoundingBox(); s = s.translate(cq.Vector(-bb0.xmin, -bb0.ymin, -bb0.zmin))
    bb = s.BoundingBox(); Lx, Ly, Lz = bb.xlen, bb.ylen, bb.zlen
    an = M.analisar_step(s)
    e = B._escala([Lx, Lz, Ly, Ly, Lx + Ly], [140, 70, 80, 110, 230])
    fx, fy = 35 + Lx * e / 2, 222
    P = {}
    P["frontal"], _ = F.vista(s, "frontal", e, fx, fy, "VISTA FRONTAL")
    ty = fy - Lz * e / 2 - Ly * e / 2 - 32
    P["superior"], _ = F.vista(s, "superior", e, fx, ty, "VISTA SUPERIOR")
    lx = fx + Lx * e / 2 + 40 + Ly * e / 2
    P["lateral"], _ = F.vista(s, "lateral", e, lx, fy, "VISTA LATERAL ESQUERDA")
    yb = fy - Lz * e / 2 - 7
    Pf, Pl, Pt = P["frontal"], P["lateral"], P["superior"]
    F.cota(Pf((0, 0, 0)), Pf((Lx, 0, 0)), (fx, yb), esc=e)
    F.cota(Pf((Lx, 0, 0)), Pf((Lx, 0, Lz)), (fx + Lx * e / 2 + 10, fy), ang=90, esc=e)
    F.cota(Pl((0, Ly, 0)), Pl((0, 0, 0)), (lx, yb), esc=e)
    F.cota(Pt((0, 0, 0)), Pt((0, Ly, 0)), (fx - Lx * e / 2 - 10, ty), ang=90, esc=e)
    # origem
    o = Pt((0, 0, 0)); F.m.add_circle(o, 1.2, dxfattribs={"layer": "COTA"}); F.txt("0", o[0] - 3, o[1] - 4, 2.5, layer="COTA")
    # furos: cruz de centro + etiqueta na vista do eixo
    for h in an["furos"]:
        Pv = P[VISTA_DO_EIXO[h["eixo"]]]; c = Pv(h["centro"]); r = h["d"] / 2 * e
        for dx, dy in ((1, 0), (0, 1)):
            F.m.add_line((c[0] - dx * (r + 2), c[1] - dy * (r + 2)), (c[0] + dx * (r + 2), c[1] + dy * (r + 2)),
                         dxfattribs={"layer": "CENTRO"})
        F.txt(h["id"], c[0] + r + 0.8, c[1] + r + 0.5, 2.5, layer="COTA")
    # tabela de furos (canto superior direito)
    if an["furos"]:
        linhas = [("FURO", "Ø", "X", "Y", "Z", "PROF.")]
        for h in an["furos"][:16]:
            linhas.append((h["id"], M.fmt(h["d"], 2), M.fmt(h["pos"][0], 2), M.fmt(h["pos"][1], 2),
                           M.fmt(h["pos"][2], 2), "passante" if h["passante"] else M.fmt(h["prof"], 2)))
        cols = [14, 14, 14, 14, 14, 20]; h_l = 6
        y0 = 280 - h_l * len(linhas)
        F.tabela(410 - sum(cols), y0, cols, linhas[1:][::-1] + [linhas[0]], h=h_l)  # cabeçalho em cima
        F.txt("TABELA DE FUROS (origem = 0)", 410 - sum(cols), 282, 2.8)
        iso_y = y0 - 45
    else:
        iso_y = 230
    F.vista(s, "iso", min(e, 100 / (Lx + Ly)), 350, max(iso_y, 120), None, ocultas=False)
    notas = list(p.get("notas", []))
    rr = resumo_raios(an)
    if rr:
        notas.append("Raios: " + "; ".join(rr) + ".")
    notas.append("Tolerâncias de ajuste: indicar no CAD.")
    yN = 72
    F.txt("NOTAS:", 232, yN + 6 * len(notas), 3.2)
    for i, t in enumerate(notas):
        F.txt(f"{i + 1}. {t}"[:95], 232, yN + 6 * (len(notas) - 1 - i), 2.5)
    massa = f"{M.fmt(p['_massa'])} g" if p["_massa"] else "–"
    F.carimbo(cfg, p["descricao"], p["codigo"], p["material"], massa, B.esc_txt(e), f"{n} / {n_folhas}")
    F.salvar(os.path.join(pasta, "folhas", f"{p['codigo']}_{re.sub(r'[^A-Za-z0-9]+', '-', p['descricao']).strip('-').lower()}"))


# ---------------------------------------------------------------- STL
def rodar_stl(caminho, pasta):
    import trimesh
    os.makedirs(os.path.join(pasta, "imagens"), exist_ok=True)
    m = trimesh.load(caminho, force="mesh")
    corpos = m.split(only_watertight=False)
    corpos = corpos if len(corpos) > 1 else [m]
    arqs = []
    for i, c in enumerate(corpos):
        f = os.path.join("/tmp", f"_corpo{i}.stl"); c.export(f); arqs.append(f)
    nome = os.path.splitext(os.path.basename(caminho))[0]
    B.imagem([(CORES[i % len(CORES)], f) for i, f in enumerate(arqs)], os.path.join(pasta, "imagens", "01_montado.png"), nome)
    med = M.analisar_stl(caminho)
    L = [f"# Medidas – {nome} (STL)", "",
         "Medidas aproximadas, tiradas da malha. Para medidas exatas e folha de desenho, exporte em STEP.",
         "Origem (0, 0, 0) = canto mínimo do corpo. Unidades em mm.", ""]
    for i, c in enumerate(med):
        L += [f"## Corpo {i + 1}", "", f"C × L × A: {M.fmt(c['x'])} × {M.fmt(c['y'])} × {M.fmt(c['z'])}"
              + (f" · volume {M.fmt(c['volume_mm3'] / 1000, 2)} cm³" if c["volume_mm3"] else ""), ""]
        if c["furos"]:
            L += ["| Furo | Ø | X | Y | Z | Eixo | Profundidade |", "| --- | --- | --- | --- | --- | --- | --- |"]
            for h in c["furos"]:
                L.append(f"| {h['id']} | {M.fmt(h['d'], 2)} | {M.fmt(h['pos'][0], 1)} | {M.fmt(h['pos'][1], 1)} | "
                         f"{M.fmt(h['pos'][2], 1)} | {h['eixo']} | {'passante' if h['passante'] else M.fmt(h['prof'], 1)} |")
        else:
            L.append("Nenhum furo encontrado.")
        L.append("")
    open(os.path.join(pasta, "medidas.md"), "w", encoding="utf-8").write("\n".join(L))


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arquivo", help="montagem .step/.stp ou peça .stl")
    ap.add_argument("--codigo", help="código do conjunto, ex.: CA-01")
    ap.add_argument("--titulo", help="nome do conjunto, ex.: Suporte do motor")
    ap.add_argument("--saida", help="pasta de saída (padrão: pasta com o nome do arquivo)")
    args = ap.parse_args()
    arq = os.path.abspath(args.arquivo)
    pasta = os.path.abspath(args.saida or os.path.splitext(arq)[0])
    os.makedirs(os.path.join(pasta, "folhas"), exist_ok=True)
    if arq.lower().endswith(".stl"):
        rodar_stl(arq, pasta)
        print("Pronto (STL):", pasta); return
    tipos = agrupar(ler_step(arq))
    cfg = montar_cfg(tipos, pasta, args)
    medir_pecas(cfg)
    escrever_medidas(cfg, pasta)
    gerar_imagens(cfg, pasta)
    feitas = [p for p in cfg["pecas"] if p["tipo"] == "feita"]
    total = (1 if len(cfg["pecas"]) > 1 else 0) + len(feitas)
    n = 1
    if len(cfg["pecas"]) > 1:
        folha_conjunto(cfg, pasta, total); n = 2
    for p in feitas:
        folha_peca(cfg, p, pasta, n, total); n += 1
    print("Pronto:", pasta)
    print("Confira o conjunto.json (códigos, material, feita/comprada) e rode de novo se mudar algo.")


if __name__ == "__main__":
    main()
