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
import difflib
import glob
import json
import os
import re
import sys
import unicodedata

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MESTRE = os.path.join(RAIZ, "_global_empresas_bloqueadas.csv")
APROVADOS = os.path.join(RAIZ, "_ferramentas", "aprovados.txt")


SUFIXOS = {"ltda", "sa", "s", "a", "me", "epp", "eireli", "ltd", "inc", "llc", "cia", "co", "ss"}


def norm(s):
    """Normaliza nome: sem acento, minúsculo, sem pontuação e sem sufixo societário (Ltda, S/A, ME...)."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    toks = re.sub(r"[^a-z0-9]+", " ", s).split()
    while toks and toks[-1] in SUFIXOS and len(toks) > 1:
        toks.pop()
    return " ".join(toks)


GENERICAS = {
    "e", "de", "do", "da", "dos", "das", "the", "grupo", "group", "holding", "brasil", "br",
    "construtora", "incorporadora", "engenharia", "construcoes", "construcao", "civil", "obras",
    "clinica", "clinicas", "hospital", "laboratorio", "saude", "medica", "medico", "odontologia",
    "industria", "industrias", "comercio", "servicos", "agro", "agricola", "agropecuaria",
    "alimentos", "tecnologia", "solucoes", "distribuidora", "transportes", "logistica",
    "comercial", "empreendimentos", "imobiliaria", "educacao", "escola", "colegio", "cooperativa",
}


def distintivas(nome_norm):
    return [t for t in nome_norm.split() if t not in GENERICAS]


def parecido(a, b):
    """Quase-duplicado: nomes normalizados diferentes, mas muito parecidos, ignorando palavras genéricas
    (construtora, clínica, grupo...). Regra: as palavras distintivas de um estão todas no outro,
    ou similaridade >= 0.88 entre as distintivas (mín. 6 letras)."""
    if a == b:
        return False
    da, db = distintivas(a), distintivas(b)
    if not da or not db:
        return False
    menor, maior = (set(da), set(db)) if len(da) <= len(db) else (set(db), set(da))
    if menor <= maior:
        return True
    ja, jb = " ".join(da), " ".join(db)
    return min(len(ja), len(jb)) >= 6 and difflib.SequenceMatcher(None, ja, jb).ratio() >= 0.88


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
    if args[0] == "--aprovar":
        # Libera IDs de quase-duplicados que o usuário confirmou serem empresas diferentes.
        ids = [i for a in args[1:] for i in a.split(",") if i]
        antigos = set(open(APROVADOS, encoding="utf-8").read().split()) if os.path.exists(APROVADOS) else set()
        with open(APROVADOS, "a", encoding="utf-8") as f:
            for i in ids:
                if i not in antigos:
                    f.write(i + "\n")
        print(f"{len(ids)} ID(s) liberados em aprovados.txt")
        return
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

    vistos, aprovados, barrados, revisar = set(), [], [], []
    for pid, empresa, cargo, tel in entrada:
        n = norm(empresa)
        if n in nomes:
            barrados.append((pid, empresa))
        elif any(parecido(n, b) for b in nomes):
            par = next(b for b in nomes if parecido(n, b))
            revisar.append((pid, empresa, par))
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
    print(f"QUASE-DUPLICADOS para você revisar ({len(revisar)}) - NÃO aprovados, não revele sem confirmar:")
    for pid, empresa, par in revisar:
        print(f"  {pid} | {empresa}  ~  já entregue/bloqueada: {par}")
    if revisar:
        arq = os.path.join(RAIZ, "_ferramentas", "rascunho", "quase_duplicados.txt")
        os.makedirs(os.path.dirname(arq), exist_ok=True)
        with open(arq, "a", encoding="utf-8") as f:
            for pid, empresa, par in revisar:
                f.write(f"{pid} | {empresa} ~ {par}\n")
        print("  Se forem empresas diferentes: python _ferramentas/filtrar_bloqueados.py --aprovar <id>,<id>")


if __name__ == "__main__":
    main()
