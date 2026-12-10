"""
App local de documentação CAD.

    python servidor.py            abre em http://localhost:8765

Os dados ficam em v3/dados (no seu computador). Se a pasta estiver dentro de um
repositório Git, o app também salva as mudanças no GitHub (commit + push).
"""
import glob, json, os, re, shutil, subprocess, sys, threading, webbrowser
from datetime import date, datetime

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.concurrency import run_in_threadpool

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import gerador as G
import documento as D

RAIZ_V3 = os.path.dirname(AQUI)
DADOS = os.environ.get("CAD_DADOS", os.path.join(RAIZ_V3, "dados"))
CONJ = os.path.join(DADOS, "conjuntos")
CONFIG = os.path.join(RAIZ_V3, "config.json")
os.makedirs(CONJ, exist_ok=True)
TRAVA = threading.Lock()          # uma geração por vez

app = FastAPI(title="Documentação CAD")


# ---------------------------------------------------------------- config / git
def config():
    padrao = {"git_auto": True}
    return {**padrao, **(json.load(open(CONFIG, encoding="utf-8")) if os.path.exists(CONFIG) else {})}


def raiz_git():
    d = DADOS
    while True:
        if os.path.isdir(os.path.join(d, ".git")):
            return d
        pai = os.path.dirname(d)
        if pai == d:
            return None
        d = pai


GIT_LOG = {"ultimo": None, "ok": None, "saida": ""}


def git(*args):
    r = subprocess.run(["git", "-C", raiz_git(), *args], capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def sincronizar(mensagem="Atualização da documentação CAD"):
    if not raiz_git():
        GIT_LOG.update(ok=False, saida="A pasta de dados não está dentro de um repositório Git.")
        return GIT_LOG
    saida = []
    git("add", "-A", RAIZ_V3)
    rc, out = git("diff", "--cached", "--quiet")
    if rc != 0:
        rc, out = git("commit", "-m", mensagem); saida.append(out)
    rc1, out = git("pull", "--rebase", "--autostash"); saida.append(out)
    rc2, out = git("push"); saida.append(out)
    GIT_LOG.update(ultimo=datetime.now().strftime("%d/%m %H:%M"), ok=(rc1 == 0 and rc2 == 0), saida="\n".join(saida)[-2000:])
    return GIT_LOG


def sincronizar_depois(mensagem):
    if config()["git_auto"] and raiz_git():
        threading.Thread(target=sincronizar, args=(mensagem,), daemon=True).start()


# ---------------------------------------------------------------- conjuntos
def pasta_de(cid):
    p = os.path.join(CONJ, os.path.basename(cid))
    if not os.path.isdir(p):
        raise HTTPException(404, "Conjunto não encontrado")
    return p


def resumo(cid):
    p = os.path.join(CONJ, cid)
    cfg = G.ler_json(p, "conjunto.json")
    thumb = f"/dados/conjuntos/{cid}/imagens/01_montado.png" if os.path.exists(os.path.join(p, "imagens", "01_montado.png")) else None
    return {"id": cid, "codigo": cfg.get("codigo", ""), "titulo": cfg.get("titulo", cid),
            "situacao": cfg.get("situacao", ""), "n_pecas": len(cfg.get("pecas", [])), "thumb": thumb}


def detalhe(cid):
    p = pasta_de(cid)
    url = lambda *a: "/dados/conjuntos/" + "/".join((cid,) + a)
    cfg = G.ler_json(p, "conjunto.json")
    modelo = []
    for peca in cfg.get("pecas", []):
        arqs = sorted(glob.glob(os.path.join(p, "modelo", f"{peca['item']}_*.stl")))
        modelo.append({"item": peca["item"], "nome": peca["nome"], "cor": peca["cor"], "explodir": peca["explodir"],
                       "arquivos": [url("modelo", os.path.basename(a)) for a in arqs]})
    folhas = []
    for f in sorted(glob.glob(os.path.join(p, "folhas", "*.png"))):
        b = os.path.splitext(os.path.basename(f))[0]
        folhas.append({"nome": b, "png": url("folhas", b + ".png"), "pdf": url("folhas", b + ".pdf"), "dxf": url("folhas", b + ".dxf")})
    imagens = [url("imagens", os.path.basename(f)) for f in sorted(glob.glob(os.path.join(p, "imagens", "*.png")))]
    fonte = G.fonte(p)
    return {"id": cid, "cfg": cfg, "medidas": G.ler_json(p, "medidas.json"), "modelo": modelo, "folhas": folhas,
            "imagens": imagens, "fonte": os.path.basename(fonte) if fonte else None,
            "versao": int(os.path.getmtime(os.path.join(p, "conjunto.json"))) if os.path.exists(os.path.join(p, "conjunto.json")) else 0}


def gerar(p, so_folhas=False):
    with TRAVA:
        G.processar(p, so_folhas=so_folhas)


def salvar_fonte(p, arquivo: UploadFile):
    ext = os.path.splitext(arquivo.filename)[1].lower()
    if ext not in (".step", ".stp", ".stl"):
        raise HTTPException(400, "Mande um arquivo .step, .stp ou .stl")
    for f in glob.glob(os.path.join(p, "fonte.*")):
        os.remove(f)
    with open(os.path.join(p, "fonte" + ext), "wb") as f:
        shutil.copyfileobj(arquivo.file, f)


@app.get("/api/estado")
def estado():
    ids = sorted(os.path.basename(d) for d in glob.glob(os.path.join(CONJ, "*")) if os.path.isdir(d))
    return {"conjuntos": [resumo(i) for i in ids], "git": {**GIT_LOG, "repo": bool(raiz_git()), "auto": config()["git_auto"]}}


@app.post("/api/conjuntos")
async def novo(arquivo: UploadFile = File(...), codigo: str = Form(...), titulo: str = Form(...)):
    codigo = codigo.strip().upper()
    if not re.fullmatch(r"[A-Z]{2,4}-\d{2}", codigo):
        raise HTTPException(400, "Código no formato CA-01")
    cid = f"{codigo}_{G.slug(titulo)}"
    p = os.path.join(CONJ, cid)
    if os.path.exists(p):
        raise HTTPException(400, "Já existe um conjunto com esse código e nome")
    os.makedirs(p)
    salvar_fonte(p, arquivo)
    json.dump({"codigo": f"{codigo}-000", "titulo": titulo.strip(),
               "revisoes": [{"rev": "01", "data": date.today().strftime("%d/%m/%Y"), "o_que": "Primeira versão"}]},
              open(os.path.join(p, "conjunto.json"), "w", encoding="utf-8"), ensure_ascii=False)
    try:
        await run_in_threadpool(gerar, p)
    except Exception as e:
        shutil.rmtree(p, ignore_errors=True)
        raise HTTPException(500, f"Não consegui ler o arquivo: {e}")
    sincronizar_depois(f"{codigo}: novo conjunto {titulo}")
    return detalhe(cid)


@app.get("/api/conjuntos/{cid}")
def ver(cid: str):
    return detalhe(cid)


@app.put("/api/conjuntos/{cid}")
async def salvar(cid: str, cfg: dict):
    p = pasta_de(cid)
    atual = G.ler_json(p, "conjunto.json")
    # campos que mudam a geometria das folhas/imagens
    pesado = any(a.get("explodir") != b.get("explodir") or a.get("cor") != b.get("cor") or a.get("codigo") != b.get("codigo")
                 or a.get("descricao") != b.get("descricao") or a.get("tipo") != b.get("tipo")
                 for a, b in zip(atual.get("pecas", []), cfg.get("pecas", []))) or atual.get("titulo") != cfg.get("titulo")
    json.dump(cfg, open(os.path.join(p, "conjunto.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    await run_in_threadpool(gerar, p, not pesado)
    sincronizar_depois(f"{cfg.get('codigo', cid)}: dados atualizados")
    return detalhe(cid)


@app.post("/api/conjuntos/{cid}/arquivo")
async def atualizar_arquivo(cid: str, arquivo: UploadFile = File(...), mudanca: str = Form("")):
    p = pasta_de(cid)
    reserva = {f: open(f, "rb").read() for f in glob.glob(os.path.join(p, "fonte.*"))}
    salvar_fonte(p, arquivo)
    cfg = G.ler_json(p, "conjunto.json")
    try:
        rev = f"{int(cfg.get('rev', '01')) + 1:02d}"
    except ValueError:
        rev = cfg.get("rev", "01")
    cfg["rev"] = rev
    cfg.setdefault("revisoes", []).append({"rev": rev, "data": date.today().strftime("%d/%m/%Y"),
                                           "o_que": mudanca.strip() or f"Novo arquivo: {arquivo.filename}"})
    json.dump(cfg, open(os.path.join(p, "conjunto.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    try:
        await run_in_threadpool(gerar, p)
    except Exception as e:
        for f in glob.glob(os.path.join(p, "fonte.*")):
            os.remove(f)
        for f, b in reserva.items():
            open(f, "wb").write(b)
        raise HTTPException(500, f"Não consegui ler o arquivo novo, mantive o anterior: {e}")
    sincronizar_depois(f"{cfg.get('codigo', cid)}: rev. {rev} – {mudanca or arquivo.filename}")
    return detalhe(cid)


@app.post("/api/conjuntos/{cid}/interferencia")
async def interferencia(cid: str):
    p = pasta_de(cid)

    def calcular():
        import cadquery as cq
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
        solidos = G.ler_step(G.fonte(p)) if not G.fonte(p).lower().endswith(".stl") else []
        res = []
        bbs = [s.BoundingBox() for _, s in solidos]
        for i in range(len(solidos)):
            for j in range(i + 1, len(solidos)):
                a, b = bbs[i], bbs[j]
                if a.xmax < b.xmin or b.xmax < a.xmin or a.ymax < b.ymin or b.ymax < a.ymin or a.zmax < b.zmin or b.zmax < a.zmin:
                    continue
                c = BRepAlgoAPI_Common(solidos[i][1].wrapped, solidos[j][1].wrapped)
                v = cq.Shape.cast(c.Shape()).Volume() if not c.Shape().IsNull() else 0
                if v > 1e-3:
                    ni, nj = solidos[i][0], solidos[j][0]
                    rosca = bool(G.FIXADOR.search(G.limpar_nome(ni)) or G.FIXADOR.search(G.limpar_nome(nj)))
                    res.append({"a": ni, "b": nj, "volume": round(v, 3), "rosca": rosca})
        return res
    return {"interferencias": await run_in_threadpool(calcular)}


@app.get("/api/documentacao.html", response_class=HTMLResponse)
def doc_html():
    return D.gerar_html(DADOS)


@app.get("/api/documentacao.docx")
def doc_docx():
    destino = os.path.join(DADOS, "Documentacao-CAD.docx")
    D.gerar_docx(DADOS, destino)
    return FileResponse(destino, filename="Documentacao-CAD.docx")


@app.post("/api/git/sincronizar")
async def git_sync():
    return await run_in_threadpool(sincronizar, "Sincronização manual")


@app.post("/api/git/auto")
def git_auto(valor: dict):
    c = config(); c["git_auto"] = bool(valor.get("auto"))
    json.dump(c, open(CONFIG, "w", encoding="utf-8"))
    return c


app.mount("/dados", StaticFiles(directory=DADOS), name="dados")
app.mount("/", StaticFiles(directory=os.path.join(AQUI, "static"), html=True), name="static")


if __name__ == "__main__":
    import uvicorn
    porta = int(os.environ.get("PORTA", 8765))
    if raiz_git() and config()["git_auto"]:
        print("Baixando mudanças do GitHub...")
        print(git("pull", "--rebase", "--autostash")[1])
    if "--sem-navegador" not in sys.argv:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://localhost:{porta}")).start()
    uvicorn.run(app, host="127.0.0.1", port=porta, log_level="warning")
