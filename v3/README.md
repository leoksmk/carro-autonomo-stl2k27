# App de documentação CAD – v3

App que roda no seu computador e abre no navegador. Você sobe a montagem e ele faz o resto: mede as peças, gera imagens e folhas de desenho, monta o documento e salva tudo no PC e no GitHub.

## Abrir

**Windows:** dois cliques em `iniciar.bat`.
**Linux / Mac:** `./iniciar.sh`.

Na primeira vez ele instala as bibliotecas (alguns minutos, precisa de internet). Depois abre direto em http://localhost:8765.

Precisa ter instalado: **Python 3.10 a 3.12** (marque "Add to PATH" no instalador) e **Git** já logado na sua conta do GitHub.

## O que dá para fazer

| Onde | O quê |
| --- | --- |
| **+ Novo conjunto** | Sobe a montagem (STEP) ou peça (STL), com código (CA-02) e nome. Ele separa as peças, conta as repetidas, mede tudo e gera imagens e folhas. |
| **3D** | Gira, aproxima, vista explodida (barra), **corte** em X/Y/Z com posição ajustável, liga/desliga peças, verifica **interferência** entre peças. |
| **Peças e cotas** | Código, nome, feita/comprada, material, cor, explosão. Para cada peça feita: marque quais furos e raios ganham cota na folha e escreva a tolerância. |
| **Montagem e cabos** | Função, onde fica, situação, ordem de montagem, cabos, observações. |
| **Folhas e imagens** | Folhas A3 (PNG, PDF, DXF) e imagens, sempre atualizadas. |
| **Medidas** | C × L × A, massa, tabela de furos de cada peça. |
| **Revisões** | Histórico. Cada arquivo novo vira uma revisão. |
| **Subir nova versão do arquivo** | Troca o STEP do conjunto. O que você já preencheu (códigos, material, cotas) fica guardado pelas peças de mesmo nome. |
| **Documento** | Abre o documento completo (todos os conjuntos) para imprimir em PDF, ou baixa em Word (.docx). |
| **GitHub** | Com "Salvar sozinho" ligado, cada mudança vira um commit e vai para o GitHub. Ao abrir o app, ele baixa o que mudou em outro computador. |

## Onde ficam os dados

`v3/dados/conjuntos/<código>_<nome>/` – um conjunto por pasta:

```
fonte.step        o arquivo que você subiu
conjunto.json     tudo que você preencheu no app
medidas.json/.md  medidas calculadas
imagens/          montado, explodido, peças, fixação
folhas/           folhas A3 (DXF, PDF, PNG)
modelo/           STL de cada peça para o 3D
```

## Limites

- **STL** mede com aproximação e não tem nome de peça. Use **STEP** sempre que der (Fusion: Arquivo → Exportar → STEP).
- **Nomes:** dê nome aos componentes no CAD antes de exportar. Sem nome, as peças viram "Peça 1, 2…".
- **Tolerâncias** não são adivinhadas: você marca na aba Peças e cotas.
- **Interferência:** parafuso em furo menor que ele (rosca no plástico) aparece separado como "normal".
- **Corte** é só na tela (3D). As folhas ainda não têm vista em corte.
- **Duas pessoas** editando o mesmo conjunto em computadores diferentes ao mesmo tempo podem gerar conflito no Git. Use um computador por vez.
