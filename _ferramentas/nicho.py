"""Filtros prontos de nicho por consultor para o apollo_organizations_lookup.

Uso:
    python _ferramentas/nicho.py              -> lista os consultores
    python _ferramentas/nicho.py <consultor>  -> imprime os filtros prontos

Fonte: _ferramentas/nichos.csv (BOM UTF-8, separador ';'), uma linha por consultor:
    Consultor;Pasta;Nicho;SIC;NAICS;Palavras-chave;Cidades extras;Observação;Validado em

Formato das células SIC e NAICS:
    - códigos separados por vírgula: "5191,5083,3523"
    - blocos separados por '/': "5311,5411/8211,8221" = 2 blocos (ex.: varejo / educação)
    - SIC com 4 dígitos; NAICS com 2 a 5 dígitos (o Apollo rejeita 6).

IMPORTANTE: o Apollo aplica E (AND) entre organization_sic_codes e
organization_naics_codes (testado em 2026-11-22: SIC 6552 + NAICS 3323 = 0 empresas).
Por isso este script NUNCA junta SIC e NAICS na mesma consulta: imprime uma linha JSON
por bloco SIC e depois uma por bloco NAICS. Rodar todas as linhas (o lookup é grátis);
as listas se sobrepõem bastante, o filtrar_bloqueados.py elimina repetidas.

Saída (formato fixo):
    CONSULTOR: <nome>
    NICHO: <nicho>
    CIDADES: <lista>
    BLOCOS: <n>
    [SIC 1] {json}
    ...
    [NAICS 1] {json}
    ...
    OBS: <observação>

Regenerar uma linha quando o nicho mudar: editar só a linha do consultor no CSV
(Nicho, SIC, NAICS, Palavras-chave, Observação, Validado em), validando os códigos
novos com apollo_organizations_lookup (grátis) antes de gravar.
"""
import csv
import json
import os
import sys
import unicodedata

CIDADES_BASE = ["Ribeirão Preto", "Araraquara", "São Carlos", "Campinas"]
PORTE = ["1,10", "11,50", "51,200", "201,500"]
_AQUI = os.path.dirname(os.path.abspath(__file__))
# nichos.csv (real, local) tem prioridade; num clone novo cai para a versão de exemplo.
ARQ = os.path.join(_AQUI, "nichos.csv")
if not os.path.exists(ARQ):
    ARQ = os.path.join(_AQUI, "nichos.example.csv")
    print("AVISO: nichos.csv não encontrado; usando nichos.example.csv (consultores fictícios).",
          file=sys.stderr)


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).strip().lower()


def blocos(celula):
    out = []
    for parte in (celula or "").split("/"):
        cods = [c.strip() for c in parte.split(",") if c.strip()]
        if cods:
            out.append(cods)
    return out


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    with open(ARQ, encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.DictReader(f, delimiter=";"))

    if len(sys.argv) < 2:
        print("CONSULTORES:")
        for l in linhas:
            print(f"  {l['Consultor']} - {l['Nicho']}")
        return 0

    alvo = norm(" ".join(sys.argv[1:]))
    achado = [l for l in linhas if norm(l["Consultor"]) == alvo]
    if not achado:
        nomes = ", ".join(l["Consultor"] for l in linhas)
        print(f"ERRO: consultor '{' '.join(sys.argv[1:])}' não existe em nichos.csv. Válidos: {nomes}")
        return 1
    l = achado[0]

    extras = [c.strip() for c in (l.get("Cidades extras") or "").split(",") if c.strip()]
    cidades = CIDADES_BASE + [c for c in extras if c not in CIDADES_BASE]
    base = {
        "organization_locations": [f"{c}, Brazil" for c in cidades],
        "organization_num_employees_ranges": PORTE,
    }
    sic, naics = blocos(l["SIC"]), blocos(l["NAICS"])
    for cods in sic:
        for c in cods:
            if not (c.isdigit() and len(c) == 4):
                print(f"ERRO: SIC inválido '{c}' (precisa ter 4 dígitos)")
                return 1
    for cods in naics:
        for c in cods:
            if not (c.isdigit() and 2 <= len(c) <= 5):
                print(f"ERRO: NAICS inválido '{c}' (2 a 5 dígitos)")
                return 1

    print(f"CONSULTOR: {l['Consultor']}")
    print(f"NICHO: {l['Nicho']}")
    print(f"CIDADES: {', '.join(cidades)}")
    print(f"BLOCOS: {len(sic) + len(naics)}")
    for i, cods in enumerate(sic, 1):
        print(f"[SIC {i}] " + json.dumps({**base, "organization_sic_codes": cods}, ensure_ascii=False))
    for i, cods in enumerate(naics, 1):
        print(f"[NAICS {i}] " + json.dumps({**base, "organization_naics_codes": cods}, ensure_ascii=False))
    if l.get("Palavras-chave"):
        print(f"PALAVRAS-CHAVE (só complemento): {l['Palavras-chave']}")
    print(f"OBS: {l.get('Observação', '')}")
    print(f"VALIDADO EM: {l.get('Validado em', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
