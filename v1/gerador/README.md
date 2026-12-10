# Gerador de imagens e folhas

Lê o `conjunto.json` e os arquivos STEP de um conjunto e gera, no mesmo padrão para todos os conjuntos:

| Saída | Conteúdo |
| --- | --- |
| `imagens/01_montado.png` | Conjunto montado |
| `imagens/02_explodido.png` | Vista explodida com balões numerados |
| `imagens/03_peca_<código>.png` | Cada peça feita (não as compradas) |
| `imagens/04_fixacao.png` | Vista de cima mostrando os parafusos |
| `folhas/<código>_conjunto.dxf/.pdf` | Folha A3: 3 vistas, explodida com balões, lista de peças e carimbo |
| `folhas/<código>_base.dxf/.pdf` | Com `--pecas`: folha base de cada peça (3 vistas, isométrica, cotas totais) |

**Limite:** as folhas base das peças só têm as cotas totais. Furos, raios e tolerâncias têm que ser completados no CAD. A folha do conjunto não precisa de mais nada.

## Instalar (uma vez)

```
pip install -r requirements.txt
```

## Usar

```
cd v1/gerador
python gerar.py ../conjuntos/CA-01_suporte-motor
python gerar.py ../conjuntos/CA-01_suporte-motor --pecas
```

## conjunto.json

```json
{
  "codigo": "CA-01-000", "titulo": "Conjunto suporte do motor",
  "projeto": "CARRO AUTÔNOMO – PROTÓTIPO", "autor": "Leonardo K. S. Miwa",
  "data": "10/12/2026", "rev": "01",
  "pecas": [
    { "item": 1, "codigo": "CA-01-001", "descricao": "Suporte do motor",
      "arquivo": "step/CA-01-001_suporte.step", "material": "PETG", "tipo": "feita",
      "cor": "#3b82c4", "posicoes": [[0, 0, 0]], "explodir": [0, 0, 0],
      "notas": ["Impressão 3D FDM, camada 0,2 mm."] }
  ]
}
```

- `tipo`: `feita` (tem folha e imagem própria) ou `comprada` (só entra na lista de peças).
- `posicoes`: uma entrada por cópia da peça, em mm. A quantidade na lista de peças sai daqui.
- `explodir`: deslocamento da peça na vista explodida, em mm.
- `material`: se for PLA, PETG, ABS, PA12, TPU, ALUMINIO ou AÇO, a massa é calculada sozinha.

## Exemplo

`exemplo/geom.py` cria as peças do CA-01 em código (CadQuery) e `exemplo/folhas.py` desenha as folhas detalhadas delas, com cotas e tolerâncias. Servem só de referência: peças reais são modeladas e detalhadas no Fusion 360 / SolidWorks.
