# Carro autônomo – protótipo

Documentação CAD do carro autônomo feito a partir de um carrinho infantil de controle remoto: cada conjunto do carro com as peças, as imagens (montado, explodido, peças e fixação) e as folhas de desenho.

Documento completo (com imagens e tabelas): [Documentação CAD – Carro autônomo](https://claude.ai/artifact/5WLs48reQ8WpXaUYwtJwxr)

## Conjuntos

| Nº | Conjunto | Onde fica no carro | Situação | Pasta |
| --- | --- | --- | --- | --- |
| 01 | Suporte do motor *(exemplo)* | Chassi, à frente do eixo traseiro | Projeto | [CA-01_suporte-motor](v1/conjuntos/CA-01_suporte-motor) |
| 02 | Suporte da webcam | Frente, no teto | A fazer | – |
| 03 | Caixa da eletrônica / computador | Centro do chassi | A fazer | – |

Situação: **A fazer** → **Projeto** (só no CAD) → **Impresso** → **Testado no carro**.

> O conjunto 01 é um exemplo para mostrar o padrão. As peças e medidas dele são ilustrativas: troque pelas reais.

## Códigos

`CA-<conjunto>-<peça>`. O conjunto inteiro termina em `000`.

- `CA-01-000` = conjunto suporte do motor
- `CA-01-001` = suporte · `CA-01-002` = abraçadeira

O mesmo código vai no nome do arquivo, na folha de desenho, na lista de peças e no documento.

## Estrutura

```
v1/
  conjuntos/
    CA-01_suporte-motor/
      conjunto.json     lista de peças, posições e explosão (entrada do gerador)
      step/             modelos 3D (exportados do Fusion / SolidWorks)
      imagens/          montado, explodido, peças, fixação (PNG)
      folhas/           folhas de desenho A3 (DXF + PDF)
  gerador/
    gerar.py            gera imagens e folhas a partir do conjunto.json
    exemplo/            scripts que criaram as peças e folhas do exemplo
```

Versões: cada versão nova vai numa pasta nova (`v1/`, `v2/`…), tudo no branch `main`.

## Como adicionar um conjunto

1. Crie a pasta `v1/conjuntos/CA-0X_nome/` com a subpasta `step/`.
2. No Fusion 360, exporte cada peça como STEP **na posição de montagem** (Arquivo → Exportar → STEP). Peças repetidas (parafusos) podem ser exportadas uma vez só.
3. Copie o `conjunto.json` do CA-01 e edite: códigos, nomes, materiais, `posicoes` (onde cada cópia fica, em mm) e `explodir` (para onde a peça vai na vista explodida, em mm).
4. Rode o gerador (ver [v1/gerador](v1/gerador)).
5. Faça as folhas detalhadas das peças no CAD e salve em `folhas/` com o código no nome.
6. Atualize a tabela de conjuntos acima e o documento.
