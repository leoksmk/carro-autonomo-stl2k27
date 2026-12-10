"""Documento completo (todos os conjuntos) em HTML e Word, montado a partir dos dados do app."""
import base64, glob, html, json, os
from datetime import date

import medir as M


def _img64(caminho):
    return "data:image/png;base64," + base64.b64encode(open(caminho, "rb").read()).decode()


def _conjuntos(dados):
    out = []
    for pasta in sorted(glob.glob(os.path.join(dados, "conjuntos", "*"))):
        f = os.path.join(pasta, "conjunto.json")
        if not os.path.exists(f):
            continue
        cfg = json.load(open(f, encoding="utf-8"))
        med = json.load(open(os.path.join(pasta, "medidas.json"), encoding="utf-8")) if os.path.exists(os.path.join(pasta, "medidas.json")) else {}
        out.append((pasta, cfg, med))
    return out


def _secoes(pasta, cfg, med):
    """Estrutura comum para HTML e Word: lista de (tipo, conteúdo)."""
    img = lambda n: os.path.join(pasta, "imagens", n)
    S = [("h2", f"{cfg['codigo']} – {cfg['titulo']}")]
    S.append(("tabela", [["Função", cfg.get("funcao") or "–"], ["Onde fica no carro", cfg.get("onde") or "–"],
                         ["Situação", cfg.get("situacao") or "–"], ["Revisão", cfg.get("rev", "01")]]))
    S.append(("h3", "1. Montado"))
    if os.path.exists(img("01_montado.png")):
        S.append(("img", img("01_montado.png")))
    if os.path.exists(img("02_explodido.png")):
        S.append(("h3", "2. Explodido"))
        S.append(("img", img("02_explodido.png")))
    linhas = [["Nº", "Código", "Peça", "Qtd", "Material", "Tipo"]]
    for p in cfg["pecas"]:
        linhas.append([str(p["item"]), p["codigo"], p["descricao"], str(p["qtd"]), p.get("material", "–"), p["tipo"]])
    S.append(("tabela_cab", linhas))
    S.append(("h3", "3. Peças"))
    for p in cfg["pecas"]:
        if p["tipo"] != "feita":
            continue
        m = med.get(p["nome"], {})
        S.append(("h4", f"{p['codigo']} – {p['descricao']}"))
        f = img(f"03_peca_{p['codigo']}.png")
        if os.path.exists(f):
            S.append(("img_peq", f))
        t = m.get("totais", {})
        S.append(("tabela", [["Material", p.get("material", "–")], ["Como é feita", p.get("processo") or "–"],
                             ["C × L × A", f"{M.fmt(t.get('C', 0))} × {M.fmt(t.get('L', 0))} × {M.fmt(t.get('A', 0))} mm" if t else "–"],
                             ["Massa", f"{M.fmt(m['massa'])} g" if m.get("massa") else "–"],
                             ["Furos", ", ".join(f"{h['id']} Ø{M.fmt(h['d'], 2)}" for h in m.get("furos", [])) or "–"],
                             ["Detalhe importante", p.get("detalhe") or "–"]]))
    S.append(("h3", "4. Fixação"))
    if os.path.exists(img("04_fixacao.png")):
        S.append(("img", img("04_fixacao.png")))
    if cfg.get("ordem"):
        S.append(("p_b", "Ordem de montagem:"))
        S.append(("lista_num", cfg["ordem"]))
    S.append(("h3", "5. Cabos"))
    cabos = [["Cabo", "Sai de", "Vai até", "Como passa / prende"]] + [[c.get("cabo", ""), c.get("de", ""), c.get("ate", ""), c.get("como", "")]
                                                                     for c in cfg.get("cabos", [])]
    S.append(("tabela_cab", cabos) if len(cabos) > 1 else ("p", "Sem cabos cadastrados."))
    S.append(("h3", "6. Folhas de desenho"))
    for f in sorted(glob.glob(os.path.join(pasta, "folhas", "*.png"))):
        S.append(("p", os.path.splitext(os.path.basename(f))[0]))
        S.append(("img", f))
    if cfg.get("observacoes"):
        S.append(("p_b", "Observações:")); S.append(("p", cfg["observacoes"]))
    if cfg.get("revisoes"):
        S.append(("h3", "Revisões"))
        S.append(("tabela_cab", [["Rev.", "Data", "O que mudou"]] + [[r.get("rev", ""), r.get("data", ""), r.get("o_que", "")]
                                                                    for r in reversed(cfg["revisoes"])]))
    return S


def gerar_html(dados, titulo="Documentação CAD – Carro autônomo"):
    css = """body{font-family:Segoe UI,Arial,sans-serif;max-width:900px;margin:30px auto;color:#1d1d1f;line-height:1.45;padding:0 16px}
    h1{font-size:26px}h2{border-top:2px solid #222;padding-top:14px;margin-top:40px}h3{margin-top:24px}
    table{border-collapse:collapse;margin:8px 0 14px;width:100%}td,th{border:1px solid #bbb;padding:5px 8px;text-align:left;font-size:14px}
    th{background:#f0efec}img{max-width:100%;border:1px solid #ddd;margin:6px 0}img.peq{max-width:420px}
    @media print{h2{page-break-before:always}img{page-break-inside:avoid}}"""
    H = [f"<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'><title>{html.escape(titulo)}</title><style>{css}</style></head><body>",
         f"<h1>{html.escape(titulo)}</h1><p>Gerado em {date.today().strftime('%d/%m/%Y')}.</p>"]
    conj = _conjuntos(dados)
    H.append("<table><tr><th>Código</th><th>Conjunto</th><th>Onde fica</th><th>Situação</th></tr>" +
             "".join(f"<tr><td>{c['codigo']}</td><td>{html.escape(c['titulo'])}</td><td>{html.escape(c.get('onde') or '–')}</td>"
                     f"<td>{c.get('situacao') or '–'}</td></tr>" for _, c, _ in conj) + "</table>")
    for pasta, cfg, med in conj:
        for tipo, v in _secoes(pasta, cfg, med):
            if tipo in ("h2", "h3", "h4"):
                H.append(f"<{tipo}>{html.escape(v)}</{tipo}>")
            elif tipo == "p":
                H.append(f"<p>{html.escape(v)}</p>")
            elif tipo == "p_b":
                H.append(f"<p><b>{html.escape(v)}</b></p>")
            elif tipo == "img":
                H.append(f"<img src='{_img64(v)}'>")
            elif tipo == "img_peq":
                H.append(f"<img class='peq' src='{_img64(v)}'>")
            elif tipo == "tabela":
                H.append("<table>" + "".join(f"<tr><th>{html.escape(a)}</th><td>{html.escape(str(b))}</td></tr>" for a, b in v) + "</table>")
            elif tipo == "tabela_cab":
                H.append("<table><tr>" + "".join(f"<th>{html.escape(c)}</th>" for c in v[0]) + "</tr>" +
                         "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>" for r in v[1:]) + "</table>")
            elif tipo == "lista_num":
                H.append("<ol>" + "".join(f"<li>{html.escape(x)}</li>" for x in v) + "</ol>")
    H.append("</body></html>")
    return "\n".join(H)


def gerar_docx(dados, destino, titulo="Documentação CAD – Carro autônomo"):
    from docx import Document
    from docx.shared import Cm, Pt
    d = Document()
    st = d.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(11)
    d.add_heading(titulo, 0)
    d.add_paragraph(f"Gerado em {date.today().strftime('%d/%m/%Y')}.")
    conj = _conjuntos(dados)

    def tabela(linhas, cab=True):
        t = d.add_table(rows=len(linhas), cols=len(linhas[0])); t.style = "Table Grid"
        for i, r in enumerate(linhas):
            for j, c in enumerate(r):
                cel = t.cell(i, j); cel.text = str(c)
                if (cab and i == 0) or (not cab and j == 0):
                    for run in cel.paragraphs[0].runs:
                        run.bold = True
        d.add_paragraph()

    tabela([["Código", "Conjunto", "Onde fica", "Situação"]] +
           [[c["codigo"], c["titulo"], c.get("onde") or "–", c.get("situacao") or "–"] for _, c, _ in conj])
    for k, (pasta, cfg, med) in enumerate(conj):
        if k:
            d.add_page_break()
        for tipo, v in _secoes(pasta, cfg, med):
            if tipo in ("h2", "h3", "h4"):
                d.add_heading(v, {"h2": 1, "h3": 2, "h4": 3}[tipo])
            elif tipo == "p":
                d.add_paragraph(v)
            elif tipo == "p_b":
                d.add_paragraph().add_run(v).bold = True
            elif tipo == "img":
                d.add_picture(v, width=Cm(16))
            elif tipo == "img_peq":
                d.add_picture(v, width=Cm(9))
            elif tipo == "tabela":
                tabela(v, cab=False)
            elif tipo == "tabela_cab":
                tabela(v)
            elif tipo == "lista_num":
                for x in v:
                    d.add_paragraph(x, style="List Number")
    d.save(destino)
