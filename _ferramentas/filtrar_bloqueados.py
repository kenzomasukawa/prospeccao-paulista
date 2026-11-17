#!/usr/bin/env python3
"""Filtro obrigatório ANTES de revelar telefone (regra de duplicidade do CLAUDE.md).

Uso:
  python _ferramentas/filtrar_bloqueados.py <resultado_busca.json> [outro.json ...]
  python _ferramentas/filtrar_bloqueados.py --manual      (stdin: linhas "id|empresa")

O que faz:
  1. Lê _global_empresas_bloqueadas.csv (só Status = Ativo) e normaliza nomes e domínios.
  2. Descarta quem trabalha em empresa já bloqueada (por nome normalizado).
  3. Mantém só uma pessoa por empresa dentro do mesmo resultado.
  4. Grava os IDs aprovados em _ferramentas/aprovados.txt. O hook (hook_bloqueio.py)
     só deixa revelar telefone de IDs que estejam nesse arquivo.

Limite conhecido: a busca de pessoas do Apollo não traz o domínio, então a checagem
pré-reveal é por NOME da empresa. Uma empresa bloqueada que apareça com nome bem
diferente só é pega na gravação (write por domínio). Na dúvida, desconfie e confira.
"""
import csv
import glob
import json
import os
import re
import sys
import unicodedata

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MESTRE = os.path.join(RAIZ, "_global_empresas_bloqueadas.csv")
APROVADOS = os.path.join(RAIZ, "_ferramentas", "aprovados.txt")


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def carregar_bloqueados():
    nomes, dominios = set(), set()
    with open(MESTRE, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["Status"].strip() == "Ativo":
                nomes.add(norm(r["Empresa"]))
                dominios.add(r["Domínio"].strip().lower())
    # Empresas já entregues nos arquivos de disparo (segurança extra)
    for arq in glob.glob(os.path.join(RAIZ, "*", "*.csv")):
        try:
            with open(arq, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f, delimiter=";"):
                    if r.get("Empresa"):
                        nomes.add(norm(r["Empresa"]))
        except Exception:
            pass
    return nomes, dominios


def pessoas_de_arquivo(caminho):
    with open(caminho, encoding="utf-8") as f:
        bruto = json.load(f)
    texto = bruto[0]["text"] if isinstance(bruto, list) else bruto["text"]
    dados = json.loads(texto[: texto.rfind("}") + 1])
    for p in dados.get("people", []):
        yield p["id"], p["organization"]["name"], p.get("title", ""), p.get("has_direct_phone", "")


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(1)
    nomes, _ = carregar_bloqueados()
    entrada = []
    if args[0] == "--manual":
        sys.stdin.reconfigure(encoding="utf-8")
        for linha in sys.stdin:
            if "|" in linha:
                i, e = linha.strip().split("|", 1)
                entrada.append((i.strip(), e.strip(), "", ""))
    else:
        for a in args:
            entrada.extend(pessoas_de_arquivo(a))

    vistos, aprovados, barrados = set(), [], []
    for pid, empresa, cargo, tel in entrada:
        n = norm(empresa)
        if n in nomes:
            barrados.append((pid, empresa))
        elif n in vistos:
            continue
        else:
            vistos.add(n)
            aprovados.append((pid, empresa, cargo, tel))

    os.makedirs(os.path.dirname(APROVADOS), exist_ok=True)
    antigos = set()
    if os.path.exists(APROVADOS):
        antigos = set(open(APROVADOS, encoding="utf-8").read().split())
    with open(APROVADOS, "a", encoding="utf-8") as f:
        for pid, *_ in aprovados:
            if pid not in antigos:
                f.write(pid + "\n")

    sys.stdout.reconfigure(encoding="utf-8")
    print(f"APROVADOS ({len(aprovados)}) - únicos por empresa e fora do bloqueio:")
    for pid, empresa, cargo, tel in aprovados:
        print(f"  {pid} | {empresa} | {cargo} | tel: {tel[:5]}")
    print(f"BARRADOS por já estarem bloqueados ({len(barrados)}):")
    for pid, empresa in barrados:
        print(f"  {pid} | {empresa}")


if __name__ == "__main__":
    main()
