#!/usr/bin/env python3
"""Backfill do Org ID nas linhas antigas do mestre (_global_empresas_bloqueadas.csv).

  exportar  grava lotes de 40 domínios (linhas com Org ID vazio e domínio válido) em
            rascunho/backfill/lote_NN.txt
  aplicar   lê rascunho/backfill/resultado_NN.json (resposta bruta do apollo_organizations_lookup)
            e preenche o Org ID SÓ quando exatamente 1 organização tem aquele domínio exato.
            Não mexe em nenhuma outra coluna nem na ordem; preserva BOM, CRLF e ';'.
            Backup antes: rascunho/backup/_global_empresas_bloqueadas.pre_backfill.csv.
            Idempotente. Relatório detalhado em rascunho/backfill/relatorio.txt.
  status    quantas linhas têm / não têm Org ID.

Saída curta: só totais ("OK: ..." / "ERRO: ...").
"""
import csv
import glob
import io
import json
import os
import re
import shutil
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
MESTRE = os.path.join(RAIZ, "_global_empresas_bloqueadas.csv")
PASTA = os.path.join(AQUI, "rascunho", "backfill")
BACKUP = os.path.join(AQUI, "rascunho", "backup")
TAM_LOTE = 40


def sair(msg):
    print("ERRO:", msg)
    sys.exit(1)


def norm_dom(s):
    """Minúsculo, sem http(s)://, sem www., sem caminho/barra. Vazio se não parecer domínio
    (vazio, '(sem domínio)' ou chave de nome normalizado sem ponto/TLD)."""
    s = (s or "").strip().lower()
    if not s or s.startswith("("):
        return ""
    s = re.sub(r"^https?://", "", s)
    if s.startswith("www."):
        s = s[4:]
    s = s.split("/")[0].strip()
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}", s):
        return ""
    return s


def ler_mestre():
    """Devolve (linhas_brutas, campos, idx_dom, idx_org). Linhas sem o terminador."""
    with open(MESTRE, "rb") as f:
        bruto = f.read()
    if not bruto.startswith(b"\xef\xbb\xbf"):
        sair("mestre sem BOM UTF-8; não vou mexer.")
    texto = bruto[3:].decode("utf-8")
    if "\r\n" not in texto:
        sair("mestre sem CRLF; não vou mexer.")
    linhas = texto.split("\r\n")
    campos = next(csv.reader([linhas[0]], delimiter=";"))
    if "Org ID" not in campos or "Domínio" not in campos:
        sair("mestre sem as colunas 'Domínio' / 'Org ID'.")
    return linhas, campos, campos.index("Domínio"), campos.index("Org ID")


def parse(linha):
    return next(csv.reader([linha], delimiter=";"))


def serial(campos):
    buf = io.StringIO()
    csv.writer(buf, delimiter=";", lineterminator="").writerow(campos)
    return buf.getvalue()


def cmd_status():
    linhas, campos, idom, iorg = ler_mestre()
    com = sem = sem_dom = 0
    for l in linhas[1:]:
        if not l:
            continue
        r = parse(l)
        if r[iorg].strip():
            com += 1
        else:
            sem += 1
            if not norm_dom(r[idom]):
                sem_dom += 1
    print(f"OK: {com + sem} linhas | com Org ID: {com} | sem Org ID: {sem} "
          f"(destas, sem domínio válido: {sem_dom})")


def cmd_exportar():
    linhas, campos, idom, iorg = ler_mestre()
    doms = []
    for l in linhas[1:]:
        if not l:
            continue
        r = parse(l)
        d = norm_dom(r[idom])
        if not r[iorg].strip() and d and d not in doms:
            doms.append(d)
    os.makedirs(PASTA, exist_ok=True)
    for velho in glob.glob(os.path.join(PASTA, "lote_*.txt")):
        os.remove(velho)
    n = 0
    for i in range(0, len(doms), TAM_LOTE):
        n += 1
        with open(os.path.join(PASTA, f"lote_{n:02d}.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(doms[i:i + TAM_LOTE]) + "\n")
    print(f"OK: {n} lotes, {len(doms)} domínios em {PASTA}")


def _orgs_de(caminho):
    with open(caminho, encoding="utf-8") as f:
        bruto = json.load(f)
    if isinstance(bruto, list) and bruto and isinstance(bruto[0], dict) and "text" in bruto[0]:
        bruto = bruto[0]["text"]
    elif isinstance(bruto, dict) and "text" in bruto and "organizations" not in bruto:
        bruto = bruto["text"]
    if isinstance(bruto, str):
        bruto = json.loads(bruto[: bruto.rfind("}") + 1])
    return (bruto.get("organizations") or []) + (bruto.get("accounts") or [])


def cmd_aplicar():
    # 1. Mapa domínio -> conjunto de (org_id, nome) a partir de todos os resultado_NN.json
    achados, consultados = {}, set()
    arqs = sorted(glob.glob(os.path.join(PASTA, "resultado_*.json")))
    if not arqs:
        sair(f"nenhum resultado_NN.json em {PASTA}")
    for arq in arqs:
        nn = os.path.basename(arq)[len("resultado_"):-len(".json")]
        lote = os.path.join(PASTA, f"lote_{nn}.txt")
        if os.path.exists(lote):
            consultados |= {x.strip() for x in open(lote, encoding="utf-8") if x.strip()}
        for o in _orgs_de(arq):
            oid = (o.get("id") or o.get("organization_id") or "").strip()
            d = norm_dom(o.get("primary_domain") or o.get("domain") or o.get("website_url") or "")
            if oid and d:
                achados.setdefault(d, {})[oid] = o.get("name", "")
                consultados.add(d)

    # 2. Percorre o mestre linha a linha, só troca o campo Org ID
    linhas, campos, idom, iorg = ler_mestre()
    preench, sem_match, ambig, sem_dom, nao_consult, ja_tinha, pulou_formato = [], [], [], [], [], 0, []
    novas = list(linhas)
    for k, l in enumerate(linhas[1:], start=1):
        if not l:
            continue
        r = parse(l)
        if r[iorg].strip():
            ja_tinha += 1
            continue
        d = norm_dom(r[idom])
        if not d:
            sem_dom.append(r[0])
            continue
        if d not in consultados:
            nao_consult.append(r[0])
            continue
        opts = achados.get(d, {})
        if len(opts) == 0:
            sem_match.append(f"{r[0]} ({d})")
        elif len(opts) > 1:
            ambig.append(f"{r[0]} ({d}): " + ", ".join(f"{i}={n}" for i, n in opts.items()))
        else:
            if serial(r) != l:  # linha com aspas/formato fora do padrão: não reescreve
                pulou_formato.append(r[0])
                continue
            oid = next(iter(opts))
            r[iorg] = oid
            novas[k] = serial(r)
            preench.append(f"{r[0]} ({d}) -> {oid}")

    # 3. Grava (só se mudou), com backup prévio que nunca é sobrescrito
    if preench:
        os.makedirs(BACKUP, exist_ok=True)
        base = os.path.splitext(os.path.basename(MESTRE))[0]
        bk = os.path.join(BACKUP, f"{base}.pre_backfill.csv")
        if not os.path.exists(bk):
            shutil.copy2(MESTRE, bk)
        with open(MESTRE, "wb") as f:
            f.write(b"\xef\xbb\xbf" + "\r\n".join(novas).encode("utf-8"))

    os.makedirs(PASTA, exist_ok=True)
    with open(os.path.join(PASTA, "relatorio.txt"), "w", encoding="utf-8") as f:
        for titulo, lista in (("PREENCHIDAS NESTA EXECUÇÃO", preench), ("SEM MATCH", sem_match),
                              ("AMBÍGUAS (mais de 1 organização com o domínio)", ambig),
                              ("SEM DOMÍNIO VÁLIDO", sem_dom), ("AINDA NÃO CONSULTADAS", nao_consult),
                              ("PULADAS (formato da linha fora do padrão)", pulou_formato)):
            f.write(f"== {titulo} ({len(lista)})\n" + "".join(x + "\n" for x in lista) + "\n")
    print(f"OK: preenchidas {len(preench)} | já tinham {ja_tinha} | sem match {len(sem_match)} | "
          f"ambíguas {len(ambig)} | sem domínio {len(sem_dom)} | não consultadas {len(nao_consult)}"
          + (f" | puladas {len(pulou_formato)}" if pulou_formato else ""))
    print(f"Relatório: {os.path.join(PASTA, 'relatorio.txt')}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmds = {"exportar": cmd_exportar, "aplicar": cmd_aplicar, "status": cmd_status}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        print(__doc__)
        sys.exit(1)
    cmds[sys.argv[1]]()
