# WebAssis

Busca para a web do ecossistema AssisScript: indexa páginas **HTDL** e mostra
os resultados numa página HTDL + **FluxStyle** que abre no
[AssisBrowser](https://github.com/Vibe-O-Coder/AssisBrowser). É escrita em
AssisScript. A meta: bonita como o Google, privada como o DuckDuckGo.

> **Estado: 0.1.0.** Busca local: indexa as páginas `.htdl` de uma pasta do
> seu computador e responde consultas no terminal e numa página de resultados.
> Ainda sem servidor, sem rastreador da web e sem integração com a barra do
> navegador. O plano está em [docs/ARQUITETURA.md](docs/ARQUITETURA.md).

![Página inicial da WebAssis no AssisBrowser](docs/imagens/inicio.png)

![Resultados no AssisBrowser](docs/imagens/busca.png)

## Privacidade

- Nada sai do computador: a WebAssis não abre conexões de rede.
- Nenhuma consulta é guardada. Não há histórico, cookies nem registro de buscas.
  A única cópia da consulta fica na página de resultados que você pediu
  (`busca.htdl`); com `--texto` nem ela é gravada.
- As páginas geradas não têm scripts, contadores nem recursos externos.
- Os links dos resultados apontam direto para as páginas, sem redirecionamento.

## Usar

Precisa do compilador [AssisScript](https://github.com/Vibe-O-Coder/AssisScript)
(`make -B bin/assis` no checkout).

```sh
python3 tools/construir.py                               # gera ./webassis
python3 tools/construir.py --windows                     # gera webassis.exe
./webassis indexar exemplos/corpus                       # cria exemplos/corpus/.webassis/
./webassis buscar exemplos/corpus "navegador privado"    # terminal + .webassis/busca.htdl
./webassis buscar exemplos/corpus "pão de queijo" --texto
./webassis buscar exemplos/corpus htdl --pagina 2
./webassis inicio exemplos/corpus                        # .webassis/inicio.htdl
assisbrowser exemplos/corpus/.webassis/busca.htdl --janela
```

`indexar` percorre a pasta e as subpastas (até 16 níveis, até 4.096 páginas),
pulando nomes que começam com `.`. Página HTDL inválida é ignorada com aviso.
Cada `indexar` refaz o índice e o publica com troca atômica.

`buscar` procura páginas com todas as palavras. Se nenhuma tiver todas, mostra
as que têm pelo menos uma e avisa. Maiúsculas e minúsculas são iguais, inclusive
em letras acentuadas Latin-1 (`PÃO` acha `pão`). A ordem vem da frequência dos
termos no texto e de um bônus para cada termo que aparece no título. São 10
resultados por página, até 256 no total.

## Organização

| Caminho | O quê |
| --- | --- |
| `webassis.assis` | programa: comandos `indexar`, `buscar`, `inicio` |
| `motor/corpus.assis` | lista as páginas `.htdl` e extrai título e texto (`std/htdlsearch`) |
| `motor/indice.assis` | índice (`std/searchindex`, formato ASIX 1), catálogo e busca |
| `motor/termos.assis` | termos da consulta, caixa, onde aparecem no texto |
| `motor/pagina.assis` | páginas HTDL 0.2 de início e de resultados e a folha FluxStyle |
| `exemplos/corpus/` | pequena web de exemplo |
| `tools/construir.py` | compila com o `ASSIS_PATH` certo |
| `tests/test-webassis.py` | testes ponta a ponta |

Os dados ficam em `<pasta>/.webassis/`: `indice.asix` (índice invertido),
`catalogo.tsv` (número, caminho e título de cada página) e as páginas geradas
`inicio.htdl`/`busca.htdl` com as folhas `inicio.fs`/`busca.fs`.

## Testes

```sh
python3 tests/test-webassis.py
```

O teste acha o AssisScript (`ASSISSCRIPT_ROOT`, `.assisscript` ou
`../AssisScript`) e o HTDL (`HTDL_ROOT`, `.htdl` ou `../Hypertext-Div-Language-HTDL-`).
A CI também compila o AssisBrowser e desenha as páginas geradas em PNG.
Este repositório usa objetos git SHA-256; por isso a CI faz o checkout à mão.
