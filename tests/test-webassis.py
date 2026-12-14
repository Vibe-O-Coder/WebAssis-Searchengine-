"""Testes ponta a ponta da WebAssis.

Compila webassis.assis e a ferramenta de validação HTDL, copia o corpus de
exemplo para uma pasta temporária e confere indexação, busca, página de
resultados e privacidade (nada além do índice e das páginas pedidas é gravado).

    python3 tests/test-webassis.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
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
        self.assertEqual(linhas[0], 'webassis-catalogo 1')
        caminhos = [l.split('\t')[1] for l in linhas[1:]]
        self.assertEqual(caminhos, sorted(caminhos, key=lambda c: c.encode()))
        self.assertIn('2\tlinguagens/assisscript.htdl\tAssisScript, a linguagem do ecossistema', linhas)
        self.assertTrue(self.dados('indice.asix').read_bytes().startswith(b'ASIX'))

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
            (self.corpus / f'extra-{i:02d}.htdl').write_text(pagina(f'Extra {i}', f'paginacao numero {i}.'), encoding='utf-8')
        rodar('indexar', self.corpus)
        saida = rodar('buscar', self.corpus, 'paginacao', '--pagina', 3, '--texto')
        self.assertIn('23 resultado(s), página 3 de 3', saida)
        self.assertIn('21. Extra', saida)
        self.assertNotIn('20. Extra', saida)
        saida = rodar('buscar', self.corpus, 'paginacao', '--pagina', 9, '--texto')
        self.assertIn('página 3 de 3', saida)
        rodar('buscar', self.corpus, 'paginacao', '--pagina', 2)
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
        self.assertEqual(sorted(p.name for p in self.dados().iterdir()), ['catalogo.tsv', 'indice.asix'])
        for arquivo in self.dados().iterdir():
            self.assertNotIn(b'segredo', arquivo.read_bytes())

    def test_ajuda(self):
        self.assertIn('webassis indexar', rodar('--ajuda'))
        self.assertIn('webassis buscar', rodar(codigo=0))


if __name__ == '__main__':
    unittest.main(verbosity=2)
