#!/usr/bin/env python3
"""Hook PreToolUse do Claude Code - trava mecânica das regras do CLAUDE.md.

Modos (1º argumento):
  reveal  -> nas chamadas apollo_people_match / apollo_people_bulk_match:
             * nega se run_waterfall_phone ou run_waterfall_email for true (Waterfall é proibido);
             * se reveal_phone_number for true, nega se QUALQUER pessoa não tiver
               o ID em _ferramentas/aprovados.txt (isto é, não passou por filtrar_bloqueados.py)
               ou se a pessoa for passada sem ID.
  proibido -> nega sempre (ferramentas apollo_agent_* = Apollo AI Research, proibidas).

Saída: exit 0 permite; exit 2 bloqueia e devolve a mensagem (stderr) ao Claude.
"""
import json
import os
import sys

RAIZ = os.environ.get("PROSPECCAO_RAIZ") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APROVADOS = os.path.join(RAIZ, "_ferramentas", "aprovados.txt")


def negar(msg):
    sys.stderr.write("BLOQUEADO pelas regras do projeto: " + msg + "\n")
    sys.exit(2)


def main():
    modo = sys.argv[1] if len(sys.argv) > 1 else "reveal"
    try:
        dados = json.load(sys.stdin)
    except Exception:
        negar("não consegui ler a chamada para validar; por segurança, bloqueada.")

    if modo == "proibido":
        negar("ferramentas apollo_agent_* (Apollo AI Research) são proibidas pelo CLAUDE.md.")

    entrada = dados.get("tool_input", {}) or {}
    if entrada.get("run_waterfall_phone") or entrada.get("run_waterfall_email"):
        negar("Waterfall é proibido pelo CLAUDE.md. Use run_waterfall_phone=false.")

    if not entrada.get("reveal_phone_number"):
        sys.exit(0)

    ids = []
    if "details" in entrada:
        for d in entrada.get("details") or []:
            ids.append(d.get("id"))
    else:
        ids.append(entrada.get("id"))

    if not ids or any(not i for i in ids):
        negar("reveal de telefone só com o 'id' vindo da busca de pessoas. "
              "Rode antes: python _ferramentas/filtrar_bloqueados.py <resultado_da_busca.json>")

    aprovados = set()
    if os.path.exists(APROVADOS):
        aprovados = set(open(APROVADOS, encoding="utf-8").read().split())
    faltando = [i for i in ids if i not in aprovados]
    if faltando:
        negar("estes IDs não passaram pelo filtro de empresas bloqueadas: "
              + ", ".join(str(i) for i in faltando)
              + ". Rode _ferramentas/filtrar_bloqueados.py (ou --manual) antes de revelar telefone.")
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # entrada inesperada: exit 1 NÃO bloqueia no Claude Code, então nega (falha fechada)
        negar(f"entrada inesperada ({type(e).__name__}); por segurança, bloqueada.")
