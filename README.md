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
v2/
  gerador/
    gerar.py            recebe a montagem STEP (ou STL) e faz tudo sozinho
    medir.py            mede peças: C × L × A, furos, raios
  exemplo/              montagem STEP e STL de teste + tudo que foi gerado deles
  conjuntos/            (coloque aqui os STEP dos conjuntos reais)
```

Versões: cada versão nova vai numa pasta nova (`v1/`, `v2/`…), tudo no branch `main`.

## App (v3) – jeito recomendado

Dois cliques em [`v3/iniciar.bat`](v3) abrem o app no navegador. Nele você sobe a montagem, vê em 3D (com corte e verificação de interferência), escolhe as cotas e tolerâncias, preenche montagem e cabos, e baixa o documento em PDF ou Word. Tudo fica salvo no PC e vai para este repositório. Detalhes: [v3/README.md](v3/README.md).

## Como adicionar um conjunto pela linha de comando (v2)

1. No Fusion 360, dê nome aos componentes (ex.: `Suporte da webcam`, `Parafuso M3x8`) e exporte a montagem inteira em STEP.
2. Coloque o arquivo em `v2/conjuntos/` e rode:
   ```
   cd v2/gerador
   python gerar.py ../conjuntos/CA-02_suporte-webcam.step --codigo CA-02 --titulo "Suporte da webcam"
   ```
3. Confira o `conjunto.json` que ele criou (material, feita/comprada) e rode de novo se mudar algo.
4. Atualize a tabela de conjuntos acima e o documento.

Detalhes, limites e STEP × STL: [v2/gerador](v2/gerador).

A `v1/` e a `v2/` são versões anteriores, guardadas como histórico.
