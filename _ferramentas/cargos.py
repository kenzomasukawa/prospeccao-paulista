"""Classifica cargo: ENTRA / NUNCA / PERGUNTA, conforme cargos_regras.csv.
Uso: python cargos.py "Head de Engenharia - Sócio Proprietário"
     python cargos.py --arquivo planilha.csv   (coluna 'Cargo'; lista só o que NÃO é ENTRA)
A primeira regra do arquivo que casar vale; sem regra casando => PERGUNTA.
Quem decide um caso novo é o usuário: ao confirmar, adicionar uma linha em cargos_regras.csv."""
import csv, os, re, sys, unicodedata
AQUI = os.path.dirname(os.path.abspath(__file__))

def _n(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()

def carregar():
    with open(os.path.join(AQUI, "cargos_regras.csv"), encoding="utf-8-sig") as f:
        return [(re.compile(_n(r["Padrão"])), r["Decisão"]) for r in csv.DictReader(f, delimiter=";")]

def classificar(cargo, regras=None):
    regras = regras or carregar()
    t = _n(cargo)
    for rx, dec in regras:
        if rx.search(t):
            return dec
    return "PERGUNTA"

if __name__ == "__main__":
    if sys.argv[1] == "--arquivo":
        regras = carregar()
        for r in csv.DictReader(open(sys.argv[2], encoding="utf-8-sig"), delimiter=";"):
            d = classificar(r["Cargo"], regras)
            if d != "ENTRA":
                print(d, "|", r["Cargo"])
    else:
        print(classificar(sys.argv[1]))
