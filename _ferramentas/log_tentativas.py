import os, sys, csv, datetime
# Uso: python log_tentativas.py <disparo>   (linhas no stdin: id|empresa|resultado)
# resultado: ok | sem_telefone | fora_brasil | descartado_porte | descartado_cargo | descartado_duplicado
# Grava em rascunho/tentativas.csv (ignorado pelo git) para medir de onde vem o gasto de crédito.
RESULTADOS = {"ok", "sem_telefone", "fora_brasil", "descartado_porte", "descartado_cargo", "descartado_duplicado"}
RASC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rascunho")
os.makedirs(RASC, exist_ok=True)
fn = os.path.join(RASC, "tentativas.csv")
novo = not os.path.exists(fn)
sys.stdin.reconfigure(encoding="utf-8")
disp = sys.argv[1]
agora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
n = 0
with open(fn, "a", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f, delimiter=";", lineterminator="\r\n")
    if novo:
        w.writerow(["Data", "Disparo", "ID", "Empresa", "Resultado"])
    for linha in sys.stdin:
        linha = linha.strip()
        if not linha:
            continue
        i, e, r = (linha.split("|") + ["", "", ""])[:3]
        if r not in RESULTADOS:
            sys.exit(f"resultado inválido '{r}' (use: {', '.join(sorted(RESULTADOS))})")
        w.writerow([agora, disp, i, e, r]); n += 1
print(f"{n} tentativas registradas em {fn}")
