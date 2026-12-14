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

--aprovar: libera IDs em aprovados.txt e memoriza o par (candidata x bloqueada parecida, por Org ID
quando houver, senão nome normalizado) em _ferramentas/pares_liberados.csv; um par já liberado não
volta a aparecer em QUASE-DUPLICADOS.

--empresas: pré-filtro de EMPRESAS (saída do apollo_organizations_lookup), antes de buscar
pessoas. Só lista os Org IDs aprovados para usar em organization_ids na busca de pessoas;
NÃO grava nada em aprovados.txt (lá só entram IDs de pessoa).

Backfill (2026-11-22): 534 de 565 linhas do mestre têm Org ID; as 31 restantes (sem domínio ou sem
match no Apollo) seguem checadas por domínio e nome (backfill_orgid.py status).
Na dúvida, desconfie e confira.
"""
import csv
import difflib
import glob
import json
import os
import re
import sys
import unicodedata

# PROSPECCAO_RAIZ permite apontar para outra raiz (ex.: a pasta exemplo/, usada na demo e nos testes).
RAIZ = os.environ.get("PROSPECCAO_RAIZ") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MESTRE = os.path.join(RAIZ, "_global_empresas_bloqueadas.csv")
APROVADOS = os.path.join(RAIZ, "_ferramentas", "aprovados.txt")
PARES = None   # None = <RAIZ>/_ferramentas/pares_liberados.csv (resolvido na hora, segue RAIZ)
QUASE = None   # None = <RAIZ>/_ferramentas/rascunho/quase_duplicados.txt


def _arq_pares():
    return PARES or os.path.join(RAIZ, "_ferramentas", "pares_liberados.csv")


def _arq_quase():
    return QUASE or os.path.join(RAIZ, "_ferramentas", "rascunho", "quase_duplicados.txt")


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


_ORGS_TOTAL = None


def orgs_por_nome_total():
    """Nome normalizado -> todos os Org IDs que o mestre tem para ele (qualquer Status). Usado só
    para montar/conferir a chave dos pares liberados."""
    global _ORGS_TOTAL
    if _ORGS_TOTAL is None:
        _ORGS_TOTAL = {}
        if os.path.exists(MESTRE):
            with open(MESTRE, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f, delimiter=";"):
                    o = (r.get("Org ID") or "").strip()
                    if o:
                        _ORGS_TOTAL.setdefault(norm(r["Empresa"]), set()).add(o)
    return _ORGS_TOTAL


def chave_par(empresa_norm, org_id=""):
    """Chave de um lado do par: Org ID quando existir (único), senão o nome normalizado."""
    if org_id:
        return org_id
    orgs = orgs_por_nome_total().get(empresa_norm, set())
    return next(iter(orgs)) if len(orgs) == 1 else empresa_norm


def carregar_pares():
    """Pares de quase-duplicados já liberados pelo usuário (empresas diferentes)."""
    pares = set()
    if os.path.exists(_arq_pares()):
        with open(_arq_pares(), encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                a, b = (r.get("A") or "").strip(), (r.get("B") or "").strip()
                if a and b:
                    pares.add(frozenset((a, b)))
    return pares


def par_liberado(n, org_id, b, pares):
    if not pares:
        return False
    lado_a = {n} | ({org_id} if org_id else set())
    lado_b = {b} | orgs_por_nome_total().get(b, set())
    return any(frozenset((x, y)) in pares for x in lado_a for y in lado_b)


def classificar(empresa, org_id, dom, chaves, pares=None):
    """Devolve ("barrado", motivo) / ("revisar", par) / ("ok", None).
    Prioridade: (a) Org ID, (b) domínio normalizado, (c) nome normalizado / quase-duplicado.
    Quase-duplicado cujo par já foi liberado (pares_liberados.csv) não volta para revisão."""
    nomes, dominios, orgs, org_por_nome = chaves
    if pares is None:
        pares = carregar_pares()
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
            if par_liberado(n, org_id, b, pares):
                continue
            return "revisar", b
    return "ok", None


def registrar_quase(itens):
    """Anota quase-duplicados para o --aprovar saber o par: 'id | empresa ~ par | chaveA | chaveB'."""
    os.makedirs(os.path.dirname(_arq_quase()), exist_ok=True)
    with open(_arq_quase(), "a", encoding="utf-8") as f:
        for pid, empresa, par, org_id in itens:
            f.write(f"{pid} | {empresa} ~ {par} | {chave_par(norm(empresa), org_id)} | {chave_par(par)}\n")


def ler_quase():
    """id -> (chaveA, chaveB), a ocorrência mais recente vale. Aceita o formato antigo 'id | empresa ~ par'."""
    m = {}
    if not os.path.exists(_arq_quase()):
        return m
    for linha in open(_arq_quase(), encoding="utf-8"):
        p = [x.strip() for x in linha.rstrip("\n").split(" | ")]
        if len(p) < 2 or " ~ " not in p[1]:
            continue
        empresa, par = p[1].rsplit(" ~ ", 1)
        if len(p) >= 4 and p[2] and p[3]:
            m[p[0]] = (p[2], p[3])
        else:
            m[p[0]] = (norm(empresa), norm(par))
    return m


def gravar_pares(novos):
    """Acrescenta pares (A, B) em pares_liberados.csv (BOM, ';', CRLF). Devolve quantos eram novos."""
    import datetime
    existentes = carregar_pares()
    novo_arq = not os.path.exists(_arq_pares())
    gravados = 0
    with open(_arq_pares(), "a", encoding="utf-8-sig" if novo_arq else "utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\r\n")
        if novo_arq:
            w.writerow(["A", "B", "Data"])
        for a, b in novos:
            if a == b or frozenset((a, b)) in existentes:
                continue
            existentes.add(frozenset((a, b)))
            w.writerow([a, b, datetime.date.today().isoformat()])
            gravados += 1
    return gravados


def filtrar_empresas(chaves):
    """Pré-filtro de empresas (stdin: org_id|empresa|dominio). Não grava aprovados.txt."""
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    vistos, ok, barr, rev = set(), [], [], []
    pares = carregar_pares()
    for linha in sys.stdin:
        p = [x.strip() for x in linha.strip().split("|")]
        if len(p) < 2 or not p[0]:
            continue
        o, e, d = p[0], p[1], (p[2] if len(p) > 2 else "")
        res, info = classificar(e, o, d, chaves, pares)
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
    if rev:
        registrar_quase([(o, e, b, o) for o, e, b in rev])
        print("  Se forem empresas diferentes: python _ferramentas/filtrar_bloqueados.py --aprovar <org_id>,<org_id>")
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
        # Memoriza o par (candidata x bloqueada parecida) para não voltar a aparecer como quase-duplicado.
        quase = ler_quase()
        n_pares = gravar_pares([quase[i] for i in ids if i in quase])
        sys.stdout.reconfigure(encoding="utf-8")
        print(f"{len(ids)} ID(s) liberados em aprovados.txt; {n_pares} par(es) novo(s) em pares_liberados.csv")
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
    pares = carregar_pares()
    orgs_rev = {}
    for pid, empresa, cargo, tel, org_id, dom in entrada:
        res, info = classificar(empresa, org_id, dom, chaves, pares)
        if res == "barrado":
            barrados.append((pid, empresa, info))
            continue
        if res == "revisar":
            revisar.append((pid, empresa, info))
            orgs_rev[pid] = org_id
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
        registrar_quase([(pid, empresa, par, orgs_rev.get(pid, "")) for pid, empresa, par in revisar])
        print("  Se forem empresas diferentes: python _ferramentas/filtrar_bloqueados.py --aprovar <id>,<id>")


if __name__ == "__main__":
    main()
