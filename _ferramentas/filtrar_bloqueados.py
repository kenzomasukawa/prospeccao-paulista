#!/usr/bin/env python3
"""Filtro obrigatório ANTES de revelar telefone (regra de duplicidade do CLAUDE.md).

Uso:
  python _ferramentas/filtrar_bloqueados.py <resultado_busca.json> [outro.json ...]
  python _ferramentas/filtrar_bloqueados.py --manual      (stdin: linhas "id|empresa[|org_id|dominio]")
  python _ferramentas/filtrar_bloqueados.py --empresas    (stdin: linhas "org_id|empresa|dominio")
  python _ferramentas/filtrar_bloqueados.py --aprovar <id>,<id>

O que faz:
  1. Lê _global_empresas_bloqueadas.csv (só Status = Ativo): Org ID, domínio normalizado
     e nome normalizado.
  2. Descarta quem trabalha em empresa já bloqueada, nesta ordem de prioridade:
     (a) Org ID do Apollo, (b) domínio normalizado (sem http/https, www., barra final,
     minúsculo), (c) nome normalizado (+ QUASE-DUPLICADOS para revisão).
     Org ID e domínio são opcionais: entrada só com nome continua funcionando.
  3. Mantém só uma pessoa por empresa dentro do mesmo resultado.
  4. Grava os IDs aprovados em _ferramentas/aprovados.txt. O hook (hook_bloqueio.py)
     só deixa revelar telefone de IDs que estejam nesse arquivo.

--empresas: pré-filtro de EMPRESAS (saída do apollo_organizations_lookup), antes de buscar
pessoas. Só lista os Org IDs aprovados para usar em organization_ids na busca de pessoas;
NÃO grava nada em aprovados.txt (lá só entram IDs de pessoa).

Limite conhecido: as 560 linhas antigas do mestre não têm Org ID; para elas a checagem
continua por domínio e nome. Na dúvida, desconfie e confira.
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


def norm_dom(s):
    """Normaliza domínio: minúsculo, sem http(s)://, sem www., sem barra final."""
    s = (s or "").strip().lower()
    if s.startswith("("):  # placeholder antigo "(sem domínio)" não é chave (colidiria entre empresas)
        return ""
    s = re.sub(r"^https?://", "", s)
    if s.startswith("www."):
        s = s[4:]
    return s.rstrip("/")


def carregar_chaves():
    """Chaves das empresas bloqueadas (Status = Ativo): nomes, domínios, Org IDs e,
    por nome normalizado, os Org IDs registrados (para descartar quase-duplicado
    quando o Org ID do mestre for diferente do candidato)."""
    nomes, dominios, orgs, org_por_nome, sem_org = set(), set(), set(), {}, set()
    with open(MESTRE, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["Status"].strip() == "Ativo":
                n = norm(r["Empresa"])
                nomes.add(n)
                d = norm_dom(r["Domínio"])
                if d:
                    dominios.add(d)
                o = (r.get("Org ID") or "").strip()
                if o:
                    orgs.add(o)
                    org_por_nome.setdefault(n, set()).add(o)
                else:
                    sem_org.add(n)
    # Empresas já entregues nos arquivos de disparo (segurança extra)
    for arq in glob.glob(os.path.join(RAIZ, "*", "*.csv")):
        try:
            with open(arq, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f, delimiter=";"):
                    if r.get("Empresa"):
                        n = norm(r["Empresa"])
                        if n not in nomes:
                            sem_org.add(n)
                        nomes.add(n)
        except Exception:
            pass
    # Só confia no Org ID para descartar quase-duplicado se TODA ocorrência do nome tiver Org ID.
    org_por_nome = {n: o for n, o in org_por_nome.items() if n not in sem_org}
    return nomes, dominios, orgs, org_por_nome


def carregar_bloqueados():
    nomes, dominios, _, _ = carregar_chaves()
    return nomes, dominios


def _dados_json(caminho):
    with open(caminho, encoding="utf-8") as f:
        bruto = json.load(f)
    if isinstance(bruto, list) and bruto and "text" in bruto[0]:
        texto = bruto[0]["text"]
    elif isinstance(bruto, dict) and "text" in bruto:
        texto = bruto["text"]
    else:
        return bruto
    return json.loads(texto[: texto.rfind("}") + 1])


def pessoas_de_arquivo(caminho):
    dados = _dados_json(caminho)
    for p in dados.get("people", []):
        org = p.get("organization") or {}
        org_id = p.get("organization_id") or org.get("id") or ""
        dom = org.get("primary_domain") or org.get("domain") or org.get("website_url") or ""
        yield (p["id"], org.get("name", ""), p.get("title", ""), p.get("has_direct_phone", ""),
               org_id, dom)


def classificar(empresa, org_id, dom, chaves):
    """Devolve ("barrado", motivo) / ("revisar", par) / ("ok", None).
    Prioridade: (a) Org ID, (b) domínio normalizado, (c) nome normalizado / quase-duplicado."""
    nomes, dominios, orgs, org_por_nome = chaves
    n, d = norm(empresa), norm_dom(dom)
    if org_id and org_id in orgs:
        return "barrado", "Org ID"
    if d and d in dominios:
        return "barrado", "domínio"
    if n in nomes:
        return "barrado", "nome"
    for b in nomes:
        if parecido(n, b):
            # Mestre com Org ID diferente do candidato = empresa diferente no Apollo.
            if org_id and org_por_nome.get(b) and org_id not in org_por_nome[b]:
                continue
            return "revisar", b
    return "ok", None


def filtrar_empresas(chaves):
    """Pré-filtro de empresas (stdin: org_id|empresa|dominio). Não grava aprovados.txt."""
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    vistos, ok, barr, rev = set(), [], [], []
    for linha in sys.stdin:
        p = [x.strip() for x in linha.strip().split("|")]
        if len(p) < 2 or not p[0]:
            continue
        o, e, d = p[0], p[1], (p[2] if len(p) > 2 else "")
        res, info = classificar(e, o, d, chaves)
        if res == "barrado":
            barr.append((o, e, info))
        elif res == "revisar":
            rev.append((o, e, info))
        elif o not in vistos:
            vistos.add(o)
            ok.append((o, e, d))
    print(f"EMPRESAS APROVADAS ({len(ok)}) - use estes Org IDs em organization_ids:")
    for o, e, d in ok:
        print(f"  {o} | {e} | {d or '(sem domínio)'}")
    print(f"EMPRESAS BARRADAS ({len(barr)}):")
    for o, e, m in barr:
        print(f"  {o} | {e}  (por {m})")
    print(f"QUASE-DUPLICADOS para revisar ({len(rev)}) - não busque pessoas sem confirmar:")
    for o, e, b in rev:
        print(f"  {o} | {e}  ~  já entregue/bloqueada: {b}")
    print("ORG_IDS=" + ",".join(o for o, _, _ in ok))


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
    chaves = carregar_chaves()
    if args[0] == "--empresas":
        filtrar_empresas(chaves)
        return
    entrada = []
    if args[0] == "--manual":
        sys.stdin.reconfigure(encoding="utf-8")
        for linha in sys.stdin:
            if "|" in linha:
                p = [x.strip() for x in linha.strip().split("|")]
                i, e = p[0], p[1]
                o = p[2] if len(p) > 2 else ""
                d = p[3] if len(p) > 3 else ""
                entrada.append((i, e, "", "", o, d))
    else:
        for a in args:
            entrada.extend(pessoas_de_arquivo(a))

    vistos, aprovados, barrados, revisar = set(), [], [], []
    for pid, empresa, cargo, tel, org_id, dom in entrada:
        res, info = classificar(empresa, org_id, dom, chaves)
        if res == "barrado":
            barrados.append((pid, empresa, info))
            continue
        if res == "revisar":
            revisar.append((pid, empresa, info))
            continue
        ks = {("n", norm(empresa))} | ({("o", org_id)} if org_id else set()) \
            | ({("d", norm_dom(dom))} if norm_dom(dom) else set())
        if ks & vistos:
            continue
        vistos |= ks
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
    for pid, empresa, motivo in barrados:
        print(f"  {pid} | {empresa}  (por {motivo})")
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
