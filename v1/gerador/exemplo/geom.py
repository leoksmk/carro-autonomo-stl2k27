"""Exemplo: geometria do conjunto CA-01 (suporte do motor) em CadQuery. Usado para gerar os STEP de exemplo."""
import os
import cadquery as cq
import numpy as np


ZM = 15.0   # altura do eixo do motor (mm)
YH = 16.0   # posicao dos furos da abracadeira (mm, +-)

# ---------- Peca 1: suporte ----------
base = (cq.Workplane("XY").box(56, 40, 3, centered=(True, True, False))
        .edges("|Z").fillet(4)
        .faces(">Z").workplane().pushPoints([(-23, 0), (23, 0)]).hole(3.2))
cradle = cq.Workplane("XY").workplane(offset=3).box(26, 40, ZM - 3.5, centered=(True, True, False))
cradle = cradle.cut(cq.Workplane("YZ").workplane(offset=-20).center(0, ZM).circle(10.2).extrude(40))
suporte = base.union(cradle)
suporte = suporte.cut(cq.Workplane("XY").workplane(offset=ZM - 10)
                      .pushPoints([(0, YH), (0, -YH)]).circle(1.25).extrude(11))

# ---------- Peca 2: abracadeira ----------
arc = (cq.Workplane("YZ").workplane(offset=-5).center(0, ZM)
       .circle(12.5).circle(10.2).extrude(10))
arc = arc.intersect(cq.Workplane("XY").workplane(offset=ZM).box(10, 40, 20, centered=(True, True, False)))
ears = cq.Workplane("XY").workplane(offset=ZM).box(10, 40, 2.5, centered=(True, True, False))
ears = ears.cut(cq.Workplane("YZ").workplane(offset=-6).center(0, ZM).circle(10.2).extrude(12))
abracadeira = arc.union(ears)
abracadeira = abracadeira.cut(
    cq.Workplane("XY").pushPoints([(0, YH), (0, -YH)]).circle(1.6).extrude(40))

# ---------- Peca 3: motor (comprado) ----------
motor = (cq.Workplane("YZ").workplane(offset=-12.5).center(0, ZM).circle(10).extrude(25)
         .union(cq.Workplane("YZ").workplane(offset=12.5).center(0, ZM).circle(1).extrude(8))
         .union(cq.Workplane("YZ").workplane(offset=12.5).center(0, ZM).circle(3).extrude(1.5)))


def parafuso(L):
    return (cq.Workplane("XY").circle(1.5).extrude(-L)
            .union(cq.Workplane("XY").circle(2.75).extrude(3)
                   .faces(">Z").workplane().polygon(6, 2.9).cutBlind(-1.5)))


chassi = (cq.Workplane("XY").workplane(offset=-3).box(100, 70, 3, centered=(True, True, False))
          .faces(">Z").workplane().pushPoints([(-23, 0), (23, 0)]).hole(3.2))


def assembly_shapes(e=0.0):
    it = [("suporte", suporte), ("motor", motor.translate((0, 0, 1.2 * e))),
          ("abr", abracadeira.translate((0, 0, 2.2 * e)))]
    for y in (YH, -YH):
        it.append(("p4", parafuso(8).translate((0, y, ZM + 2.5 + 3.0 * e))))
    for x in (23, -23):
        it.append(("p5", parafuso(10).translate((x, 0, 3 + 0.9 * e))))
    return it
