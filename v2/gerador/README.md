# Gerador automático – v2

Você manda o arquivo e ele faz tudo. Não precisa escrever o `conjunto.json` à mão.

```
pip install -r requirements.txt
python gerar.py montagem.step --codigo CA-01 --titulo "Suporte do motor"
python gerar.py peca.stl
```

## STEP ou STL?

| | STEP (recomendado) | STL |
| --- | --- | --- |
| Medidas totais (C × L × A) | Exatas | Exatas |
| Furos: Ø, posição, profundidade, passante ou cego | Exatos | Aproximados (cortes na malha) |
| Raios (berço, cantos arredondados) | Sim | Não |
| Separa as peças pelo nome e conta as repetidas | Sim | Só separa corpos soltos, sem nome |
| Vista explodida, lista de peças | Sim | Não |
| Folhas de desenho (DXF/PDF) | Sim | Não |

O STL é uma malha de triângulos: não tem círculo nem aresta de verdade, só aproximação. Por isso ele mede, mas não desenha folha. No Fusion 360, exportar STEP é o mesmo menu do STL: **Arquivo → Exportar → STEP**, com a montagem inteira aberta.

## O que ele faz com um STEP

1. Lê a montagem e separa as peças pelo nome dos componentes do Fusion / SolidWorks (`Parafuso M3x8:1`, `:2`… viram 1 peça com quantidade 2).
2. Decide se a peça é **feita** ou **comprada** pela primeira palavra do nome (parafuso, porca, motor, sensor, placa, webcam… = comprada).
3. Dá os códigos: `CA-01-001`, `CA-01-002`… para as feitas; o conjunto é `CA-01-000`.
4. Mede cada peça feita: C × L × A, massa (pelo material), furos e raios.
5. Monta a vista explodida: a peça maior fica parada, as outras sobem em ordem de altura e os parafusos sobem junto com a peça que atravessam.
6. Gera tudo numa pasta com o nome do arquivo:

```
montagem/
  conjunto.json   o que ele adivinhou (edite e rode de novo)
  medidas.md      todas as medidas, peça por peça, com tabela de furos
  imagens/        01_montado, 02_explodido (com balões), 03_peca_<código>, 04_fixacao
  folhas/         <código>_conjunto + uma folha por peça feita (DXF e PDF)
```

## Folha de cada peça

- Vistas frontal, superior, lateral e isométrica, no 1º diedro, com escala automática.
- Cotas totais (comprimento, largura, altura).
- Cada furo marcado na vista (F1, F2…) e uma **tabela de furos** com Ø, posição X/Y/Z a partir do canto da peça e profundidade.
- Raios nas notas, massa e material no carimbo.

## O que ele não adivinha

- **Tolerâncias.** Ele não sabe quais medidas são de encaixe. Coloque em `notas` no `conjunto.json` ou complete no CAD.
- **Material.** O padrão é PLA. Troque no `conjunto.json` (PLA, PETG, ABS, PA12, TPU, ALUMINIO, AÇO) para a massa ficar certa.
- **Nome ruim no CAD.** Componente sem nome vira "Peça 1, 2…". Dê nome aos componentes no Fusion antes de exportar.
- **Explosão errada.** Se uma peça explodir para o lado errado, mude `explodir` dela no `conjunto.json` (em mm) e rode de novo.

## Exemplo

`../exemplo/CA-01_suporte-motor.step` → `../exemplo/CA-01_suporte-motor/` (tudo gerado sozinho)
`../exemplo/CA-01-001_suporte.stl` → `../exemplo/CA-01-001_suporte/medidas.md` (mesmos furos achados pela malha)
