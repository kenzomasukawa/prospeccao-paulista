"""Demo do fluxo de disparo com dados 100% fictícios (nenhum Apollo, nenhum crédito).

    python exemplo/demo.py

Roda os mesmos scripts de _ferramentas/ apontando PROSPECCAO_RAIZ para esta pasta:
  1. filtra empresas candidatas contra o mestre de bloqueadas (por Org ID, domínio e nome);
  2. acumula leads, recusando cargo operacional e telefone fora do Brasil;
  3. simula o fechamento do disparo (nada é gravado).
"""
import os
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
FERR = os.path.join(os.path.dirname(AQUI), "_ferramentas")
ENV = {**os.environ, "PROSPECCAO_RAIZ": AQUI, "PYTHONIOENCODING": "utf-8"}


def rodar(titulo, script, args, entrada=""):
    print(f"\n=== {titulo} ===")
    r = subprocess.run([sys.executable, os.path.join(FERR, script), *args], input=entrada,
                       text=True, encoding="utf-8", env=ENV, capture_output=True)
    print((r.stdout + r.stderr).rstrip())


rodar("1) Pré-filtro de empresas (Alfa e Gama já foram entregues)", "filtrar_bloqueados.py", ["--empresas"],
      "org-alfa-001|Construtora Alfa|alfaconstrutora.example\n"
      "org-novo-010|Zeta Construções Ltda|zeta.example\n"
      "org-gama-x|Gama Incorporadora S/A|\n"
      "org-delta-004|Delta Obras|deltaobras.example\n")

rodar("2) Classificação de cargo", "cargos.py", ["Diretora Comercial"])
rodar("2) Classificação de cargo", "cargos.py", ["Analista de Marketing"])

rodar("3) Acumula leads (um válido, um cargo NUNCA, um telefone fora do Brasil)", "disparo.py", ["add", "demo"],
      "p1|Zeta Construções Ltda|zeta.example|Campinas|Carla Exemplo|Diretora Comercial|+5519900000010|40|Não|org-novo-010\n"
      "p2|Eta Ltda|eta.example|Campinas|Davi Exemplo|Analista|+5519900000011|10||org-eta\n"
      "p3|Theta SA|theta.example|Campinas|Eva Exemplo|CEO|+351910000000|10||org-theta\n")

rodar("4) Fechamento simulado (nada é gravado)", "disparo.py",
      ["fechar", "demo", "Consultor A", "Construção Civil", "Consultor A - Construção Civil",
       "1", "1", "1", "997", "--simular"])

# limpa o rascunho gerado pela demo
for nome in ("rascunho", "aprovados.txt"):
    alvo = os.path.join(AQUI, "_ferramentas", nome)
    if os.path.isdir(alvo):
        import shutil
        shutil.rmtree(alvo)
    elif os.path.exists(alvo):
        os.remove(alvo)
