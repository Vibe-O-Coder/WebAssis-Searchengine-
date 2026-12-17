# WebAssis

Busca para a web do ecossistema AssisScript: indexa páginas **HTDL** e mostra
os resultados numa página HTDL + **FluxStyle** que abre no
[AssisBrowser](https://github.com/Vibe-O-Coder/AssisBrowser). É escrita em
AssisScript. A meta: bonita como o Google, privada como o DuckDuckGo.

> **Estado: 0.7.0.** Busca local: indexa as páginas `.htdl` de uma pasta do
> seu computador e responde consultas no terminal e numa página de resultados.
> A 0.2 trouxe radicais em português, busca por prefixo e ordem por BM25; a
> 0.3, busca de frase entre aspas e exclusão com `-palavra`; a 0.4, peso para
> os cabeçalhos da página (índices da 0.3 precisam de um novo `indexar`); a
> 0.5, correção de grafia ("Mostrando resultados para"); a 0.6, peso para o
> texto dos links entre as páginas (índices da 0.5 precisam de um novo `indexar`);
> a 0.7, o serviço local (`webassis servir`) que o AssisBrowser usa como busca
> padrão da barra de endereço. Ainda sem rastreador da web. O plano está em [docs/ARQUITETURA.md](docs/ARQUITETURA.md).

![Página inicial da WebAssis no AssisBrowser](docs/imagens/inicio.png)

![Resultados no AssisBrowser](docs/imagens/busca.png)

## Privacidade

- Nada sai do computador: a WebAssis não abre conexões de rede. O serviço
  local (`servir`) só escuta em `127.0.0.1`, pede uma chave aleatória que só
  quem lê `<pasta>/.webassis/servico` conhece e recusa pedidos vindos de
  páginas web (cabeçalho `Origin`) e com `Host` diferente de `127.0.0.1:<porta>`.
- Nenhuma consulta é guardada. Não há histórico, cookies nem registro de buscas.
  A única cópia da consulta fica na página de resultados que você pediu
  (`busca.htdl`); com `--texto` nem ela é gravada. O serviço local não grava
  nem mostra consultas: a página vai direto para o navegador.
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
./webassis buscar exemplos/corpus "privaci*" --texto     # prefixo
./webassis buscar exemplos/corpus '"navegador privado"' --texto   # frase
./webassis buscar exemplos/corpus "queijo -café" --texto # sem a palavra café
./webassis buscar exemplos/corpus htdl --pagina 2
./webassis inicio exemplos/corpus                        # .webassis/inicio.htdl
assisbrowser exemplos/corpus/.webassis/busca.htdl --janela
./webassis servir exemplos/corpus                        # busca da barra do AssisBrowser
assisbrowser "pão de queijo" --webassis exemplos/corpus --janela
```

## Serviço local e AssisBrowser

`webassis servir <pasta>` atende em `127.0.0.1` (porta livre, ou `--porta`)
até ser encerrado (`--por <ms>` para sozinho, útil em testes). Ele grava
`<pasta>/.webassis/servico` com `webassis-servico 1`, a porta e uma chave de
64 dígitos hex do gerador seguro do sistema, e apaga o arquivo ao parar. O
AssisBrowser aberto com `--webassis <pasta>` lê esse arquivo: texto digitado
na barra que não parece endereço vira busca na WebAssis, e os links dos
resultados abrem as páginas do corpus. Rotas, só `GET` e sem corpo, com
`X-WebAssis-Key`:

| Rota | Resposta |
| --- | --- |
| `/v1/busca?q=<consulta>&p=<página>` | página de resultados (`text/htdl`), a mesma do `buscar` |
| `/v1/inicio` | página inicial (`text/htdl`) |
| `/v1/folha.fs` | folha FluxStyle das duas (`text/fluxstyle`) |

Erros: 403 sem a chave certa ou com `Origin`, 400 para `Host` errado ou
consulta inválida, 404 para outra rota, 405 para outro método, 431 para
cabeçalho acima de 4 KiB, 503 se o índice sumiu. O índice é aberto de novo a
cada pedido, então um `indexar` com o serviço rodando já vale na próxima busca.

`indexar` percorre a pasta e as subpastas (até 16 níveis, até 4.096 páginas),
pulando nomes que começam com `.`. Página HTDL inválida é ignorada com aviso.
Cada `indexar` refaz o índice e o publica com troca atômica.

`buscar` compara radicais, não palavras exatas: plural, gênero, maiúsculas e
acentos Latin-1 não importam (`navegadores` acha `navegador`, `cafe` acha
`Café`, `PÃO` acha `pão`). A busca vai em até quatro etapas:

1. páginas com todas as palavras;
2. se nenhuma tiver, palavras parecidas, cujo radical começa com o digitado
   (`privado` acha `privacidade`), com aviso;
3. se ainda nada e uma palavra não está em nenhuma página, a grafia é
   corrigida pela palavra do corpus mais comum a uma letra de distância (duas,
   em palavras de 8 letras ou mais): `navgador` mostra resultados para
   `navegador`. Palavras de até 3 letras, entre aspas ou com `*` não mudam;
4. se ainda nada, páginas com pelo menos uma palavra, com aviso.

Na consulta:

- `palavra*` pede prefixo de propósito: `privaci*` acha `privacidade` e
  `Privacidade`.
- `"duas palavras"` (aspas retas ou curvas) exige as palavras seguidas, nessa
  ordem, ainda pelo radical: `"navegadores privados"` acha `navegador privado`.
  Uma palavra sozinha entre aspas não busca parecidas.
- `-palavra` tira as páginas que têm a palavra, em todas as etapas. O hífen
  precisa vir depois de espaço: `e-mail` continua sendo `e mail`.

A ordem é BM25 (palavra rara pesa mais, página curta pesa mais
que longa com o mesmo número de ocorrências) com peso extra para palavra no
título (frase no título também) e, menor, para palavra ou frase num cabeçalho
da página ou, menor ainda, no texto de um link de outra página que aponta para
ela (o maior vale, porque o cabeçalho principal costuma repetir o título). O trecho destaca as palavras e frases que casaram, na forma em que estão na
página. São 10 resultados por página, até 256 no total.

## Organização

| Caminho | O quê |
| --- | --- |
| `webassis.assis` | programa: comandos `indexar`, `buscar`, `inicio` |
| `motor/corpus.assis` | lista as páginas `.htdl` e extrai título e texto (`std/htdlsearch`) |
| `motor/indice.assis` | índice (`std/searchindex`, formato ASIX 1), catálogo, vocabulário, busca e BM25 |
| `motor/radicais.assis` | minúsculas, acentos e radicais em português; acha as palavras no trecho |
| `motor/termos.assis` | separa as palavras de um texto ou consulta |
| `motor/pagina.assis` | páginas HTDL 0.2 de início e de resultados e a folha FluxStyle |
| `exemplos/corpus/` | pequena web de exemplo |
| `tools/construir.py` | compila com o `ASSIS_PATH` certo |
| `tests/test-webassis.py` | testes ponta a ponta |

Os dados ficam em `<pasta>/.webassis/`: `indice.asix` (índice invertido dos
radicais), `catalogo.tsv` (número, caminho, título, tamanho em palavras, cabeçalhos e
texto dos links que chegam em cada página), `frequencias.tsv` (quantas vezes cada radical aparece em cada página),
`vocabulario.tsv` (em quantas páginas cada radical aparece e as palavras que
viraram esse radical) e as páginas geradas `inicio.htdl`/`busca.htdl` com as
folhas `inicio.fs`/`busca.fs`. Um índice da 0.1 é recusado com o pedido de
rodar `indexar` de novo.

## Testes

```sh
python3 tests/test-webassis.py
```

O teste acha o AssisScript (`ASSISSCRIPT_ROOT`, `.assisscript` ou
`../AssisScript`) e o HTDL (`HTDL_ROOT`, `.htdl` ou `../Hypertext-Div-Language-HTDL-`).
A CI também compila o AssisBrowser e desenha as páginas geradas em PNG.
Este repositório usa objetos git SHA-256; por isso a CI faz o checkout à mão.
