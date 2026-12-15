# Prospecção Paulista

> **EN summary.** A guard-railed lead-prospecting pipeline built for a student-run consulting
> company in Brazil. An AI coding agent (Claude Code) drives the Apollo.io search, while plain Python
> tools and Claude Code hooks enforce the business rules mechanically: no duplicate companies
> (cascading Org ID → domain → normalized-name key, with near-duplicate review), no credit spent before
> the dedup filter ran, no forbidden AI/waterfall enrichment, and an auditable credit ledger.
> Python stdlib only, 28 tests, a runnable demo with fictional data. No real leads are in this repo.
> Docs below are in Portuguese.

Ferramentas e regras de um fluxo de **prospecção B2B** feito para uma empresa júnior de consultoria
(Paulista Jr.): encontrar empresas e tomadores de decisão em quatro cidades do interior de SP, entregar
**um telefone por lead** para os consultores ligarem e **nunca repetir uma empresa** já prospectada.

Os dados reais (leads, telefones, nomes de consultores) **não estão neste repositório**: ficam locais e
são ignorados pelo git. O que está aqui é o processo, as travas e o código.

## O problema

Prospecção manual tem três falhas caras:

1. **Duplicidade.** Dois consultores ligam para a mesma empresa. A mesma empresa aparece com grafias
   diferentes ("Cooperativa Exemplo" × "Cooperativa Exemplo Regional Federação").
2. **Gasto de crédito.** Cada telefone revelado no Apollo custa crédito. Revelar um contato que seria
   descartado depois (duplicado, cargo errado, empresa fora do porte) é dinheiro perdido.
3. **Regras que dependem de memória.** "Nunca usar enriquecimento em cascata", "só telefone, nunca
   e-mail", "uma pessoa por empresa" — regras que alguém, ou um agente de IA, esquece no meio do dia.

## Decisões de engenharia

| Decisão | Por quê |
|---|---|
| **Regras impostas por hook, não por memória.** `hook_bloqueio.py` roda antes de cada chamada de revelar telefone: nega se algum ID não passou pelo filtro de duplicidade, nega enriquecimento em cascata e nega as ferramentas de IA do Apollo. | Uma regra que só está num prompt é uma sugestão. No hook, a chamada nem sai. |
| **Chave de duplicidade em cascata: Org ID → domínio → nome normalizado.** | O Org ID do Apollo é estável e não varia com grafia; o domínio cobre linhas antigas sem Org ID; o nome normalizado (sem acento, sem Ltda/S/A) é a última rede. |
| **Quase-duplicado não é aprovado nem barrado: vai para revisão humana.** Quando a pessoa confirma que são empresas diferentes, o par fica gravado e não volta a ser perguntado. | Automatizar esse julgamento erraria nos dois sentidos. Perguntar uma vez e lembrar é o meio-termo. |
| **Filtrar antes de gastar.** A descoberta de empresas usa um endpoint gratuito; o filtro de duplicidade roda sobre empresas *e* depois sobre pessoas, sempre antes do reveal pago. | O crédito só é gasto em quem vai entrar na planilha. |
| **Tabela de cargos em CSV (`cargos_regras.csv`), primeira regra que casa vale.** Resultados: `ENTRA`, `NUNCA`, `TALVEZ`, `PERGUNTA`. | Julgamento consistente e auditável; cargo ambíguo vira pergunta, e a resposta vira uma linha nova na tabela. |
| **`disparo.py fechar` valida tudo antes de gravar** e tem `--simular`. Recusa saldo que não seja número, para se sobrar lead além do pedido e faz backup automático antes de escrever. | Três CSVs precisam ficar consistentes (planilha, mestre de bloqueadas, ledger). Valida tudo antes de gravar qualquer um dos três. |
| **Ledger de créditos com saldo real.** Uma linha por disparo. | Permite auditar depois de onde veio o gasto. |
| **Telefone gravado como `'+55...`.** | O Excel trata `+` como fórmula e converte para notação científica; a fórmula `="+55..."` quebra copiar e colar no celular. |

## Fluxo de um disparo

```mermaid
flowchart TD
    A[Pedido: consultor + quantidade] --> B[nicho.py: filtros SIC/NAICS do consultor]
    B --> C[Apollo: lookup de empresas - gratuito]
    C --> D{{filtrar_bloqueados.py --empresas}}
    D -->|barrada| X[descartada]
    D -->|quase-duplicada| R[revisão humana]
    D -->|aprovada| E[Apollo: busca de decisores nas empresas aprovadas]
    R -->|são empresas diferentes| E
    E --> F[cargos.py: ENTRA / NUNCA / TALVEZ / PERGUNTA]
    F --> G{{filtrar_bloqueados.py por pessoa}}
    G --> H[grava aprovados.txt]
    H --> I{{hook_bloqueio.py}}
    I -->|ID fora de aprovados.txt, waterfall ou IA| Y[chamada negada]
    I -->|ok| J[Apollo: revelar telefone - consome crédito]
    J --> K[disparo.py add: só +55, cargo válido]
    K --> L[disparo.py fechar]
    L --> M[(planilha do consultor)]
    L --> N[(mestre de empresas bloqueadas)]
    L --> O[(ledger de créditos)]
```

Os nós em chaves duplas são as travas mecânicas. O que exige julgamento (o nicho, um cargo ambíguo, um
quase-duplicado) fica com uma pessoa ou com o agente, nunca com um script.

## Rodar a demo e os testes

Só precisa de Python 3 (biblioteca padrão). Nenhuma conta do Apollo, nenhum crédito.

```bash
python exemplo/demo.py                      # fluxo completo com dados fictícios
python -m unittest discover -s tests -v     # 28 testes (também funciona com pytest)
python _ferramentas/nicho.py                # lista os consultores de exemplo
python _ferramentas/nicho.py "Consultor A"  # filtros SIC/NAICS prontos para o lookup
```

A demo aponta os scripts para `exemplo/` com a variável `PROSPECCAO_RAIZ`, onde há um mestre de
bloqueadas e uma planilha 100% fictícios (empresas `.example`, telefones inválidos).

## Estrutura

```
CLAUDE.md                   instruções do agente: regras, fluxo, formatos de arquivo
.claude/settings.json       registra os hooks no Claude Code
_ferramentas/
  filtrar_bloqueados.py     filtro de duplicidade (empresas e pessoas), quase-duplicados, pares liberados
  hook_bloqueio.py          trava antes de revelar telefone / waterfall / IA
  cargos.py                 classifica cargo com cargos_regras.csv
  disparo.py                acumula leads e fecha o disparo (3 CSVs, backup, --simular)
  nicho.py                  filtros SIC/NAICS por consultor (nichos.example.csv)
  log_tentativas.py         registra cada reveal para diagnosticar gasto de crédito
  backfill_orgid.py         migração: preenche Org ID em linhas antigas do mestre
exemplo/                    demo com dados fictícios
tests/                      testes do núcleo e do hook
```

## O que não está aqui

- `_global_empresas_bloqueadas.csv`, `_global_creditos_gastos.csv` e as planilhas por consultor
  (contêm contatos e telefones reais).
- `nichos.csv` e `pares_liberados.csv` reais. O repositório traz as versões `*.example.csv`; os scripts
  usam os arquivos reais quando existem.

## Licença

MIT. Cobre o código; o processo de prospecção pertence ao contexto da Paulista Jr.
