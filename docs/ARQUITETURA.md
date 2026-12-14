# Arquitetura da WebAssis

Fase 6 do roadmap do ecossistema:
busca bonita como o Google e privada como o DuckDuckGo.

## O que existe (0.1)

```
pasta/*.htdl ──corpus──▶ título + texto ──searchindex──▶ .webassis/indice.asix
                                         └───────────▶ .webassis/catalogo.tsv
consulta ──termos──▶ Index.query (todas; senão qualquer) ──▶ reordena (bônus de título)
          ──pagina──▶ .webassis/busca.htdl + busca.fs ──▶ AssisBrowser
```

- **Extração** (`motor/corpus.assis`): `htdl::load_catalog` + `htdlsearch::Page`
  da biblioteca padrão. Aceita HTDL 0.1 e 0.2. Texto visível do corpo (até
  16 KiB por página); título de `head/title` com espaços colapsados.
- **Índice** (`std/searchindex`): índice invertido posicional com limites
  fixos, snapshot ASIX 1 com checksum. Gravado em arquivo pendente, `fsync` e
  troca atômica (`fs::rename`).
- **Catálogo**: texto `webassis-catalogo 1`, uma linha `número TAB caminho TAB título`.
  Números consecutivos a partir de 1, na ordem dos caminhos em bytes.
- **Ranking**: frequência do índice + 8 pontos por termo distinto no título.
  Empate: número menor primeiro (ordem estável).
- **Trecho**: ~240 bytes em volta da primeira ocorrência, pulando o primeiro
  cabeçalho quando ele repete o título; termos em `<div type="strong">`.
- **Páginas**: HTDL 0.2, sem scripts. Só links relativos com `[A-Za-z0-9._/-]`;
  outros caminhos aparecem sem link (o HTDL recusa espaço em `href`).

## Limitações conhecidas

- O AssisBrowser ainda desenha trechos em linha (`strong`, `link` dentro de
  parágrafo) como texto comum e não mostra o valor da caixa de busca. Quando o
  texto em linha chegar ao pintor, o destaque aparece sem mudar a WebAssis.
- Busca de prefixo, correção de grafia, sinônimos e radicais (plural, gênero)
  não existem: `privado` não acha `privacidade`.
- O índice é refeito inteiro a cada `indexar`; `apply` incremental do exemplo
  71 do AssisScript ainda não é usado.

## Próximas etapas

1. **Serviço local** (`webassis servir`): `std/searchservice` já atende
   `POST /v1/search` em loopback com chave; falta responder com a página HTDL
   e o AssisBrowser abrir `http://127.0.0.1` só para esse serviço.
2. **Integração no AssisBrowser**: barra de endereço com busca padrão
   WebAssis (Google e DuckDuckGo como opções explícitas, sem fallback
   silencioso, doc 08 dos rascunhos HTDL), formulário de busca funcionando.
3. **Relevância**: radicais em português, prefixo, BM25 no lugar da frequência
   bruta, peso para cabeçalhos e texto de links.
4. **Rastreador** (`std/crawlfrontier`, `std/robots`): seguir links entre
   páginas HTDL respeitando robots, com limites por domínio. Depende da camada
   de rede do navegador (fase 4 do roadmap).
5. **Índice segmentado** (`std/searchsegments`) para corpora acima de 4.096
   páginas, e atualização incremental.
