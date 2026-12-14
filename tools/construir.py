"""Compila a WebAssis.

O ASSIS_PATH põe este repositório na frente e, se houver checkout irmão do
HTDL (ou HTDL_ROOT), usa o HTDL dele em vez da cópia do compilador.

    python3 tools/construir.py                     # ./webassis
    python3 tools/construir.py --windows           # webassis.exe
    python3 tools/construir.py --assis caminho/assis --saida bin/webassis
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def compilador(explicito=None):
    if explicito:
        return explicito
    for candidato in [os.environ.get('ASSISSCRIPT_ROOT'), str(RAIZ / '.assisscript'), str(RAIZ.parent / 'AssisScript')]:
        if candidato and Path(candidato, 'bin', 'assis').is_file():
            return str(Path(candidato, 'bin', 'assis'))
    return shutil.which('assis') or 'assis'


def ambiente():
    caminhos = [str(RAIZ)]
    for variavel, pasta, irmao in [('HTDL_ROOT', '.htdl', 'Hypertext-Div-Language-HTDL-')]:
        for raiz in [os.environ.get(variavel), str(RAIZ / pasta), str(RAIZ.parent / irmao)]:
            if raiz and Path(raiz, 'std').is_dir():
                caminhos.append(raiz)
                break
    extra = os.environ.get('ASSIS_PATH', '')
    return dict(os.environ, ASSIS_PATH=os.pathsep.join(caminhos + ([extra] if extra else [])))


def construir(fonte, saida, assis=None, windows=False):
    comando = [compilador(assis), 'build', str(fonte), '-o', str(saida)]
    if windows:
        comando[2:2] = ['--target', 'windows-x64']
    return subprocess.run(comando, env=ambiente()).returncode


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--assis', help='compilador (padrão: ASSISSCRIPT_ROOT, .assisscript, ../AssisScript ou assis no PATH)')
    p.add_argument('--saida', help='executável gerado')
    p.add_argument('--windows', action='store_true', help='gera .exe para Windows x64')
    a = p.parse_args()
    saida = a.saida or ('webassis.exe' if a.windows or os.name == 'nt' else 'webassis')
    return construir(RAIZ / 'webassis.assis', saida, a.assis, a.windows)


if __name__ == '__main__':
    sys.exit(main())
