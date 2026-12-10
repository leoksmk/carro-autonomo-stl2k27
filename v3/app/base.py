"""Funções comuns: imagens (VTK) e folhas de desenho (DXF/PDF)."""
import json, os, sys, math, tempfile
import numpy as np
import cadquery as cq
import vtk
from vtk.util.numpy_support import vtk_to_numpy
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import ezdxf
from ezdxf.enums import TextEntityAlignment as TA
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir

DENSIDADE = {"PLA": 1.24, "PETG": 1.27, "ABS": 1.04, "PA12": 1.01, "TPU": 1.21,
             "ALUMINIO": 2.70, "AÇO": 7.85, "ACO": 7.85}  # g/cm³
ESCALAS = [10, 5, 4, 3, 2, 1.5, 1, 0.5, 0.4, 0.2, 0.1]


def esc_txt(s):
    return f"{s:g}:1".replace(".", ",") if s >= 1 else f"1:{1 / s:g}".replace(".", ",")


# ---------------------------------------------------------------- imagens (VTK)
def _ator(forma, cor, tmp):
    if isinstance(forma, str):
        tmp = forma
    else:
        cq.exporters.export(cq.Workplane().add(forma), tmp, tolerance=0.05, angularTolerance=0.1)
    rd = vtk.vtkSTLReader(); rd.SetFileName(tmp); rd.Update()
    nr = vtk.vtkPolyDataNormals(); nr.SetInputConnection(rd.GetOutputPort()); nr.SetFeatureAngle(35); nr.SplittingOn()
    m = vtk.vtkPolyDataMapper(); m.SetInputConnection(nr.GetOutputPort())
    a = vtk.vtkActor(); a.SetMapper(m)
    pr = a.GetProperty(); pr.SetColor(*matplotlib.colors.to_rgb(cor)); pr.SetAmbient(0.25); pr.SetDiffuse(0.75); pr.SetSpecular(0.15)
    fe = vtk.vtkFeatureEdges(); fe.SetInputConnection(rd.GetOutputPort())
    fe.BoundaryEdgesOn(); fe.FeatureEdgesOn(); fe.SetFeatureAngle(35); fe.ManifoldEdgesOff(); fe.NonManifoldEdgesOff()
    em = vtk.vtkPolyDataMapper(); em.SetInputConnection(fe.GetOutputPort()); em.ScalarVisibilityOff()
    em.SetResolveCoincidentTopologyToPolygonOffset()
    e = vtk.vtkActor(); e.SetMapper(em); e.GetProperty().SetColor(.12, .12, .12); e.GetProperty().SetLineWidth(1.6)
    return a, e


def imagem(itens, arquivo, titulo, elev=25, azim=-55, baloes=None, zoom=1.0, tam=(1400, 1000), extra=()):
    r = vtk.vtkRenderer(); r.SetBackground(1, 1, 1)
    w = vtk.vtkRenderWindow(); w.SetOffScreenRendering(1); w.AddRenderer(r); w.SetSize(*tam); w.SetMultiSamples(8)
    for i, (cor, forma) in enumerate(list(itens) + list(extra)):
        a, e = _ator(forma, cor, os.path.join(tempfile.gettempdir(), f"_g{i}.stl")); r.AddActor(a); r.AddActor(e)
    cam = r.GetActiveCamera()
    cam.SetFocalPoint(0, 0, 0); cam.SetPosition(1, 0, 0); cam.SetViewUp(0, 0, 1)
    cam.Azimuth(azim); cam.Elevation(elev); cam.OrthogonalizeViewUp(); cam.ParallelProjectionOn()
    r.ResetCamera(); cam.Zoom(zoom); r.ResetCameraClippingRange(); w.Render()
    f = vtk.vtkWindowToImageFilter(); f.SetInput(w); f.Update()
    img = f.GetOutput(); W, H, _ = img.GetDimensions()
    arr = vtk_to_numpy(img.GetPointData().GetScalars()).reshape(H, W, -1)[::-1]
    pts = []
    if baloes:
        co = vtk.vtkCoordinate(); co.SetCoordinateSystemToWorld()
        for n, p3 in baloes:
            co.SetValue(*p3); x, y = co.GetComputedDoubleDisplayValue(r); pts.append((n, x, H - y))
    th = 90
    fig = plt.figure(figsize=(W / 200, (H + th) / 200), dpi=200)
    ax = fig.add_axes([0, 0, 1, H / (H + th)]); ax.imshow(arr); ax.axis("off")
    cx = W / 2
    for n, x, y in pts:
        dx = -170 if x < cx else 170
        ax.plot([x, x + dx], [y, y - 30], color="black", lw=1); ax.plot([x], [y], "o", color="black", ms=2.5)
        ax.text(x + dx, y - 30, str(n), fontsize=13, ha="center", va="center",
                bbox=dict(boxstyle="circle,pad=0.35", fc="white", ec="black", lw=1.2))
    fig.text(0.5, 1 - 25 / (H + th), titulo, ha="center", va="top", fontsize=13, weight="bold")
    fig.savefig(arquivo, facecolor="white"); plt.close(fig)
    from PIL import Image, ImageOps
    im = Image.open(arquivo).convert("RGB"); l, t, rr, b = ImageOps.invert(im).getbbox()
    im.crop((max(0, l - 30), max(0, t - 30), min(im.width, rr + 30), min(im.height, b + 30))).save(arquivo)


def _ancora(forma):
    bb = forma.BoundingBox(); return ((bb.xmin + bb.xmax) / 2, bb.ymin, (bb.zmin + bb.zmax) / 2)


# ---------------------------------------------------------------- folhas (DXF/PDF)
VISTAS = {"frontal": ((0, -1, 0), (1, 0, 0)), "superior": ((0, 0, 1), (1, 0, 0)),
          "lateral": ((-1, 0, 0), (0, -1, 0)), "iso": ((1, -1, 1), (1, 1, 0))}


def _u(v):
    v = np.array(v, float); return v / np.linalg.norm(v)


def proj(p, vista):
    n, x = map(_u, VISTAS[vista]); y = np.cross(n, x); p = np.array(p, float); return float(p @ x), float(p @ y)


def hlr(forma, vista):
    n, x = VISTAS[vista]
    algo = HLRBRep_Algo(); algo.Add(forma.wrapped)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*n), gp_Dir(*x)))); algo.Update(); algo.Hide()
    h = HLRBRep_HLRToShape(algo); res = {"vis": [], "hid": []}
    for k, comps in (("vis", [h.VCompound(), h.OutLineVCompound()]), ("hid", [h.HCompound()])):
        for c in comps:
            if c is None or c.IsNull():
                continue
            for e in cq.Shape.cast(c).Edges():
                pts = [e.startPoint(), e.endPoint()] if e.geomType() == "LINE" else [e.positionAt(t) for t in np.linspace(0, 1, 40)]
                res[k].append([(q.x, q.y) for q in pts])
    return res


class Folha:
    def __init__(s):
        s.doc = ezdxf.new("R2010", setup=True, units=4); s.m = s.doc.modelspace()
        for nome, cor, lt, lw in [("CONTORNO", 7, "CONTINUOUS", 50), ("OCULTA", 8, "DASHED", 25), ("CENTRO", 1, "CENTER", 18),
                                  ("COTA", 5, "CONTINUOUS", 18), ("MOLDURA", 7, "CONTINUOUS", 70), ("TEXTO", 7, "CONTINUOUS", 25)]:
            s.doc.layers.add(nome, color=cor, linetype=lt, lineweight=lw)
        s.doc.header["$LTSCALE"] = 0.5
        s.m.add_lwpolyline([(0, 0), (420, 0), (420, 297), (0, 297)], close=True, dxfattribs={"layer": "TEXTO"})
        s.m.add_lwpolyline([(20, 10), (410, 10), (410, 287), (20, 287)], close=True, dxfattribs={"layer": "MOLDURA"})

    def txt(s, t, x, y, h=3.0, al=TA.LEFT, layer="TEXTO"):
        s.m.add_text(t, height=h, dxfattribs={"layer": layer, "style": "Standard"}).set_placement((x, y), align=al)

    def vista(s, forma, vista, esc, ox, oy, rotulo=None, ocultas=True):
        r = hlr(forma, vista); a = np.array([p for pl in r["vis"] for p in pl]); lo, hi = a.min(0), a.max(0); c = (lo + hi) / 2
        T = lambda p: (ox + (p[0] - c[0]) * esc, oy + (p[1] - c[1]) * esc)
        for pl in r["vis"]:
            s.m.add_lwpolyline([T(p) for p in pl], dxfattribs={"layer": "CONTORNO"})
        if ocultas:
            for pl in r["hid"]:
                s.m.add_lwpolyline([T(p) for p in pl], dxfattribs={"layer": "OCULTA"})
        if rotulo:
            s.txt(rotulo, ox, oy - (hi[1] - lo[1]) * esc / 2 - 14, 3.5, TA.CENTER)
        return (lambda p3: T(proj(p3, vista))), (lo, hi)

    def cota(s, p1, p2, base, ang=0, esc=1, texto="<>"):
        s.m.add_linear_dim(base=base, p1=p1, p2=p2, angle=ang, dimstyle="EZDXF", text=texto,
                           override={"dimlfac": 1 / esc, "dimtxt": 3.0, "dimasz": 2.5, "dimexe": 1.5, "dimexo": 1.0,
                                     "dimgap": 1.0, "dimdsep": ord(","), "dimdec": 1, "dimzin": 8, "dimtad": 1,
                                     "dimtih": 0, "dimtoh": 0, "dimtxsty": "Standard"},
                           dxfattribs={"layer": "COTA"}).render()

    def nota(s, p, q, t):
        """Linha de chamada com texto (diâmetro, raio, observação)."""
        dirx = 1 if q[0] >= p[0] else -1
        s.m.add_line(p, q, dxfattribs={"layer": "COTA"})
        s.m.add_line(q, (q[0] + dirx * (len(t) * 1.75 + 2), q[1]), dxfattribs={"layer": "COTA"})
        s.m.add_circle(p, 0.6, dxfattribs={"layer": "COTA"})
        s.txt(t, q[0] + dirx, q[1] + 0.8, 2.8, TA.BOTTOM_LEFT if dirx > 0 else TA.BOTTOM_RIGHT, "COTA")

    def balao(s, p, q, n):
        s.m.add_line(p, q, dxfattribs={"layer": "COTA"}); s.m.add_circle(p, 0.8, dxfattribs={"layer": "COTA"})
        s.m.add_circle(q, 4.5, dxfattribs={"layer": "TEXTO"}); s.txt(str(n), q[0], q[1], 4.0, TA.MIDDLE_CENTER)

    def tabela(s, x, y, cols, linhas, h=7):
        W = sum(cols); n = len(linhas)
        for i in range(n + 1):
            s.m.add_line((x, y + i * h), (x + W, y + i * h), dxfattribs={"layer": "TEXTO"})
        cx = x
        for c in cols + [0]:
            s.m.add_line((cx, y), (cx, y + n * h), dxfattribs={"layer": "TEXTO"}); cx += c
        for i, lin in enumerate(linhas):
            cx = x
            for c, t in zip(cols, lin):
                s.txt(str(t), cx + 1.5, y + i * h + 2.2, 2.8); cx += c

    def carimbo(s, cfg, titulo, codigo, material, massa, escala, folha):
        x0, y0, W = 230, 10, 180; m = s.m
        m.add_lwpolyline([(x0, y0), (x0 + W, y0), (x0 + W, y0 + 56), (x0, y0 + 56)], close=True, dxfattribs={"layer": "MOLDURA"})
        for yy in (14, 28, 42):
            m.add_line((x0, y0 + yy), (x0 + W, y0 + yy), dxfattribs={"layer": "TEXTO"})
        for xx, ya, yb in [(60, 0, 28), (110, 0, 28), (145, 0, 42)]:
            m.add_line((x0 + xx, y0 + ya), (x0 + xx, y0 + yb), dxfattribs={"layer": "TEXTO"})
        L = lambda t, x, y: s.txt(t, x0 + x + 1.5, y0 + y + 10, 2.0)
        V = lambda t, x, y, h=3.5: s.txt(t, x0 + x + 2, y0 + y + 3, h)
        L("PROJETO", 0, 42); V(cfg["projeto"], 0, 42, 4.5)
        L("TÍTULO", 0, 28); V(titulo.upper(), 0, 28, 4.2); L("CÓDIGO", 145, 28); V(codigo, 145, 28)
        L("MATERIAL", 0, 14); V(material, 0, 14, 3.2); L("MASSA", 60, 14); V(massa, 60, 14, 3.2)
        L("ESCALA", 110, 14); V(escala, 110, 14); L("REV.", 145, 14); V(cfg["rev"], 145, 14)
        L("DESENHADO", 0, 0); V(cfg["autor"], 0, 0, 3.0); L("DATA", 60, 0); V(cfg["data"], 60, 0, 3.0)
        L("FOLHA", 110, 0); V(folha, 110, 0); L("FORMATO", 145, 0); V("A3", 145, 0)
        s.txt("Unidades em mm.  Tolerância geral: ISO 2768-m.  Quebrar cantos vivos.", 22, 13, 2.8)
        x, y = x0 - 25, y0 + 8
        m.add_lwpolyline([(x, y + 3), (x + 10, y + 1), (x + 10, y + 9), (x, y + 7)], close=True, dxfattribs={"layer": "TEXTO"})
        m.add_circle((x + 18, y + 5), 4, dxfattribs={"layer": "TEXTO"}); m.add_circle((x + 18, y + 5), 2, dxfattribs={"layer": "TEXTO"})
        s.txt("1º diedro", x + 9, y - 4, 2.5, TA.MIDDLE_CENTER)

    def salvar(s, base):
        s.doc.saveas(base + ".dxf")
        from ezdxf.addons.drawing import RenderContext, Frontend, layout, pymupdf
        from ezdxf.addons.drawing.config import Configuration, BackgroundPolicy, ColorPolicy, LinePolicy
        cfgd = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.BLACK,
                             line_policy=LinePolicy.ACCURATE, min_lineweight=0.18)
        be = pymupdf.PyMuPdfBackend(); Frontend(RenderContext(s.doc), be, config=cfgd).draw_layout(s.m)
        pg = layout.Page(420, 297, layout.Units.mm)
        open(base + ".pdf", "wb").write(be.get_pdf_bytes(pg))
        open(base + ".png", "wb").write(be.get_pixmap_bytes(pg, fmt="png", dpi=150))


def _escala(dims, limites):
    for e in ESCALAS:
        if all(d * e <= l for d, l in zip(dims, limites)):
            return e
    return ESCALAS[-1]


