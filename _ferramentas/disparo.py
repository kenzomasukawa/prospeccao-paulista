#!/usr/bin/env python3
"""Parte mecânica do disparo (substitui addm.py + write.py).

  add    <disparo>            lê linhas do stdin e acumula no rascunho do disparo:
                              id|empresa|dominio|cidade|nome|cargo|telefone|funcionarios[|DNC[|OrgID]]
                              (DNC vazio = "Não"; OrgID = organization_id do Apollo, opcional)
  fechar <disparo> <Responsável> <Nicho> <Pasta> <pedidos> <lotes> <créditos> <saldo> [--simular] [--cortar]
                              valida e escreve os 3 CSVs (planilha do disparo, mestre de bloqueadas, ledger)

Regras impostas aqui (CLAUDE.md):
  - telefone só +55 (fora do Brasil não entra e a empresa não é bloqueada);
  - cargo classificado por cargos.py: ENTRA passa; NUNCA é recusado; PERGUNTA/TALVEZ só com
    confirmação do usuário (flag --cargos-ok no `add`);
  - duplicidade por Org ID, domínio e nome normalizado (mesma regra do filtrar_bloqueados.py);
  - saldo tem que ser um número real (nunca N/D);
  - se sobrar mais lead que o pedido, para e avisa (use --cortar só se o usuário mandar descartar o excesso);
  - nada é gravado se alguma validação falhar;
  - antes de gravar (nunca em --simular), backup automático do mestre e do ledger em
    rascunho/backup/<nome>.AAAA-MM-DD_HHMM.csv (mantém os 10 mais recentes de cada).
"""
import csv
import datetime
import json
import os
import re
import sys
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
# PROSPECCAO_RAIZ permite apontar para outra raiz (ex.: a pasta exemplo/, usada na demo e nos testes).
RAIZ = os.environ.get("PROSPECCAO_RAIZ") or os.path.dirname(AQUI)
RASC = os.path.join(RAIZ, "_ferramentas", "rascunho")
MESTRE = os.path.join(RAIZ, "_global_empresas_bloqueadas.csv")
LEDGER = os.path.join(RAIZ, "_global_creditos_gastos.csv")
BACKUP = os.path.join(RASC, "backup")
MANTER_BACKUPS = 10
sys.path.insert(0, AQUI)
import cargos  # noqa: E402
import filtrar_bloqueados as fb  # noqa: E402

CIDADES = {
    "Ribeirao Preto": "Ribeirão Preto",
    "Sao Carlos": "São Carlos",
    "Sao Paulo": "São Paulo",
    "Uberlandia": "Uberlândia",
}


def slug(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def sair(msg):
    sys.stdout.reconfigure(encoding="utf-8")
    print("ERRO:", msg)
    sys.exit(1)


def backup_automatico(agora):
    """Copia mestre e ledger para BACKUP/<nome>.AAAA-MM-DD_HHMM.csv e mantém só os MANTER_BACKUPS
    mais recentes de cada. Backups manuais (ex.: *.pre_orgid.csv) não entram na rotação."""
    import shutil
    os.makedirs(BACKUP, exist_ok=True)
    carimbo = agora.strftime("%Y-%m-%d_%H%M")
    padrao = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{4}(-\d+)?$")
    for orig in (MESTRE, LEDGER):
        if not os.path.exists(orig):
            continue
        base = os.path.splitext(os.path.basename(orig))[0]
        destino = os.path.join(BACKUP, f"{base}.{carimbo}.csv")
        k = 2
        while os.path.exists(destino):  # dois fechamentos no mesmo minuto não se sobrescrevem
            destino = os.path.join(BACKUP, f"{base}.{carimbo}-{k}.csv")
            k += 1
        shutil.copy2(orig, destino)
        auto = sorted((f for f in os.listdir(BACKUP)
                       if f.startswith(base + ".") and f.endswith(".csv")
                       and padrao.match(f[len(base) + 1:-4])),
                      key=lambda f: f[len(base) + 1:-4])
        for velho in auto[:-MANTER_BACKUPS]:
            os.remove(os.path.join(BACKUP, velho))


def cmd_add(disp, flags):
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    os.makedirs(RASC, exist_ok=True)
    fn = os.path.join(RASC, disp + ".json")
    dados = json.load(open(fn, encoding="utf-8")) if os.path.exists(fn) else []
    ja = {d["id"] for d in dados}
    regras = cargos.carregar()
    recusados = []
    for linha in sys.stdin:
        linha = linha.strip()
        if not linha:
            continue
        p = linha.split("|")
        if len(p) < 8:
            sair(f"linha incompleta: {linha}")
        i, e, d, c, n, cg, t, emp = p[:8]
        dnc = (p[8].strip() if len(p) > 8 else "") or "Não"
        org = p[9].strip() if len(p) > 9 else ""
        if i in ja:
            continue
        if not t.startswith("+55"):
            recusados.append((e, f"telefone fora do Brasil ({t[:4]})"))
            continue
        dec = cargos.classificar(cg, regras)
        if dec == "NUNCA" or (dec != "ENTRA" and "--cargos-ok" not in flags):
            recusados.append((e, f"cargo {dec}: {cg}"))
            continue
        dados.append(dict(id=i, empresa=e, dominio=d, cidade=c, nome=n, cargo=cg, tel=t, dnc=dnc, emp=int(emp),
                          org=org))
        ja.add(i)
    with open(fn, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    print(f"{len(dados)} leads no rascunho '{disp}'")
    for e, motivo in recusados:
        print(f"  RECUSADO {e}: {motivo}")


def cmd_fechar(args, flags):
    sys.stdout.reconfigure(encoding="utf-8")
    if len(args) != 8:
        sair("uso: fechar <disparo> <Responsável> <Nicho> <Pasta> <pedidos> <lotes> <créditos> <saldo>")
    disp, resp, nicho, pasta, pedidos, lotes, cred, saldo = args
    for nome, v in (("pedidos", pedidos), ("lotes", lotes), ("créditos", cred), ("saldo", saldo)):
        if not v.isdigit():
            sair(f"{nome} precisa ser número (recebi '{v}'). O saldo real vem de apollo_usage_stats_credit_usage_stats.")
    pedidos = int(pedidos)
    pasta_dir = os.path.join(RAIZ, pasta)
    if not os.path.isdir(pasta_dir):
        sair(f"pasta '{pasta}' não existe")
    with open(os.path.join(RASC, disp + ".json"), encoding="utf-8") as f:
        dados = json.load(f)

    with open(MESTRE, encoding="utf-8-sig", newline="") as f:
        campos = next(csv.reader(f, delimiter=";"))
    if "Org ID" not in campos:
        sair("mestre sem a coluna 'Org ID' (rode a migração antes).")
    nomes_bloq, dom_bloq, org_bloq, _ = fb.carregar_chaves()

    saida, vistos, vistos_org, descartados = [], set(), set(), []
    for x in dados:
        dom = fb.norm_dom(x["dominio"]) or slug(x["empresa"])
        org = (x.get("org") or "").strip()
        n = fb.norm(x["empresa"])
        if (org and (org in org_bloq or org in vistos_org)) or dom in dom_bloq or n in nomes_bloq \
                or dom in vistos:
            descartados.append(x["empresa"])
            continue
        vistos.add(dom)
        if org:
            vistos_org.add(org)
        x["dom"] = dom
        x["org"] = org
        saida.append(x)

    if len(saida) > pedidos:
        if "--cortar" not in flags:
            sair(f"{len(saida)} leads para {pedidos} pedidos. Pergunte ao usuário se inclui o excesso; "
                 f"se mandar descartar, rode de novo com --cortar.")
        saida = saida[:pedidos]

    sys.stdout.reconfigure(encoding="utf-8")
    if descartados:
        print("DUPLICADOS descartados:", descartados)
    agora = datetime.datetime.now()
    dia = agora.strftime("%Y-%m-%d")
    arq = os.path.join(pasta_dir, f"{agora.strftime('%Y-%m-%d_%H%M')}_{len(saida)}leads.csv")
    if "--simular" in flags:
        print(f"SIMULAÇÃO: gravaria {len(saida)} leads em {arq} (pedidos: {pedidos}); nada foi escrito.")
        return

    backup_automatico(agora)
    with open(arq, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\r\n")
        w.writerow(["Empresa", "Domínio", "Cidade", "Nicho", "Responsável", "Nome do contato",
                    "Cargo", "Telefone", "DNC", "Data"])
        for x in saida:
            cidade = CIDADES.get(x["cidade"], x["cidade"])
            w.writerow([x["empresa"], x["dom"], cidade, nicho, resp, x["nome"], x["cargo"],
                        "'" + x["tel"], x["dnc"], dia])
    with open(MESTRE, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos, delimiter=";", lineterminator="\r\n")
        for x in saida:
            w.writerow({"Empresa": x["empresa"], "Domínio": x["dom"], "Org ID": x["org"], "Nicho": nicho,
                        "Responsável": resp, "Data": dia, "Status": "Ativo"})
    with open(LEDGER, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\r\n")
        w.writerow([dia, resp, nicho, pedidos, len(saida), lotes, cred, saldo])
    print(f"OK: {len(saida)}/{pedidos} leads -> {arq}")
    if len(saida) < pedidos:
        print(f"ATENÇÃO: faltam {pedidos - len(saida)} leads para o pedido.")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    fl = {x for x in sys.argv[1:] if x.startswith("--")}
    if not a or a[0] not in ("add", "fechar"):
        print(__doc__)
        sys.exit(1)
    if a[0] == "add":
        cmd_add(a[1], fl)
    else:
        cmd_fechar(a[1:], fl)
