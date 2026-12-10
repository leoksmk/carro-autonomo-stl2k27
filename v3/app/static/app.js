import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, c = 2) => (v == null ? "–" : (+v).toFixed(c).replace(/\.?0+$/, "").replace(".", ","));
const MATERIAIS = ["PLA", "PETG", "ABS", "PA12", "TPU", "ALUMINIO", "AÇO", "–"];

let atual = null;      // detalhe do conjunto aberto
let cfg = null;        // cópia editável do conjunto.json
let sujo = false;

// ------------------------------------------------------------------ util
function aviso(t, erro = false) {
  const a = $("#aviso"); a.textContent = t; a.className = erro ? "erro" : ""; a.hidden = false;
  clearTimeout(aviso.t); aviso.t = setTimeout(() => (a.hidden = true), erro ? 7000 : 3000);
}
function ocupado(t) { $("#ocupado").hidden = !t; if (t) $("#ocupadoTxt").textContent = t; }
async function api(url, opt = {}) {
  const r = await fetch(url, opt);
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch {} throw new Error(m); }
  return r.json();
}
function marcarSujo() { sujo = true; $("#btSalvar").textContent = "Salvar e gerar folhas •"; }

// ------------------------------------------------------------------ lista
async function carregarEstado(abrirId) {
  const e = await api("/api/estado");
  const ul = $("#listaConjuntos"); ul.innerHTML = "";
  for (const c of e.conjuntos) {
    const li = document.createElement("li");
    li.dataset.id = c.id;
    li.innerHTML = `${c.thumb ? `<img src="${c.thumb}?${Date.now()}">` : ""}<div><b>${esc(c.codigo)}</b>${esc(c.titulo)}<div class="mudo">${esc(c.situacao)}</div></div>`;
    li.onclick = () => abrir(c.id);
    if (atual && atual.id === c.id) li.classList.add("ativo");
    ul.appendChild(li);
  }
  $("#gitAuto").checked = e.git.auto;
  $("#gitAuto").disabled = $("#btGit").disabled = !e.git.repo;
  $("#gitStatus").textContent = !e.git.repo ? "Pasta fora de um repositório Git." :
    e.git.ultimo ? `Último envio ${e.git.ultimo} – ${e.git.ok ? "ok" : "com erro"}` : "Ainda não enviado nesta sessão.";
  if (abrirId) abrir(abrirId);
  else if (!atual && e.conjuntos.length) abrir(e.conjuntos[0].id);
}

async function abrir(id) {
  if (sujo && atual && atual.id !== id && !confirm("Tem mudanças não salvas. Sair mesmo assim?")) return;
  ocupado("Abrindo…");
  try { mostrar(await api(`/api/conjuntos/${id}`)); } catch (e) { aviso(e.message, true); }
  ocupado(false);
}

function mostrar(d) {
  atual = d; cfg = structuredClone(d.cfg); sujo = false;
  $("#btSalvar").textContent = "Salvar e gerar folhas";
  $("#vazio").hidden = true; $("#conjunto").hidden = false;
  $$("#listaConjuntos li").forEach((li) => li.classList.toggle("ativo", li.dataset.id === d.id));
  $("#cCodigo").textContent = cfg.codigo;
  $("#cTitulo").textContent = cfg.titulo;
  $("#cInfo").textContent = `Rev. ${cfg.rev || "01"} · ${cfg.pecas.length} tipos de peça · arquivo: ${d.fonte || "–"}`;
  montarPecas(); montarMontagem(); montarFolhas(); montarMedidas(); montarRevisoes();
  carregar3D();
}

// ------------------------------------------------------------------ peças e cotas
function montarPecas() {
  const box = $("#listaPecas"); box.innerHTML = "";
  cfg.pecas.forEach((p, i) => {
    const m = atual.medidas[p.nome] || {};
    const div = document.createElement("div"); div.className = "peca";
    const matOpts = [...new Set([...MATERIAIS, p.material])].map((x) => `<option ${x === p.material ? "selected" : ""}>${esc(x)}</option>`).join("");
    div.innerHTML = `
      <div class="peca-cab">
        <div class="num">${p.item}</div>
        <label>Código<input data-k="codigo" value="${esc(p.codigo)}"></label>
        <label>Descrição<input data-k="descricao" value="${esc(p.descricao)}"></label>
        <label>Tipo<select data-k="tipo"><option ${p.tipo === "feita" ? "selected" : ""}>feita</option><option ${p.tipo === "comprada" ? "selected" : ""}>comprada</option></select></label>
        <label>Material<select data-k="material">${matOpts}</select></label>
        <label>Cor<input type="color" data-k="cor" value="${p.cor}"></label>
        <label>Explodir Z<input type="number" step="1" data-k="explodirZ" value="${p.explodir[2]}"></label>
      </div>
      <div class="mudo">Nome no CAD: ${esc(p.nome)} · Qtd: ${p.qtd}${m.totais ? ` · ${fmt(m.totais.C, 1)} × ${fmt(m.totais.L, 1)} × ${fmt(m.totais.A, 1)} mm` : ""}${m.massa ? ` · ${fmt(m.massa, 1)} g` : ""}</div>
      ${p.tipo === "feita" ? `
      <div class="grade2">
        <label>Como é feita<input data-k="processo" value="${esc(p.processo || "")}" placeholder="Impressão 3D, camada 0,2 mm…"></label>
        <label>Detalhe importante<input data-k="detalhe" value="${esc(p.detalhe || "")}"></label>
      </div>
      <details ${i === 0 ? "open" : ""}><summary>Cotas na folha</summary>${tabelaCotas(p, m)}</details>` : ""}`;
    div.addEventListener("input", (ev) => {
      const k = ev.target.dataset.k, c = ev.target.dataset.c;
      if (k) {
        if (k === "explodirZ") p.explodir = [p.explodir[0], p.explodir[1], +ev.target.value || 0];
        else p[k] = ev.target.value;
        if (k === "tipo") montarPecas();
        if (k === "cor" || k === "explodirZ") aplicarExplodir();
      }
      if (c) {
        p.cotas = p.cotas || {};
        const o = (p.cotas[c] = p.cotas[c] || {});
        if (ev.target.type === "checkbox") o.on = ev.target.checked; else o.tol = ev.target.value.trim();
      }
      marcarSujo();
    });
    box.appendChild(div);
  });
}

function tabelaCotas(p, m) {
  const c = p.cotas || {};
  const tol = (k) => esc(c[k]?.tol || "");
  const on = (k) => (c[k]?.on ? "checked" : "");
  let h = `<table class="tab"><tr><th>Medida</th><th>Valor</th><th class="n">Na folha</th><th>Tolerância</th><th>Tolerância da posição</th></tr>`;
  const t = m.totais || {};
  for (const [k, nome] of [["C", "Comprimento (X)"], ["L", "Largura (Y)"], ["A", "Altura (Z)"]])
    h += `<tr><td>${nome}</td><td>${fmt(t[k])}</td><td>sempre</td><td><input data-c="${k}" value="${tol(k)}" placeholder="geral"></td><td></td></tr>`;
  for (const f of m.furos || [])
    h += `<tr><td>${f.id} – furo (eixo ${f.eixo})</td><td>Ø${fmt(f.d)} · X${fmt(f.pos[0])} Y${fmt(f.pos[1])} Z${fmt(f.pos[2])} · ${f.passante ? "passante" : "prof. " + fmt(f.prof)}</td>
      <td><input type="checkbox" data-c="${f.id}" ${on(f.id)}></td><td><input data-c="${f.id}" value="${tol(f.id)}" placeholder="ex.: +0,1/0"></td>
      <td><input data-c="${f.id}pos" value="${tol(f.id + "pos")}" placeholder="ex.: ±0,1"></td></tr>`;
  for (const r of m.raios || [])
    h += `<tr><td>${r.id} – raio ${r.tipo === "interno" ? "côncavo" : "arredondado"} (eixo ${r.eixo})</td><td>${r.n > 1 ? r.n + "× " : ""}R${fmt(r.r)}</td>
      <td><input type="checkbox" data-c="${r.id}" ${on(r.id)}></td><td><input data-c="${r.id}" value="${tol(r.id)}" placeholder="geral"></td><td></td></tr>`;
  return h + "</table>";
}

// ------------------------------------------------------------------ montagem
function montarMontagem() {
  $("#mFuncao").value = cfg.funcao || ""; $("#mOnde").value = cfg.onde || "";
  $("#mSituacao").value = cfg.situacao || "Projeto"; $("#mTitulo").value = cfg.titulo || "";
  $("#mOrdem").value = (cfg.ordem || []).join("\n"); $("#mObs").value = cfg.observacoes || "";
  const tb = $("#mCabos"); tb.innerHTML = "";
  (cfg.cabos || []).forEach((c, i) => {
    const tr = document.createElement("tr");
    tr.innerHTML = ["cabo", "de", "ate", "como"].map((k) => `<td><input data-k="${k}" value="${esc(c[k] || "")}"></td>`).join("") + `<td><button data-del>×</button></td>`;
    tr.oninput = (ev) => { c[ev.target.dataset.k] = ev.target.value; marcarSujo(); };
    tr.querySelector("[data-del]").onclick = () => { cfg.cabos.splice(i, 1); montarMontagem(); marcarSujo(); };
    tb.appendChild(tr);
  });
}
$("#abaMontagem").addEventListener("input", (ev) => {
  const id = ev.target.id;
  if (id === "mFuncao") cfg.funcao = ev.target.value;
  else if (id === "mOnde") cfg.onde = ev.target.value;
  else if (id === "mSituacao") cfg.situacao = ev.target.value;
  else if (id === "mTitulo") cfg.titulo = ev.target.value;
  else if (id === "mOrdem") cfg.ordem = ev.target.value.split("\n").map((s) => s.trim()).filter(Boolean);
  else if (id === "mObs") cfg.observacoes = ev.target.value;
  else return;
  marcarSujo();
});
$("#mSituacao").onchange = (ev) => { cfg.situacao = ev.target.value; marcarSujo(); };
$("#btCabo").onclick = () => { (cfg.cabos = cfg.cabos || []).push({ cabo: "", de: "", ate: "", como: "" }); montarMontagem(); marcarSujo(); };

// ------------------------------------------------------------------ folhas, medidas, revisões
function montarFolhas() {
  const v = "?" + atual.versao + Date.now();
  $("#gradeFolhas").innerHTML = atual.folhas.map((f) => `<figure><a href="${f.pdf}${v}" target="_blank"><img src="${f.png}${v}"></a>
    <figcaption><span>${esc(f.nome)}</span><span><a href="${f.pdf}" target="_blank">PDF</a> · <a href="${f.dxf}" download>DXF</a></span></figcaption></figure>`).join("");
  $("#gradeImagens").innerHTML = atual.imagens.map((u) => `<figure><a href="${u}${v}" target="_blank"><img src="${u}${v}"></a>
    <figcaption><span>${esc(u.split("/").pop())}</span><a href="${u}" download>baixar</a></figcaption></figure>`).join("");
}

function montarMedidas() {
  let h = `<table class="tab"><tr><th>Item</th><th>Código</th><th>Peça</th><th>Qtd</th><th>C × L × A (mm)</th><th>Massa</th><th>Furos</th></tr>`;
  for (const p of cfg.pecas) {
    const m = atual.medidas[p.nome] || {}; const t = m.totais || {};
    h += `<tr><td>${p.item}</td><td>${esc(p.codigo)}</td><td>${esc(p.descricao)}</td><td>${p.qtd}</td>
      <td>${fmt(t.C, 1)} × ${fmt(t.L, 1)} × ${fmt(t.A, 1)}</td><td>${m.massa ? fmt(m.massa, 1) + " g" : "–"}</td><td>${(m.furos || []).length || "–"}</td></tr>`;
  }
  h += "</table>";
  for (const p of cfg.pecas.filter((p) => p.tipo === "feita")) {
    const m = atual.medidas[p.nome] || {};
    h += `<div class="rotulo">${esc(p.codigo)} – ${esc(p.descricao)}</div>`;
    if ((m.furos || []).length) {
      h += `<table class="tab"><tr><th>Furo</th><th>Ø</th><th>X</th><th>Y</th><th>Z</th><th>Eixo</th><th>Profundidade</th></tr>` +
        m.furos.map((f) => `<tr><td>${f.id}</td><td>${fmt(f.d)}</td><td>${fmt(f.pos[0])}</td><td>${fmt(f.pos[1])}</td><td>${fmt(f.pos[2])}</td><td>${f.eixo}</td><td>${f.passante ? "passante" : fmt(f.prof)}</td></tr>`).join("") + "</table>";
    } else h += `<p class="mudo">Sem furos.</p>`;
    if ((m.raios || []).length) h += `<p class="mudo">Raios: ${m.raios.map((r) => `${r.id} ${r.n > 1 ? r.n + "× " : ""}R${fmt(r.r)}`).join(" · ")}</p>`;
  }
  $("#medidas").innerHTML = h;
}

function montarRevisoes() {
  $("#revisoes").innerHTML = [...(cfg.revisoes || [])].reverse().map((r) => `<tr><td>${esc(r.rev)}</td><td>${esc(r.data)}</td><td>${esc(r.o_que)}</td></tr>`).join("")
    || `<tr><td colspan="3" class="mudo">Sem revisões.</td></tr>`;
}

// ------------------------------------------------------------------ 3D
const cena = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 10000);
camera.up.set(0, 0, 1);
const render = new THREE.WebGLRenderer({ antialias: true, alpha: true });
render.localClippingEnabled = true;
render.setPixelRatio(window.devicePixelRatio);
$("#canvas3d").appendChild(render.domElement);
const ctrl = new OrbitControls(camera, render.domElement);
cena.add(new THREE.HemisphereLight(0xffffff, 0x888888, 1.4));
const luz = new THREE.DirectionalLight(0xffffff, 1.6); luz.position.set(1, -1.5, 2); cena.add(luz);
const plano = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
const grupo = new THREE.Group(); cena.add(grupo);
let malhas = [];      // {item, mesh, base: Vector3}
let caixa = new THREE.Box3();
const loader = new STLLoader();

function tamanho() {
  const el = $("#canvas3d"); const w = el.clientWidth, h = el.clientHeight;
  if (!w || !h) return;
  render.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix();
}
new ResizeObserver(tamanho).observe($("#canvas3d"));
(function loop() { requestAnimationFrame(loop); ctrl.update(); render.render(cena, camera); })();

async function carregar3D() {
  grupo.clear(); malhas = [];
  const v = "?" + atual.versao;
  const tarefas = [];
  for (const p of atual.modelo) {
    const peca = cfg.pecas.find((q) => q.item === p.item);
    for (const url of p.arquivos) {
      tarefas.push(loader.loadAsync(url + v).then((geo) => {
        geo.computeVertexNormals();
        const mat = new THREE.MeshStandardMaterial({ color: peca.cor, metalness: 0.1, roughness: 0.6, clippingPlanes: [], side: THREE.FrontSide });
        const dentro = new THREE.MeshBasicMaterial({ color: 0xd9534f, side: THREE.BackSide, clippingPlanes: [] }); // face interna = cor do corte
        const mesh = new THREE.Mesh(geo, mat); mesh.add(new THREE.Mesh(geo, dentro));
        const bordas = new THREE.LineSegments(new THREE.EdgesGeometry(geo, 30), new THREE.LineBasicMaterial({ color: 0x222222, clippingPlanes: [] }));
        mesh.add(bordas);
        grupo.add(mesh); malhas.push({ item: p.item, mesh });
      }));
    }
  }
  await Promise.all(tarefas);
  caixa = new THREE.Box3().setFromObject(grupo);
  listaVisiveis(); aplicarExplodir(); aplicarCorte(); vista("iso");
  tamanho();
}

function listaVisiveis() {
  $("#listaVisiveis").innerHTML = cfg.pecas.map((p) => `<label><input type="checkbox" data-item="${p.item}" checked>
    <span class="cor" style="background:${p.cor}"></span>${p.item}. ${esc(p.descricao)}${p.qtd > 1 ? " ×" + p.qtd : ""}</label>`).join("");
}
$("#listaVisiveis").onchange = (ev) => {
  const it = +ev.target.dataset.item;
  malhas.filter((m) => m.item === it).forEach((m) => (m.mesh.visible = ev.target.checked));
};

function aplicarExplodir() {
  const t = +$("#explodir").value;
  for (const m of malhas) {
    const p = cfg.pecas.find((q) => q.item === m.item);
    m.mesh.position.set(p.explodir[0] * t, p.explodir[1] * t, p.explodir[2] * t);
    m.mesh.material.color.set(p.cor);
  }
}
$("#explodir").oninput = aplicarExplodir;

function aplicarCorte() {
  const on = $("#corteOn").checked;
  const eixo = $("input[name=corteEixo]:checked").value;
  const inv = $("#corteInv").checked ? -1 : 1;
  const i = { x: 0, y: 1, z: 2 }[eixo];
  const lo = caixa.min.getComponent(i), hi = caixa.max.getComponent(i);
  const pos = lo + (hi - lo) * +$("#cortePos").value;
  const n = new THREE.Vector3(); n.setComponent(i, -inv);
  plano.normal.copy(n); plano.constant = inv * pos;
  for (const m of malhas) m.mesh.traverse((o) => { if (o.material) o.material.clippingPlanes = on ? [plano] : []; });
}
["#corteOn", "#corteInv", "#cortePos"].forEach((s) => ($(s).oninput = aplicarCorte));
$$("input[name=corteEixo]").forEach((r) => (r.onchange = aplicarCorte));

function vista(tipo) {
  const c = caixa.getCenter(new THREE.Vector3()); const r = caixa.getSize(new THREE.Vector3()).length() || 100;
  const d = { iso: [1, -1.2, 0.9], frente: [0, -1, 0.0001], cima: [0, -0.0001, 1], lado: [-1, 0, 0.0001] }[tipo];
  camera.position.set(c.x + d[0] * r * 1.4, c.y + d[1] * r * 1.4, c.z + d[2] * r * 1.4);
  ctrl.target.copy(c); camera.near = r / 100; camera.far = r * 50; camera.updateProjectionMatrix();
}
$$("[data-vista]").forEach((b) => (b.onclick = () => vista(b.dataset.vista)));

$("#btInterf").onclick = async () => {
  $("#resInterf").textContent = "Calculando…";
  malhas.forEach((m) => m.mesh.material.emissive?.set(0x000000));
  try {
    const r = await api(`/api/conjuntos/${atual.id}/interferencia`, { method: "POST" });
    const reais = r.interferencias.filter((i) => !i.rosca), rosca = r.interferencias.filter((i) => i.rosca);
    let h = reais.length ? reais.map((i) => `<div class="interf">${esc(i.a)} × ${esc(i.b)}: ${fmt(i.volume, 3)} mm³</div>`).join("") : "<div>Nenhuma interferência entre peças.</div>";
    if (rosca.length) h += `<div>${rosca.length} parafuso(s) em furo menor (rosca) – normal.</div>`;
    $("#resInterf").innerHTML = h;
    const nomes = new Set(reais.flatMap((i) => [i.a, i.b].map((n) => n.replace(/:\d+$/, "").replace(/\s+v\d+$/, ""))));
    for (const m of malhas) {
      const p = cfg.pecas.find((q) => q.item === m.item);
      if (nomes.has(p.nome)) m.mesh.material.emissive.set(0x660000);
    }
  } catch (e) { $("#resInterf").textContent = e.message; }
};

// ------------------------------------------------------------------ abas e ações
$$(".abas button").forEach((b) => (b.onclick = () => {
  $$(".abas button").forEach((x) => x.classList.toggle("ativa", x === b));
  $$(".aba").forEach((a) => (a.hidden = a.id !== b.dataset.aba));
  if (b.dataset.aba === "aba3d") tamanho();
}));

$("#btSalvar").onclick = async () => {
  ocupado("Salvando e gerando folhas…");
  try {
    mostrar(await api(`/api/conjuntos/${atual.id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cfg) }));
    aviso("Salvo. Folhas atualizadas."); carregarEstado();
  } catch (e) { aviso(e.message, true); }
  ocupado(false);
};

$("#btNovo").onclick = () => { $("#formNovo").reset(); $("#dlgNovo").showModal(); };
$("#dlgNovo").addEventListener("close", async () => {
  if ($("#dlgNovo").returnValue !== "ok") return;
  const fd = new FormData($("#formNovo"));
  ocupado("Lendo o arquivo e gerando tudo… (pode levar 1 minuto)");
  try { const d = await api("/api/conjuntos", { method: "POST", body: fd }); sujo = false; await carregarEstado(d.id); aviso("Conjunto criado."); }
  catch (e) { aviso(e.message, true); }
  ocupado(false);
});

$("#btAtualizar").onclick = () => { $("#formArquivo").reset(); $("#dlgArquivo").showModal(); };
$("#dlgArquivo").addEventListener("close", async () => {
  if ($("#dlgArquivo").returnValue !== "ok") return;
  if (sujo && !confirm("Tem mudanças não salvas que serão perdidas. Continuar?")) return;
  const fd = new FormData($("#formArquivo"));
  ocupado("Lendo a nova versão e regenerando…");
  try { mostrar(await api(`/api/conjuntos/${atual.id}/arquivo`, { method: "POST", body: fd })); aviso("Nova versão aplicada."); carregarEstado(); }
  catch (e) { aviso(e.message, true); }
  ocupado(false);
});

$("#btGit").onclick = async () => {
  ocupado("Enviando para o GitHub…");
  try { const r = await api("/api/git/sincronizar", { method: "POST" }); aviso(r.ok ? "Enviado para o GitHub." : "Erro no Git: " + r.saida, !r.ok); }
  catch (e) { aviso(e.message, true); }
  ocupado(false); carregarEstado();
};
$("#gitAuto").onchange = (ev) => api("/api/git/auto", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ auto: ev.target.checked }) });

window.addEventListener("beforeunload", (e) => { if (sujo) { e.preventDefault(); e.returnValue = ""; } });
carregarEstado();
