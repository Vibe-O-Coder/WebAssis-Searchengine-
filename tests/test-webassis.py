"""Testes ponta a ponta da WebAssis.

Compila webassis.assis e a ferramenta de validação HTDL, copia o corpus de
exemplo para uma pasta temporária e confere indexação, busca, página de
resultados e privacidade (nada além do índice e das páginas pedidas é gravado).

    python3 tests/test-webassis.py
"""
import http.client
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'tools'))
import construir  # noqa: E402

TEMP = Path(tempfile.mkdtemp(prefix='webassis-testes-'))
WEBASSIS = TEMP / 'webassis'
VALIDAR = TEMP / 'validar'


def pagina(titulo, *paragrafos, versao='0.2'):
    corpo = ''.join(f'<div type="paragraph">{p}</div>' for p in paragrafos)
    return (f'<div type="document" version="{versao}" lang="pt-BR"><div type="head"><div type="title">{titulo}</div></div>'
            f'<div type="body"><div type="main"><div type="heading" level="1">{titulo}</div>{corpo}</div></div></div>\n')


def pagina_com_secoes(titulo, *secoes):
    """secoes: pares (cabeçalho de nível 2 ou None, parágrafo)."""
    corpo = ''
    for cab, texto in secoes:
        if cab:
            corpo += f'<div type="heading" level="2">{cab}</div>'
        corpo += f'<div type="paragraph">{texto}</div>'
    return (f'<div type="document" version="0.2" lang="pt-BR"><div type="head"><div type="title">{titulo}</div></div>'
            f'<div type="body"><div type="main"><div type="heading" level="1">{titulo}</div>{corpo}</div></div></div>\n')


def rodar(*args, codigo=0):
    r = subprocess.run([str(WEBASSIS), *map(str, args)], capture_output=True, text=True, timeout=60)
    if codigo is not None and r.returncode != codigo:
        raise AssertionError(f'webassis {args} saiu com {r.returncode}, esperado {codigo}\n{r.stdout}\n{r.stderr}')
    return r.stdout


def validar(arquivo):
    r = subprocess.run([str(VALIDAR), str(arquivo)], capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout


def setUpModule():
    if construir.construir(RAIZ / 'webassis.assis', WEBASSIS) != 0:
        raise RuntimeError('webassis não compilou')
    if construir.construir(RAIZ / 'tests' / 'ferramentas' / 'validar.assis', VALIDAR) != 0:
        raise RuntimeError('validar não compilou')


def tearDownModule():
    shutil.rmtree(TEMP, ignore_errors=True)


class Corpus(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp(dir=TEMP))
        self.corpus = self.pasta / 'corpus'
        shutil.copytree(RAIZ / 'exemplos' / 'corpus', self.corpus, ignore=shutil.ignore_patterns('.webassis'))

    def dados(self, nome=''):
        return self.corpus / '.webassis' / nome

    def test_indexa_o_exemplo_em_ordem_de_caminho(self):
        saida = rodar('indexar', self.corpus)
        self.assertIn('Indexadas 9 páginas', saida)
        linhas = self.dados('catalogo.tsv').read_text(encoding='utf-8').splitlines()
        self.assertEqual(linhas[0], 'webassis-catalogo 4')
        caminhos = [l.split('\t')[1] for l in linhas[1:]]
        self.assertEqual(caminhos, sorted(caminhos, key=lambda c: c.encode()))
        linha = next(l for l in linhas if l.startswith('2\t'))
        numero, caminho, titulo, palavras, cabecalhos, links = linha.split('\t')
        self.assertEqual((caminho, titulo), ('linguagens/assisscript.htdl', 'AssisScript, a linguagem do ecossistema'))
        self.assertEqual(cabecalhos, 'assisscript a linguagem do ecossistem')
        self.assertGreater(int(palavras), 20)
        self.assertTrue(self.dados('indice.asix').read_bytes().startswith(b'ASIX'))
        freq = self.dados('frequencias.tsv').read_text(encoding='utf-8').splitlines()
        self.assertEqual(freq[0], 'webassis-frequencias 1')
        self.assertEqual([l.split(' ')[0] for l in freq[1:]], [str(i) for i in range(1, 10)])
        vocab = self.dados('vocabulario.tsv').read_text(encoding='utf-8').splitlines()
        self.assertEqual(vocab[0], 'webassis-vocabulario 1')
        naveg = next(l for l in vocab if l.startswith('naveg\t')).split('\t')
        self.assertIn('navegador', naveg[2].split(' '))

    def test_busca_com_todas_as_palavras(self):
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'navegador privado', '--texto')
        self.assertIn('1 resultado(s)', saida)
        self.assertIn('1. AssisBrowser, o navegador privado', saida)
        self.assertNotIn('pelo menos uma', saida)

    def test_sem_todas_as_palavras_aceita_qualquer_uma(self):
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'café compilador', '--texto')
        self.assertIn('pelo menos uma', saida)
        self.assertIn('Café coado', saida)
        self.assertIn('AssisScript, a linguagem', saida)

    def test_caixa_e_acentos_latin1(self):
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'PÃO DE QUEIJO', '--texto')
        self.assertIn('1. Pão de queijo mineiro', saida)

    def test_titulo_pesa_na_ordem(self):
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'htdl', '--texto')
        self.assertIn('1. HTDL: estrutura das páginas', saida)

    def test_nenhum_resultado_gera_pagina_valida(self):
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'inexistentepalavra')
        self.assertIn('Nenhum resultado', saida)
        fonte = self.dados('busca.htdl').read_text(encoding='utf-8')
        self.assertIn('Nenhuma página do corpus tem', fonte)
        self.assertEqual(validar(self.dados('busca.htdl'))[0], 0)

    def test_pagina_de_resultados_valida_com_links_e_destaque(self):
        rodar('indexar', self.corpus)
        rodar('buscar', self.corpus, 'rastreamento')
        fonte = self.dados('busca.htdl').read_text(encoding='utf-8')
        self.assertIn('version="0.2"', fonte)
        self.assertIn('href="../privacidade.htdl"', fonte)
        self.assertIn('<div type="strong">rastreamento</div>', fonte)
        self.assertIn('value="rastreamento"', fonte)
        self.assertEqual(validar(self.dados('busca.htdl')), (0, ''))
        self.assertTrue(self.dados('busca.fs').read_text(encoding='utf-8').startswith('fluxstyle 0.2;'))

    def test_trecho_pula_o_titulo_repetido(self):
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'privacidade', '--texto')
        trecho = saida.split('privacidade.htdl\n', 1)[1].splitlines()[0]
        self.assertNotIn('Como a WebAssis protege', trecho)

    def test_pagina_inicial_valida(self):
        rodar('indexar', self.corpus)
        rodar('inicio', self.corpus)
        fonte = self.dados('inicio.htdl').read_text(encoding='utf-8')
        self.assertIn('9 páginas indexadas', fonte)
        self.assertEqual(validar(self.dados('inicio.htdl'))[0], 0)

    def test_escapa_texto_da_consulta_e_das_paginas(self):
        (self.corpus / 'especial.htdl').write_text(
            pagina('Sinais &lt;menor&gt; &amp; &quot;aspas&quot;', 'Comparar a &lt; b &amp;&amp; c com &apos;apóstrofo&apos; especial.'),
            encoding='utf-8')
        rodar('indexar', self.corpus)
        rodar('buscar', self.corpus, 'especial <menor> & "x"')
        fonte = self.dados('busca.htdl').read_text(encoding='utf-8')
        self.assertIn('Sinais &lt;menor&gt; &amp; &quot;aspas&quot;', fonte)
        self.assertIn('value="especial &lt;menor&gt; &amp; &quot;x&quot;"', fonte)
        self.assertEqual(validar(self.dados('busca.htdl')), (0, ''))

    def test_caminho_sem_link_seguro_vira_paragrafo(self):
        (self.corpus / 'com espaço.htdl').write_text(pagina('Arquivo com espaço', 'palavraunica aqui.'), encoding='utf-8')
        rodar('indexar', self.corpus)
        rodar('buscar', self.corpus, 'palavraunica')
        fonte = self.dados('busca.htdl').read_text(encoding='utf-8')
        self.assertIn('<div type="paragraph" class="titulo">Arquivo com espaço</div>', fonte)
        self.assertEqual(validar(self.dados('busca.htdl')), (0, ''))

    def test_pagina_invalida_e_ignorada_com_aviso(self):
        (self.corpus / 'quebrada.htdl').write_text('<div type="document">sem fim', encoding='utf-8')
        saida = rodar('indexar', self.corpus)
        self.assertIn('quebrada.htdl: HTDL inválido', saida)
        self.assertIn('Indexadas 9 páginas', saida)

    def test_paginacao(self):
        for i in range(23):
            (self.corpus / f'extra-{i:02d}.htdl').write_text(pagina(f'Extra {i}', f'jabuticaba numero {i}.'), encoding='utf-8')
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'jabuticaba', '--pagina', 3, '--texto')
        self.assertIn('23 resultado(s), página 3 de 3', saida)
        self.assertIn('21. Extra', saida)
        self.assertNotIn('20. Extra', saida)
        saida = rodar('buscar', self.corpus, 'jabuticaba', '--pagina', 9, '--texto')
        self.assertIn('página 3 de 3', saida)
        rodar('buscar', self.corpus, 'jabuticaba', '--pagina', 2)
        fonte = self.dados('busca.htdl').read_text(encoding='utf-8')
        self.assertIn('página 2 de 3', fonte)
        self.assertIn('[2]', fonte)
        self.assertEqual(validar(self.dados('busca.htdl'))[0], 0)

    def test_reindexar_ve_mudancas(self):
        rodar('indexar', self.corpus)
        (self.corpus / 'novo.htdl').write_text(pagina('Página nova', 'girassol amarelo.'), encoding='utf-8')
        self.assertIn('Nenhum resultado', rodar('buscar', self.corpus, 'girassol', '--texto'))
        rodar('indexar', self.corpus)
        self.assertIn('1. Página nova', rodar('buscar', self.corpus, 'girassol', '--texto'))

    def test_sem_indice_e_indice_corrompido(self):
        self.assertIn('ainda não foi indexada', rodar('buscar', self.corpus, 'htdl', codigo=1))
        rodar('indexar', self.corpus)
        dados = bytearray(self.dados('indice.asix').read_bytes())
        dados[40] ^= 0xFF
        self.dados('indice.asix').write_bytes(bytes(dados))
        self.assertIn('índice corrompido', rodar('buscar', self.corpus, 'htdl', codigo=1))

    def test_pasta_sem_paginas(self):
        vazia = self.pasta / 'vazia'
        vazia.mkdir()
        self.assertIn('nenhuma página HTDL', rodar('indexar', vazia, codigo=1))

    def test_nao_guarda_consultas(self):
        rodar('indexar', self.corpus)
        rodar('buscar', self.corpus, 'segredo', '--texto')
        rodar('buscar', self.corpus, 'queijo', '--texto')
        self.assertEqual(sorted(p.name for p in self.dados().iterdir()),
                         ['catalogo.tsv', 'frequencias.tsv', 'indice.asix', 'vocabulario.tsv'])
        for arquivo in self.dados().iterdir():
            self.assertNotIn(b'segredo', arquivo.read_bytes())

    def test_plural_e_genero_viram_o_mesmo_radical(self):
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'navegadores', '--texto')
        self.assertIn('1. AssisBrowser, o navegador privado', saida)
        self.assertNotIn('parecidas', saida)
        self.assertIn('1. AssisBrowser, o navegador privado', rodar('buscar', self.corpus, 'navegação privada', '--texto'))
        self.assertIn('1. Bem-vindo à web HTDL', rodar('buscar', self.corpus, 'receita', '--texto'))

    def test_acentos_nao_importam(self):
        rodar('indexar', self.corpus)
        self.assertIn('1. Café coado no filtro de pano', rodar('buscar', self.corpus, 'cafe', '--texto'))
        self.assertIn('1. Pão de queijo mineiro', rodar('buscar', self.corpus, 'pao de queijo', '--texto'))

    def test_destaca_a_palavra_flexionada(self):
        rodar('indexar', self.corpus)
        rodar('buscar', self.corpus, 'navegadores')
        fonte = self.dados('busca.htdl').read_text(encoding='utf-8')
        self.assertIn('<div type="strong">navegador</div>', fonte)
        self.assertEqual(validar(self.dados('busca.htdl')), (0, ''))

    def test_palavras_parecidas_quando_nao_ha_exata(self):
        (self.corpus / 'navegador.htdl').unlink()
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'privado', '--texto')
        self.assertIn('palavras parecidas', saida)
        self.assertIn('1. Como a WebAssis protege sua privacidade', saida)
        rodar('buscar', self.corpus, 'privado')
        fonte = self.dados('busca.htdl').read_text(encoding='utf-8')
        self.assertIn('Mostrando palavras parecidas', fonte)
        self.assertEqual(validar(self.dados('busca.htdl')), (0, ''))

    def test_prefixo_com_asterisco(self):
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'privaci*', '--texto')
        self.assertIn('2 resultado(s)', saida)
        self.assertIn('1. Como a WebAssis protege sua privacidade', saida)
        self.assertIn('navegador.htdl', saida)
        self.assertIn('Nenhum resultado', rodar('buscar', self.corpus, 'privaci', '--texto'))
        rodar('buscar', self.corpus, 'privaci*')
        fonte = self.dados('busca.htdl').read_text(encoding='utf-8')
        self.assertIn('<div type="strong">Privacidade</div>', fonte)
        self.assertEqual(validar(self.dados('busca.htdl')), (0, ''))

    def test_bm25_prefere_pagina_curta(self):
        (self.corpus / 'longa.htdl').write_text(
            pagina('Página longa', 'O ipê floresce. ' + 'texto de enchimento sem nada especial. ' * 40), encoding='utf-8')
        (self.corpus / 'curta.htdl').write_text(pagina('Página curta', 'O ipê floresce.'), encoding='utf-8')
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'ipê', '--texto')
        self.assertLess(saida.index('Página curta'), saida.index('Página longa'))

    def test_bm25_palavra_rara_pesa_mais(self):
        for i in range(5):
            (self.corpus / f'comum-{i}.htdl').write_text(pagina(f'Comum {i}', 'Um céu azul sobre a serra.'), encoding='utf-8')
        (self.corpus / 'rara.htdl').write_text(pagina('Rara', 'Um girassol sobre a serra.'), encoding='utf-8')
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'azul girassol', '--texto')
        self.assertIn('pelo menos uma', saida)
        self.assertIn('1. Rara', saida)

    def test_indice_de_versao_anterior(self):
        rodar('indexar', self.corpus)
        catalogo = self.dados('catalogo.tsv')
        catalogo.write_text('webassis-catalogo 1\n1\tindex.htdl\tBem-vindo\n', encoding='utf-8')
        self.assertIn('versão anterior', rodar('buscar', self.corpus, 'htdl', codigo=1))
        catalogo.write_text('webassis-catalogo 2\n1\tindex.htdl\tBem-vindo\t5\n', encoding='utf-8')
        self.assertIn('versão anterior', rodar('buscar', self.corpus, 'htdl', codigo=1))
        catalogo.write_text('webassis-catalogo 3\n1\tindex.htdl\tBem-vindo\t5\tbem vind\n', encoding='utf-8')
        self.assertIn('versão anterior', rodar('buscar', self.corpus, 'htdl', codigo=1))

    def test_frase_entre_aspas(self):
        (self.corpus / 'ordem.htdl').write_text(pagina('Lanche', 'O queijo de minas fica perto do pão.'), encoding='utf-8')
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, '"pão de queijo"', '--texto')
        self.assertIn('2 resultado(s)', saida)
        self.assertIn('1. Pão de queijo mineiro', saida)
        self.assertNotIn('Lanche', saida)
        self.assertIn('Lanche', rodar('buscar', self.corpus, 'pão de queijo', '--texto'))
        self.assertIn('Nenhum resultado', rodar('buscar', self.corpus, '"queijo pão"', '--texto'))
        rodar('buscar', self.corpus, '"pão de queijo"')
        fonte = self.dados('busca.htdl').read_text(encoding='utf-8')
        self.assertIn('<div type="strong">pão de queijo</div>', fonte)
        self.assertNotIn('<div type="strong">de</div>', fonte)
        self.assertEqual(validar(self.dados('busca.htdl')), (0, ''))

    def test_frase_com_aspas_curvas_e_flexao(self):
        rodar('indexar', self.corpus)
        for consulta in ('“navegador privado”', '"navegadores privados"'):
            saida = rodar('buscar', self.corpus, consulta, '--texto')
            self.assertIn('1 resultado(s)', saida, consulta)
            self.assertIn('1. AssisBrowser, o navegador privado', saida, consulta)

    def test_frase_no_titulo_pesa(self):
        (self.corpus / 'a.htdl').write_text(pagina('Receitas', 'Doce de leite caseiro.'), encoding='utf-8')
        (self.corpus / 'b.htdl').write_text(pagina('Doce de leite', 'Receita simples.'), encoding='utf-8')
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, '"doce de leite"', '--texto')
        self.assertIn('2 resultado(s)', saida)
        self.assertIn('1. Doce de leite', saida)

    def test_palavra_entre_aspas_nao_busca_parecidas(self):
        (self.corpus / 'navegador.htdl').unlink()
        rodar('indexar', self.corpus)
        self.assertIn('palavras parecidas', rodar('buscar', self.corpus, 'privado', '--texto'))
        self.assertIn('Nenhum resultado', rodar('buscar', self.corpus, '"privado"', '--texto'))

    def test_excluir_palavra(self):
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'navegador -privado', '--texto')
        self.assertNotIn('navegador.htdl', saida)
        self.assertIn('index.htdl', saida)
        self.assertIn('Nenhum resultado', rodar('buscar', self.corpus, 'queijo -pão', '--texto'))
        # Hífen no meio da palavra não exclui.
        self.assertIn('1. AssisBrowser, o navegador privado', rodar('buscar', self.corpus, 'navegador-privado', '--texto'))
        rodar('buscar', self.corpus, 'navegador -privado')
        fonte = self.dados('busca.htdl').read_text(encoding='utf-8')
        self.assertIn('value="navegador -privado"', fonte)
        self.assertEqual(validar(self.dados('busca.htdl')), (0, ''))

    def test_so_exclusao_e_invalida(self):
        rodar('indexar', self.corpus)
        self.assertIn('só -palavra não basta', rodar('buscar', self.corpus, '-café', codigo=1))

    def test_corrige_grafia(self):
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'navgador', '--texto')
        self.assertIn('Mostrando resultados para: navegador', saida)
        self.assertIn('1. AssisBrowser, o navegador privado', saida)
        # Troca de letras vizinhas conta como uma edição; o resto da consulta fica.
        saida = rodar('buscar', self.corpus, 'pão de qeuijo -mineiro', '--texto')
        self.assertIn('Mostrando resultados para: pão de queijo -mineiro', saida)
        rodar('buscar', self.corpus, 'navgador')
        fonte = self.dados('busca.htdl').read_text(encoding='utf-8')
        self.assertIn('Mostrando resultados para “navegador”', fonte)
        self.assertIn('value="navgador"', fonte)
        self.assertEqual(validar(self.dados('busca.htdl')), (0, ''))

    def test_sem_correcao_quando_a_palavra_existe(self):
        rodar('indexar', self.corpus)
        self.assertNotIn('Mostrando resultados para', rodar('buscar', self.corpus, 'navegador', '--texto'))
        # Longe demais de qualquer palavra, palavra curta ou entre aspas: não corrige.
        self.assertIn('Nenhum resultado', rodar('buscar', self.corpus, 'nvgdr', '--texto'))
        self.assertIn('Nenhum resultado', rodar('buscar', self.corpus, 'pai', '--texto'))
        self.assertIn('Nenhum resultado', rodar('buscar', self.corpus, '"navgador"', '--texto'))

    def test_correcao_prefere_palavra_mais_comum(self):
        (self.corpus / 'a.htdl').write_text(pagina('Mapa', 'Uma trilha leva ao rio.'), encoding='utf-8')
        (self.corpus / 'b.htdl').write_text(pagina('Mapa', 'A trilha sobe o morro.'), encoding='utf-8')
        (self.corpus / 'c.htdl').write_text(pagina('Mapa', 'Uma grilha de ferro.'), encoding='utf-8')
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'drilha', '--texto')
        self.assertIn('Mostrando resultados para: trilha', saida)
        self.assertIn('2 resultado(s)', saida)

    def test_texto_dos_links_que_chegam(self):
        self.corpus = self.pasta / 'links'
        self.corpus.mkdir()
        (self.corpus / 'bolos.htdl').write_text(pagina('Bolos', 'Farinha, ovos e açúcar.'), encoding='utf-8')
        (self.corpus / 'sub').mkdir(exist_ok=True)
        (self.corpus / 'sub' / 'menu.htdl').write_text(pagina(
            'Menu',
            'Veja <div type="link" href="../bolos.htdl#topo">receitas de bolo</div>.',
            'De novo: <div type="link" href="./../bolos.htdl">receitas de bolo</div>.',
            'E <div type="link" href="https://exemplo.com/bolos.htdl">bolo de fora</div>,',
            '<div type="link" href="../../fora.htdl">fora da raiz</div>,',
            '<div type="link" href="menu.htdl">este menu</div> e',
            '<div type="link" href="#topo">o topo</div>.'), encoding='utf-8')
        saida = rodar('indexar', self.corpus)
        self.assertIn('Indexadas 2 páginas', saida)
        linhas = self.dados('catalogo.tsv').read_text(encoding='utf-8').splitlines()
        links = {l.split('\t')[1]: l.split('\t')[5] for l in linhas[1:]}
        # Link repetido entra uma vez; externo, fora da raiz, para si mesma e #fragmento não entram.
        self.assertEqual(links, {'bolos.htdl': 'receit de bol', 'sub/menu.htdl': ''})

    def test_texto_do_link_pesa_na_ordem(self):
        (self.corpus / 'a.htdl').write_text(pagina('Bichos', 'Um tatu dorme no muro.'), encoding='utf-8')
        (self.corpus / 'b.htdl').write_text(pagina('Bichos', 'Um tatu come no muro.'), encoding='utf-8')
        (self.corpus / 'c.htdl').write_text(pagina(
            'Lista', 'Leia sobre o <div type="link" href="b.htdl">tatu</div> e sobre muitos outros animais do '
            'quintal, da horta, do pomar, do rio e da mata, cada um com sua página.'), encoding='utf-8')
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'tatu', '--texto')
        self.assertIn('3 resultado(s)', saida)
        self.assertLess(saida.index('b.htdl'), saida.index('a.htdl'))
        self.assertLess(saida.index('a.htdl'), saida.index('c.htdl'))

    def test_cabecalho_pesa_na_ordem(self):
        (self.corpus / 'a.htdl').write_text(pagina_com_secoes(
            'Bichos do quintal', (None, 'Tem um jabuti perto da horta. Outro jabuti dorme no muro.')), encoding='utf-8')
        (self.corpus / 'b.htdl').write_text(pagina_com_secoes(
            'Bichos da casa', ('Jabutis', 'Um gato come folhas e frutas maduras.')), encoding='utf-8')
        rodar('indexar', self.corpus)
        linhas = self.dados('catalogo.tsv').read_text(encoding='utf-8').splitlines()
        cab = {l.split('\t')[1]: l.split('\t')[4] for l in linhas[1:]}
        self.assertEqual(cab['b.htdl'], 'bich da cas | jabuti')
        # Sem o peso do cabeçalho, a página com duas ocorrências ganharia.
        saida = rodar('buscar', self.corpus, 'jabuti', '--texto')
        self.assertIn('2 resultado(s)', saida)
        self.assertIn('1. Bichos da casa', saida)

    def test_titulo_pesa_mais_que_cabecalho(self):
        (self.corpus / 'a.htdl').write_text(pagina_com_secoes(
            'Notas', ('Tamarindo', 'Fruta azeda.')), encoding='utf-8')
        (self.corpus / 'b.htdl').write_text(pagina_com_secoes(
            'Tamarindo', (None, 'Fruta azeda.')), encoding='utf-8')
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'tamarindo', '--texto')
        self.assertIn('1. Tamarindo', saida)

    def test_frase_no_cabecalho_pesa(self):
        (self.corpus / 'a.htdl').write_text(pagina_com_secoes(
            'Sobremesas', (None, 'Arroz doce com canela e cravo.')), encoding='utf-8')
        (self.corpus / 'b.htdl').write_text(pagina_com_secoes(
            'Sobremesas', ('Arroz doce', 'Com canela e cravo.')), encoding='utf-8')
        (self.corpus / 'c.htdl').write_text(pagina_com_secoes(
            'Sobremesas', ('Arroz', 'Doce com canela e cravo.')), encoding='utf-8')
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, '"arroz doce"', '--texto')
        self.assertIn('1. Sobremesas\n   b.htdl', saida)

    def test_ajuda(self):
        self.assertIn('webassis indexar', rodar('--ajuda'))
        self.assertIn('-palavra', rodar('--ajuda'))
        self.assertIn('webassis buscar', rodar(codigo=0))
        self.assertIn('webassis servir', rodar('--ajuda'))


class Servico(unittest.TestCase):
    """`webassis servir`: HTTP só em 127.0.0.1, com chave, sem guardar consultas."""

    @classmethod
    def setUpClass(cls):
        cls.corpus = TEMP / 'servico'
        shutil.copytree(RAIZ / 'exemplos' / 'corpus', cls.corpus)
        rodar('indexar', cls.corpus)
        cls.processo = subprocess.Popen([str(WEBASSIS), 'servir', str(cls.corpus), '--por', '60000'],
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        arquivo = cls.corpus / '.webassis' / 'servico'
        for _ in range(100):
            if arquivo.exists():
                break
            time.sleep(0.05)
        linhas = arquivo.read_text().split('\n')
        cls.cabecalho, cls.porta, cls.chave = linhas[0], int(linhas[1]), linhas[2]

    @classmethod
    def tearDownClass(cls):
        cls.processo.terminate()
        cls.saida, _ = cls.processo.communicate(timeout=10)

    def pedir(self, caminho, cabecalhos=None, metodo='GET', corpo=None):
        c = http.client.HTTPConnection('127.0.0.1', self.porta, timeout=5)
        h = {'X-WebAssis-Key': self.chave} if cabecalhos is None else cabecalhos
        c.request(metodo, caminho, body=corpo, headers=h)
        r = c.getresponse()
        return r.status, dict(r.getheaders()), r.read()

    def test_arquivo_do_servico(self):
        self.assertEqual(self.cabecalho, 'webassis-servico 1')
        self.assertRegex(self.chave, r'^[0-9a-f]{64}$')

    def test_busca_devolve_pagina_htdl_valida(self):
        status, cab, corpo = self.pedir('/v1/busca?q=' + urllib.parse.quote('pão de queijo'))
        self.assertEqual(status, 200)
        self.assertEqual(cab['Content-Type'], 'text/htdl; charset=utf-8')
        self.assertEqual(cab['Cache-Control'], 'no-store')
        texto = corpo.decode('utf-8')
        self.assertIn('href="../receitas/pao-de-queijo.htdl"', texto)
        self.assertIn('value="pão de queijo"', texto)
        arquivo = TEMP / 'servida.htdl'
        arquivo.write_bytes(corpo)
        self.assertEqual(validar(arquivo)[0], 0)

    def test_mesma_pagina_que_o_comando_buscar(self):
        _, _, corpo = self.pedir('/v1/busca?q=navegador+privado')
        rodar('buscar', self.corpus, 'navegador privado')
        gravada = (self.corpus / '.webassis' / 'busca.htdl').read_bytes()
        (self.corpus / '.webassis' / 'busca.htdl').unlink()
        (self.corpus / '.webassis' / 'busca.fs').unlink()
        self.assertEqual(corpo, gravada)

    def test_segunda_pagina_e_correcao(self):
        status, _, corpo = self.pedir('/v1/busca?q=navgador')
        self.assertEqual(status, 200)
        self.assertIn('Mostrando resultados para', corpo.decode('utf-8'))
        self.assertEqual(self.pedir('/v1/busca?q=htdl&p=2')[0], 200)
        self.assertEqual(self.pedir('/v1/busca?q=htdl&p=27')[0], 400)

    def test_folha_e_inicio(self):
        status, cab, corpo = self.pedir('/v1/folha.fs')
        self.assertEqual(status, 200)
        self.assertTrue(corpo.startswith(b'fluxstyle 0.2;'))
        status, _, corpo = self.pedir('/v1/inicio')
        self.assertEqual(status, 200)
        self.assertIn(b'Busca bonita e privada', corpo)

    def test_recusas(self):
        self.assertEqual(self.pedir('/v1/busca?q=a', {})[0], 403)
        self.assertEqual(self.pedir('/v1/busca?q=a', {'X-WebAssis-Key': '0' * 64})[0], 403)
        self.assertEqual(self.pedir('/v1/busca?q=a', {'X-WebAssis-Key': self.chave, 'Origin': 'http://exemplo'})[0], 403)
        self.assertEqual(self.pedir('/v1/busca?q=a', {'X-WebAssis-Key': self.chave, 'Host': 'localhost'})[0], 400)
        self.assertEqual(self.pedir('/v1/busca?q=%ZZ')[0], 400)
        self.assertEqual(self.pedir('/v1/busca?q=-cafe')[0], 400)
        self.assertEqual(self.pedir('/v1/busca')[0], 400)
        self.assertEqual(self.pedir('/../catalogo.tsv')[0], 404)
        self.assertEqual(self.pedir('/v1/busca?q=a', metodo='POST', corpo=b'x')[0], 405)

    def test_cabecalho_grande_demais(self):
        status, _, _ = self.pedir('/v1/busca?q=a', {'X-WebAssis-Key': self.chave, 'X-Enchimento': 'a' * 5000})
        self.assertEqual(status, 431)

    def test_zz_nada_de_consulta_no_terminal_nem_no_disco(self):
        self.pedir('/v1/busca?q=segredinho')
        nomes = sorted(p.name for p in (self.corpus / '.webassis').iterdir())
        self.assertEqual(nomes, ['catalogo.tsv', 'frequencias.tsv', 'indice.asix', 'servico', 'vocabulario.tsv'])
        for p in (self.corpus / '.webassis').iterdir():
            self.assertNotIn(b'segredinho', p.read_bytes())


class ServicoEncerrado(unittest.TestCase):
    def test_apaga_o_arquivo_ao_parar_e_sem_consulta_na_saida(self):
        corpus = TEMP / 'servico-curto'
        shutil.copytree(RAIZ / 'exemplos' / 'corpus', corpus)
        rodar('indexar', corpus)
        p = subprocess.Popen([str(WEBASSIS), 'servir', str(corpus), '--por', '1500'],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        arquivo = corpus / '.webassis' / 'servico'
        for _ in range(100):
            if arquivo.exists():
                break
            time.sleep(0.05)
        linhas = arquivo.read_text().split('\n')
        c = http.client.HTTPConnection('127.0.0.1', int(linhas[1]), timeout=5)
        c.request('GET', '/v1/busca?q=receita+secreta', headers={'X-WebAssis-Key': linhas[2]})
        self.assertEqual(c.getresponse().status, 200)
        saida, _ = p.communicate(timeout=20)
        self.assertEqual(p.returncode, 0)
        self.assertIn('WebAssis servindo', saida)
        self.assertNotIn('secreta', saida)
        self.assertFalse(arquivo.exists())

    def test_sem_indice(self):
        corpus = TEMP / 'servico-sem-indice'
        corpus.mkdir()
        self.assertIn('ainda não foi indexada', rodar('servir', corpus, codigo=1))


if __name__ == '__main__':
    unittest.main(verbosity=2)
