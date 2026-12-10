"""Exemplo: folhas detalhadas (com cotas e tolerâncias) das peças do CA-01, desenhadas em código.
Para peças reais, faça o detalhamento no Fusion 360 / SolidWorks."""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import ezdxf
from ezdxf.enums import TextEntityAlignment
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir
import geom as G

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "conjuntos", "CA-01_suporte-motor", "folhas")
os.makedirs(OUT, exist_ok=True)

VIEWS = {  # normal (para o observador), eixo x da folha
    "frontal": ((0, -1, 0), (1, 0, 0)),
    "superior": ((0, 0, 1), (1, 0, 0)),
    "lateral": ((-1, 0, 0), (0, -1, 0)),
    "iso": ((1, -1, 1), (1, 1, 0)),
}


def unit(v):
    v = np.array(v, float); return v / np.linalg.norm(v)


def proj_pt(p, view):
    n, x = map(unit, VIEWS[view]); y = np.cross(n, x)
    p = np.array(p, float); return float(p @ x), float(p @ y)


def hlr(shape, view):
    n, x = VIEWS[view]
    algo = HLRBRep_Algo(); algo.Add(shape.val().wrapped if isinstance(shape, cq.Workplane) else shape.wrapped)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*n), gp_Dir(*x))))
    algo.Update(); algo.Hide()
    h = HLRBRep_HLRToShape(algo)
    res = {"vis": [], "hid": []}
    for key, comps in (("vis", [h.VCompound(), h.OutLineVCompound()]), ("hid", [h.HCompound()])):
        for c in comps:
            if c is None or c.IsNull():
                continue
            for e in cq.Shape.cast(c).Edges():
                if e.geomType() == "LINE":
                    pts = [e.startPoint(), e.endPoint()]
                else:
                    pts = [e.positionAt(t) for t in np.linspace(0, 1, 40)]
                res[key].append([(p.x, p.y) for p in pts])
    return res


def bbox2d(polys):
    a = np.array([p for pl in polys for p in pl]); return a.min(0), a.max(0)


class Sheet:
    def __init__(self):
        self.doc = ezdxf.new("R2010", setup=True, units=4)
        self.msp = self.doc.modelspace()
        for name, color, lt, lw in [("CONTORNO", 7, "CONTINUOUS", 50), ("OCULTA", 8, "DASHED", 25),
                                    ("CENTRO", 1, "CENTER", 18), ("COTA", 5, "CONTINUOUS", 18),
                                    ("MOLDURA", 7, "CONTINUOUS", 70), ("TEXTO", 7, "CONTINUOUS", 25)]:
            self.doc.layers.add(name, color=color, linetype=lt, lineweight=lw)
        self.doc.header["$LTSCALE"] = 0.5
        self.frame()

    def frame(self):
        m = self.msp
        m.add_lwpolyline([(0, 0), (420, 0), (420, 297), (0, 297)], close=True, dxfattribs={"layer": "TEXTO"})
        m.add_lwpolyline([(20, 10), (410, 10), (410, 287), (20, 287)], close=True, dxfattribs={"layer": "MOLDURA"})

    def text(self, s, x, y, h=3.0, align=TextEntityAlignment.LEFT, layer="TEXTO"):
        self.msp.add_text(s, height=h, dxfattribs={"layer": layer, "style": "Standard"}).set_placement((x, y), align=align)

    def view(self, shape, view, scale, ox, oy, label=None, hidden=True):
        r = hlr(shape, view)
        lo, hi = bbox2d(r["vis"])
        cx, cy = (lo + hi) / 2
        T = lambda p: (ox + (p[0] - cx) * scale, oy + (p[1] - cy) * scale)
        for pl in r["vis"]:
            self.msp.add_lwpolyline([T(p) for p in pl], dxfattribs={"layer": "CONTORNO"})
        if hidden:
            for pl in r["hid"]:
                self.msp.add_lwpolyline([T(p) for p in pl], dxfattribs={"layer": "OCULTA"})
        if label:
            self.text(label, ox, oy - (hi[1] - lo[1]) * scale / 2 - 12, 3.5, TextEntityAlignment.CENTER)
        # devolve funcao modelo3D -> folha
        return lambda p3: T(proj_pt(p3, view))

    def center_h(self, a, b):
        self.msp.add_line(a, b, dxfattribs={"layer": "CENTRO"})

    def dim(self, p1, p2, base, angle=0, scale=1, text="<>"):
        d = self.msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=angle, dimstyle="EZDXF", text=text,
                                    override={"dimlfac": 1 / scale, "dimtxt": 3.0, "dimasz": 2.5,
                                              "dimexe": 1.5, "dimexo": 1.0, "dimgap": 1.0,
                                              "dimdsep": ord(","), "dimdec": 1, "dimzin": 8,
                                              "dimclrd": 5, "dimclre": 5, "dimclrt": 5,
                                              "dimtad": 1, "dimtxsty": "Standard", "dimtih": 0, "dimtoh": 0},
                                    dxfattribs={"layer": "COTA"})
        d.render()

    def leader_note(self, p, q, s):
        self.msp.add_line(p, q, dxfattribs={"layer": "COTA"})
        self.msp.add_line(q, (q[0] + (len(s) * 2.1 if q[0] >= p[0] else -len(s) * 2.1), q[1]), dxfattribs={"layer": "COTA"})
        self.msp.add_circle(p, 0.6, dxfattribs={"layer": "COTA"})
        al = TextEntityAlignment.BOTTOM_LEFT if q[0] >= p[0] else TextEntityAlignment.BOTTOM_RIGHT
        self.text(s, q[0] + (1 if q[0] >= p[0] else -1), q[1] + 0.8, 3.0, al, "COTA")

    def balloon(self, p, q, n):
        self.msp.add_line(p, q, dxfattribs={"layer": "COTA"})
        self.msp.add_circle(p, 0.8, dxfattribs={"layer": "COTA"})
        self.msp.add_circle(q, 4.5, dxfattribs={"layer": "TEXTO"})
        self.text(str(n), q[0], q[1], 4.0, TextEntityAlignment.MIDDLE_CENTER)

    def table(self, x, y, cols, rows, h=7):
        """x,y = canto inferior esquerdo; rows[0] = cabecalho. Desenha de baixo para cima (padrao BOM)."""
        W = sum(cols); n = len(rows)
        for i in range(n + 1):
            self.msp.add_line((x, y + i * h), (x + W, y + i * h), dxfattribs={"layer": "TEXTO"})
        cx = x
        for c in cols + [0]:
            self.msp.add_line((cx, y), (cx, y + n * h), dxfattribs={"layer": "TEXTO"}); cx += c
        for i, r in enumerate(rows):
            yy = y + (0 if i == 0 else i) * h
            yy = y + (0 if i == 0 else i) * h
            cx = x
            for c, s in zip(cols, r):
                self.text(str(s), cx + 1.5, y + (i) * h + 2.2, 2.8 if i else 2.8)
                cx += c

    def title_block(self, titulo, codigo, material, massa, escala, folha, tol="ISO 2768-m"):
        x0, y0, W = 230, 10, 180
        m = self.msp
        rows = [  # (y, h)
        ]
        m.add_lwpolyline([(x0, y0), (x0 + W, y0), (x0 + W, y0 + 56), (x0, y0 + 56)], close=True, dxfattribs={"layer": "MOLDURA"})
        for yy in (y0 + 14, y0 + 28, y0 + 42):
            m.add_line((x0, yy), (x0 + W, yy), dxfattribs={"layer": "TEXTO"})
        for xx, ya, yb in [(x0 + 60, y0, y0 + 28), (x0 + 110, y0, y0 + 28), (x0 + 145, y0, y0 + 42)]:
            m.add_line((xx, ya), (xx, yb), dxfattribs={"layer": "TEXTO"})
        L = lambda s, x, y: self.text(s, x + 1.5, y + 10, 2.0)
        V = lambda s, x, y, h=4.0: self.text(s, x + 2, y + 3, h)
        # linha topo: projeto
        L("PROJETO", x0, y0 + 42); V("CARRO AUTÔNOMO – PROTÓTIPO", x0, y0 + 42, 4.5)
        # linha 3
        L("TÍTULO", x0, y0 + 28); V(titulo, x0, y0 + 28, 4.2)
        L("CÓDIGO", x0 + 145, y0 + 28); V(codigo, x0 + 145, y0 + 28, 3.5)
        # linha 2
        L("MATERIAL", x0, y0 + 14); V(material, x0, y0 + 14, 3.2)
        L("MASSA", x0 + 60, y0 + 14); V(massa, x0 + 60, y0 + 14, 3.2)
        L("ESCALA", x0 + 110, y0 + 14); V(escala, x0 + 110, y0 + 14, 3.5)
        L("REV.", x0 + 145, y0 + 14); V("01", x0 + 145, y0 + 14, 3.5)
        # linha 1
        L("DESENHADO", x0, y0); V("Leonardo K. S. Miwa", x0, y0, 3.0)
        L("DATA", x0 + 60, y0); V("10/12/2026", x0 + 60, y0, 3.0)
        L("FOLHA", x0 + 110, y0); V(folha, x0 + 110, y0, 3.5)
        L("FORMATO", x0 + 145, y0); V("A3", x0 + 145, y0, 3.5)
        # notas gerais + diedro (acima do carimbo, a esquerda)
        self.text("Unidades em mm.  Tolerância geral: " + tol + ".  Quebrar cantos vivos.", 22, 13, 2.8)
        self.diedro(x0 - 25, y0 + 8)

    def diedro(self, x, y):
        m = self.msp
        # simbolo 1o diedro: tronco de cone (vista lateral a esquerda, vista frontal circular a direita)
        m.add_lwpolyline([(x, y + 3), (x + 10, y + 1), (x + 10, y + 9), (x, y + 7)], close=True, dxfattribs={"layer": "TEXTO"})
        m.add_circle((x + 18, y + 5), 4, dxfattribs={"layer": "TEXTO"})
        m.add_circle((x + 18, y + 5), 2, dxfattribs={"layer": "TEXTO"})
        self.text("1º diedro", x + 9, y - 4, 2.5, TextEntityAlignment.MIDDLE_CENTER)

    def save(self, name):
        p = os.path.join(OUT, name + ".dxf")
        self.doc.saveas(p)
        from ezdxf.addons.drawing import RenderContext, Frontend, layout, pymupdf
        from ezdxf.addons.drawing.config import Configuration, BackgroundPolicy, ColorPolicy, LinePolicy
        cfg = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.BLACK,
                            line_policy=LinePolicy.ACCURATE, min_lineweight=0.18)
        be = pymupdf.PyMuPdfBackend()
        Frontend(RenderContext(self.doc), be, config=cfg).draw_layout(self.msp)
        page = layout.Page(420, 297, layout.Units.mm)
        open(os.path.join(OUT, name + ".pdf"), "wb").write(be.get_pdf_bytes(page))
        open(os.path.join(OUT, name + ".png"), "wb").write(be.get_pixmap_bytes(page, fmt="png", dpi=150))


# ===================== FOLHA 1: CONJUNTO =====================
def folha_conjunto():
    S = Sheet(); s = 2.0
    asm = cq.Compound.makeCompound([sh.val() for _, sh in G.assembly_shapes(0)])
    F = S.view(asm, "frontal", s, 95, 225, "VISTA FRONTAL")
    T = S.view(asm, "superior", s, 95, 120, "VISTA SUPERIOR")
    L = S.view(asm, "lateral", s, 250, 225, "VISTA LATERAL ESQUERDA")
    # cotas gerais
    S.dim(F((-28, 0, 0)), F((28, 0, 0)), base=(95, 182), scale=s)
    zt = G.ZM + 2.5 + 3  # topo da cabeca do parafuso
    S.dim(F((28, 0, 0)), F((28, 0, zt)), base=(185, 225), angle=90, scale=s)
    S.dim(F((28, 0, 0)), F((28, 0, G.ZM)), base=(175, 225), angle=90, scale=s)
    S.dim(T((-23, 0, 0)), T((23, 0, 0)), base=(95, 158), scale=s)
    S.dim(L((0, 20, 0)), L((0, -20, 0)), base=(250, 182), scale=s)
    # explodida isometrica com baloes
    E = 22
    ex = cq.Compound.makeCompound([sh.val() for _, sh in G.assembly_shapes(E)])
    I = S.view(ex, "iso", 1.45, 345, 205, None, hidden=False)
    S.text("VISTA EXPLODIDA", 345, 120, 3.5, TextEntityAlignment.CENTER)
    S.balloon(I((-24, -14, 2)), (I((-24, -14, 2))[0] - 22, I((-24, -14, 2))[1] - 8), 1)
    p = I((0, -G.YH, G.ZM + 2.2 * E + 2.5)); S.balloon(p, (p[0] - 28, p[1] + 2), 2)
    p = I((-12.5, -7, G.ZM + 1.2 * E + 7)); S.balloon(p, (p[0] - 26, p[1] + 2), 3)
    p = I((0, G.YH, G.ZM + 2.5 + 3 * E + 3)); S.balloon(p, (p[0] + 22, p[1] + 8), 4)
    p = I((23, 0, 3 + 0.9 * E + 3)); S.balloon(p, (p[0] + 24, p[1] + 6), 5)
    # lista de pecas sobre o carimbo
    rows = [("ITEM", "CÓDIGO", "DESCRIÇÃO", "QTD", "MATERIAL / NORMA"),
            ("5", "–", "Parafuso Allen M3×10 + porca M3", "2", "ISO 4762 / ISO 4032 – 8.8"),
            ("4", "–", "Parafuso Allen M3×8", "2", "ISO 4762 – 8.8"),
            ("3", "–", "Motor DC %%c20×25 (comprado)", "1", "–"),
            ("2", "CA-01-002", "Abraçadeira do motor", "1", "PETG"),
            ("1", "CA-01-001", "Suporte do motor", "1", "PETG")]
    # cabecalho embaixo (padrao de lista sobre carimbo): inverte para cabecalho na base
    S.table(230, 66, [11, 24, 76, 11, 58], rows, h=7)
    S.title_block("CONJUNTO SUPORTE DO MOTOR", "CA-01-000", "Ver lista de peças", "≈ 20 g",
                  "2:1", "1 / 3")
    S.save("CA-01-000_conjunto_suporte_motor")


# ===================== FOLHA 2: SUPORTE =====================
def folha_suporte():
    S = Sheet(); s = 2.0; P = G.suporte
    F = S.view(P, "frontal", s, 110, 225, "VISTA FRONTAL")
    T = S.view(P, "superior", s, 110, 120, "VISTA SUPERIOR")
    L = S.view(P, "lateral", s, 270, 225, "VISTA LATERAL ESQUERDA")
    I = S.view(P, "iso", 1.3, 345, 125, None, hidden=False)
    zc = G.ZM - 0.5
    # frontal
    S.dim(F((-28, 0, 0)), F((28, 0, 0)), base=(110, 205), scale=s)
    S.dim(F((-13, 0, zc)), F((13, 0, zc)), base=(110, 247), scale=s)
    S.dim(F((28, 0, 0)), F((28, 0, 3)), base=(178, 225), angle=90, scale=s)
    S.dim(F((13, 0, 0)), F((13, 0, zc)), base=(190, 225), angle=90, scale=s)
    # lateral (berco)
    S.dim(L((0, 20, 0)), L((0, -20, 0)), base=(270, 205), scale=s)
    S.dim(L((0, 20, 0)), L((0, 20, G.ZM)), base=(222, 225), angle=90, scale=s, text="<> ±0,1 (eixo)")
    c = L((0, 0, G.ZM)); S.center_h((c[0] - 26, c[1]), (c[0] + 26, c[1])); S.center_h((c[0], c[1] - 24), (c[0], c[1] + 6))
    q = L((0, -7.2, G.ZM - 7.2)); S.leader_note(q, (q[0] + 22, q[1] - 16), "R10,2 +0,1/0")
    # superior (furos)
    S.dim(T((-23, 0, 0)), T((23, 0, 0)), base=(110, 160), scale=s, text="<> ±0,2")
    S.dim(T((-28, -20, 0)), T((-28, 20, 0)), base=(45, 120), angle=90, scale=s)
    S.dim(T((0, -G.YH, 0)), T((0, G.YH, 0)), base=(178, 120), angle=90, scale=s, text="<> ±0,1")
    for x in (-23, 23):
        a = T((x, 0, 0)); S.center_h((a[0] - 6, a[1]), (a[0] + 6, a[1])); S.center_h((a[0], a[1] - 6), (a[0], a[1] + 6))
    for y in (-G.YH, G.YH):
        a = T((0, y, 0)); S.center_h((a[0] - 5, a[1]), (a[0] + 5, a[1])); S.center_h((a[0], a[1] - 5), (a[0], a[1] + 5))
    a = T((23, 0, 0)); S.leader_note((a[0] + 2.2, a[1] + 2.2), (a[0] + 18, a[1] + 22), "2× %%c3,2 passante")
    a = T((0, -G.YH, 0)); S.leader_note((a[0] + 1.8, a[1] - 1.8), (a[0] + 30, a[1] - 26), "2× %%c2,5 ↧10 (rosca no plástico M3)")
    a = T((-28, -20, 0)); S.leader_note((a[0] + 1.2, a[1] + 1.2), (a[0] - 6, a[1] - 14), "4× R4")
    S.text("NOTAS:", 300, 92, 3.2)
    S.text("1. Impressão 3D FDM, camada 0,2 mm, 4 paredes, 40% preench.", 300, 86, 2.6)
    S.text("2. Topo do berço 0,5 mm abaixo do eixo do motor (aperto).", 300, 81, 2.6)
    S.text("3. Imprimir com a base apoiada na mesa.", 300, 76, 2.6)
    S.text("4. Imprimir 1 peça de teste e conferir o encaixe do motor.", 300, 71, 2.6)
    S.title_block("SUPORTE DO MOTOR", "CA-01-001", "PETG", "18,4 g", "2:1", "2 / 3")
    S.save("CA-01-001_suporte")


# ===================== FOLHA 3: ABRACADEIRA =====================
def folha_abracadeira():
    S = Sheet(); s = 3.0; P = G.abracadeira
    F = S.view(P, "frontal", s, 75, 215, "VISTA FRONTAL")
    T = S.view(P, "superior", s, 75, 105, "VISTA SUPERIOR")
    L = S.view(P, "lateral", s, 225, 215, "VISTA LATERAL ESQUERDA")
    I = S.view(P, "iso", 2.2, 345, 125, None, hidden=False)
    z0, zt = G.ZM, G.ZM + 12.5
    S.dim(L((0, 20, z0)), L((0, -20, z0)), base=(225, 250), scale=s)
    S.dim(L((0, G.YH, z0)), L((0, -G.YH, z0)), base=(225, 242), scale=s, text="<> ±0,1")
    S.dim(L((0, -20, z0)), L((0, -20, z0 + 2.5)), base=(150, 215), angle=90, scale=s)
    S.dim(L((0, -20, z0)), L((0, -20, zt)), base=(140, 215), angle=90, scale=s)
    c = L((0, 0, z0)); S.center_h((c[0] - 70, c[1]), (c[0] + 70, c[1])); S.center_h((c[0], c[1] - 4), (c[0], c[1] + 44))
    q = L((0, 7.2, z0 + 7.2)); S.leader_note(q, (q[0] - 42, q[1] + 30), "R10,2 +0,1/0")
    q = L((0, -8.84, z0 + 8.84)); S.leader_note(q, (q[0] + 30, q[1] + 22), "R12,5")
    S.dim(F((-5, 0, zt)), F((5, 0, zt)), base=(75, 247), scale=s)
    for y in (-G.YH, G.YH):
        a = T((0, y, 0)); S.center_h((a[0] - 9, a[1]), (a[0] + 9, a[1])); S.center_h((a[0], a[1] - 7), (a[0], a[1] + 7))
    a = T((0, G.YH, 0)); S.leader_note((a[0] + 3.4, a[1] + 3.4), (a[0] + 26, a[1] + 14), "2× %%c3,2 passante")
    S.text("NOTAS:", 300, 85, 3.2)
    S.text("1. Impressão 3D FDM com as abas apoiadas na mesa.", 300, 79, 2.6)
    S.text("2. Raio interno 0,2 mm maior que o motor (%%c20).", 300, 74, 2.6)
    S.title_block("ABRAÇADEIRA DO MOTOR", "CA-01-002", "PETG", "1,5 g", "3:1", "3 / 3")
    S.save("CA-01-002_abracadeira")


folha_suporte(); folha_abracadeira()
print(sorted(os.listdir(OUT)))
