# Arquitetura da WebAssis

Fase 6 do roadmap do ecossistema:
busca bonita como o Google e privada como o DuckDuckGo.

## O que existe (0.7)

```
pasta/*.htdl ──corpus──▶ título + cabeçalhos + links + texto ──radicais──▶ fluxo de radicais ──searchindex──▶ indice.asix
                                                    ├─▶ frequencias.tsv (radical × página)
                                                    ├─▶ vocabulario.tsv (páginas por radical, formas)
                                                    └─▶ catalogo.tsv (caminho, título, palavras, cabeçalhos, links que chegam)
consulta ──radicais──▶ grupos ──▶ Index.query (todas → parecidas → grafia → qualquer)
          ──BM25 + título──▶ ordem ──pagina──▶ .webassis/busca.htdl + busca.fs ──▶ AssisBrowser
```

- **Extração** (`motor/corpus.assis`): `htdl::load_catalog` + `htdlsearch::Page`
  da biblioteca padrão. Aceita HTDL 0.1 e 0.2. Texto visível do corpo (até
  16 KiB por página); título de `head/title` e os cabeçalhos do corpo
  (`type="heading"`, até 32 e 1 KiB por página, com o texto dos elementos
  dentro deles), com espaços colapsados; e os links (`type="link"`, até 64 e
  4 KiB por página) com `href` relativo terminado em `.htdl` (o `#fragmento`
  sai), com o texto de dentro.
- **Radicais** (`motor/radicais.assis`): cada palavra vira minúscula, perde o
  acento das letras Latin-1 e passa por um redutor leve de português: plural
  (`-ões`, `-ais`, `-res`, `-s`...), advérbio em `-mente`, sufixos comuns
  (`-idade`, `-ação`, `-ador`, `-ado`, `-ivo`...) e vogal final. Palavras com
  dígito ou letra fora de a..z ficam só normalizadas. A regra é a mesma na
  indexação e na consulta; o objetivo é estabilidade, não morfologia completa.
- **Índice** (`std/searchindex`): o texto da página vira um fluxo de radicais
  separados por espaço e é isso que vai para o índice invertido (snapshot ASIX 1
  com checksum). Todos os arquivos são gravados em arquivo pendente e trocados
  de forma atômica (`fs::rename`); o catálogo vai por último.
- **Catálogo**: `webassis-catalogo 4`, uma linha `número TAB caminho TAB título TAB palavras TAB cabeçalhos TAB links`,
  em que cabeçalhos são os radicais de cada cabeçalho, com ` | ` entre um e outro,
  e links são os radicais do texto de cada link de outra página que aponta para
  esta (até 1 KiB; texto repetido entra uma vez). O `href` é resolvido a partir
  da pasta da página que tem o link (`.` e `..` resolvidos; sair da raiz, `//`,
  esquema, `#` sozinho e link para a própria página ficam de fora). Catálogos
  1 a 3 pedem novo `indexar`.
  Números consecutivos a partir de 1, na ordem dos caminhos em bytes.
  Catálogos `1` e `2` (WebAssis 0.1 a 0.3) são recusados com pedido de reindexar.
- **Frequências**: `webassis-frequencias 1`, uma linha `número radical vezes radical vezes ...`.
- **Vocabulário**: `webassis-vocabulario 1`, uma linha `radical TAB páginas TAB formas`,
  com até 160 bytes de formas normalizadas (servem ao prefixo `palavra*`).
- **Busca**: um grupo por palavra distinta da consulta (até 16). Etapa 1: todas
  as palavras (`Index.query` modo 1; com prefixo, cada grupo é um OU de até 32
  radicais e os grupos são cruzados). Etapa 2, só se a 1 não achar nada: cada
  radical de 4+ bytes ganha os radicais do vocabulário que começam com ele, com
  peso 0,7 (`privado`→`priv` acha `privac`). Etapa 3, só se a 2 não achar
  nada: cada grupo comum (sem aspas nem `*`, 4+ bytes) que não está em nenhuma
  página troca a forma digitada pela forma do vocabulário a distância de
  Damerau–Levenshtein ≤ 1 (≤ 2 com 8+ bytes) que está em mais páginas (empate:
  a mais perto), e a busca de todas as palavras roda de novo. Se achar, a
  consulta reescrita (só as palavras trocadas mudam) aparece no terminal e na
  página. Etapa 4, só se a 3 não achar nada e houver 2+ palavras: qualquer
  grupo. O índice aceita 16 termos por
  consulta, então grupos grandes viram várias consultas.
- **Frase** (`"..."`, aspas retas ou curvas): os radicais das palavras, em
  ordem, vão ao modo 3 do `Index.query` (tokens vizinhos no fluxo de
  radicais), até 16 palavras. A frase é um grupo que exige a página nas três
  etapas; quantas vezes aparece é o tf dela no BM25, e as páginas que a têm
  dão o idf. Uma palavra sozinha entre aspas é um grupo comum que não ganha
  radicais parecidos na etapa 2.
- **Exclusão** (`-palavra`, hífen depois de espaço, aspas ou no começo): o
  radical é procurado na linha de `frequencias.tsv` de cada página achada, e a
  página sai antes de decidir se a etapa achou algo. Consulta só com exclusões
  é recusada.
- **Ranking**: BM25 (k1 = 1,2; b = 0,75) com idf `ln(1 + (N − df + 0,5)/(df + 0,5))`
  e tamanho da página em palavras; por grupo vale o melhor radical. Palavra da
  consulta no título soma 1,5 × idf (a frase, se aparecer inteira e seguida no título); num
  cabeçalho, 0,75 × idf; no texto de um link que chega, 0,5 × idf. Por grupo
  vale o maior, porque o cabeçalho principal costuma repetir o título. O texto
  dos links só reordena: não faz achar uma página que não tem a palavra. Empate: número menor primeiro.
- **Trecho**: ~240 bytes em volta da primeira frase ou palavra cujo radical casou,
  pulando o primeiro cabeçalho quando ele repete o título; as palavras que
  casaram, na forma da página, vão em `<div type="strong">`.
- **Serviço local** (`motor/servico.assis`, `webassis servir`): HTTP/1.1 em
  `127.0.0.1` sobre `std/loopback` (a mesma camada de sockets do
  `std/searchservice`, com as mesmas proteções: `Host` exato, chave em
  cabeçalho comparada sem sair cedo, `Origin` recusado, cabeçalho até 4 KiB,
  2 s por conexão, sem corpo). Não usa o `POST /v1/search` do
  `std/searchservice` porque ele devolve só número, pontuação e posição do
  índice cru; a WebAssis precisa do BM25 com título, cabeçalhos e links, da
  correção e do trecho, então serve a página pronta (`motor/resultados.assis`,
  o mesmo código do `buscar`). Uma conexão por vez, até 4 na fila; nenhuma
  consulta vai para o terminal ou para o disco. `<pasta>/.webassis/servico`
  (troca atômica, apagado ao parar) diz porta e chave ao AssisBrowser.
- **Páginas**: HTDL 0.2, sem scripts. Só links relativos com `[A-Za-z0-9._/-]`;
  outros caminhos aparecem sem link (o HTDL recusa espaço em `href`).

## Limitações conhecidas

- O AssisBrowser ainda desenha trechos em linha (`strong`, `link` dentro de
  parágrafo) como texto comum e não mostra o valor da caixa de busca. Quando o
  texto em linha chegar ao pintor, o destaque aparece sem mudar a WebAssis.
- Sinônimos não existem. A correção de grafia compara formas sem acento, byte
  a byte, e só olha o vocabulário do corpus: palavra certa que o corpus não
  tem pode virar outra parecida (`casa` vira `cada` se só `cada` existir), e
  o aviso mostra a troca. O redutor junta algumas
  palavras diferentes (`paginação` e `página` viram `pagin`) e separa algumas
  parecidas (`pães` vira `pae`, `pão` vira `pao`).
- Palavras parecidas só entram quando a busca exata não acha nada: `privado`
  acha `privacidade` num corpus sem `privado`. Para pedir de propósito, use
  `priv*`.
- O cruzamento de grupos com prefixo usa até 256 páginas por consulta ao
  índice (o limite do `std/searchindex`); em corpus grande, um prefixo muito
  comum pode deixar páginas de fora.
- A busca de frase usa até 256 páginas por frase (o limite do
  `std/searchindex`). `-palavra*` exclui só o radical, sem prefixo.
- Todos os níveis de cabeçalho pesam igual, e vários links com o mesmo
  texto valem o mesmo que um. O texto do link não torna a página achável pela
  palavra se ela não estiver no texto da página.
- O índice é refeito inteiro a cada `indexar`; `apply` incremental do exemplo
  71 do AssisScript ainda não é usado.

## Próximas etapas

1. **Serviço local** (`webassis servir`): feito na 0.7.
2. **Integração no AssisBrowser**: feita no AssisBrowser 0.7.0. Texto da barra
   vira busca na WebAssis (padrão); `--busca google|duckduckgo` só por
   escolha, sem troca silenciosa, e recusados enquanto a rede do navegador
   estiver desligada. Enter na caixa da página de resultados busca de novo.
   Falta: paginação com links (`&p=`) e lembrar o mecanismo e a pasta numa
   configuração do navegador em vez de opções de linha de comando.
3. **Relevância**: radicais, prefixo e BM25 vieram na 0.2; frase e exclusão,
   na 0.3; peso dos cabeçalhos, na 0.4; correção de grafia, na 0.5; texto
   dos links que chegam, na 0.6.
4. **Rastreador** (`std/crawlfrontier`, `std/robots`): seguir links entre
   páginas HTDL respeitando robots, com limites por domínio. Depende da camada
   de rede do navegador (fase 4 do roadmap).
5. **Índice segmentado** (`std/searchsegments`) para corpora acima de 4.096
   páginas, e atualização incremental.
