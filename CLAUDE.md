# Agente de Prospecção de Leads

> **Sempre ler este arquivo antes de iniciar qualquer tarefa de prospecção de leads.**

## Objetivo
Prospectar leads (empresas + contatos de tomadores de decisão) para uma empresa júnior de consultoria (Paulista Jr.), cobrindo os seguintes municípios/regiões:
- Ribeirão Preto
- Araraquara
- São Carlos
- Campinas

## Critérios de empresa
- Porte: **1 a 500 funcionários**
- Nicho/segmento: segue o nicho definido em cada conversa específica (não há nicho fixo — perguntar ou confirmar o nicho da conversa antes de prospectar, se não estiver explícito)

## Critérios de contato (tomador de decisão)
Buscar apenas contatos com cargos como:
- CEO
- CFO
- Fundador / Founder
- Dono / Owner
- Diretores (qualquer diretoria)
- Sócios

Um nome de contato com aparência genérica (ex: igual ou muito parecido ao nome da empresa, como "Exemplo Civil" na empresa "Exemplo Construção Civil") **não é motivo, por si só, para descartar o lead**. Se o cargo, a empresa (região/porte/nicho) e o telefone revelado atendem aos critérios normalmente, o lead entra na planilha mesmo com nome de aparência genérica.

## Dados a coletar
- **Somente número de telefone.**
- **Nunca coletar e-mails** dos contatos.

## Regra anti-duplicidade
- **Nunca repetir contatos** já prospectados anteriormente (checar lista/base existente antes de adicionar um novo contato).

## Restrições de ferramentas — IMPORTANTE
- **Proibido usar a Apollo AI Research** (ou qualquer funcionalidade de IA integrada do Apollo) para gerar, enriquecer ou validar leads.
- **Proibido usar qualquer outra IA** no processo de busca/prospecção dos leads.
- **Proibido usar Waterfall** (enriquecimento em cascata) do Apollo ou de qualquer outra ferramenta.
- A busca deve ser feita de forma direta/manual via filtros padrão (busca de contatos/empresas, sem recursos de IA ou waterfall acoplados).

## Checklist antes de prospectar
1. Confirmar o nicho da conversa atual.
2. Filtrar empresas por região (Ribeirão Preto, Araraquara, São Carlos, Campinas) e porte (1-500 funcionários).
3. Filtrar contatos por cargo (CEO, CFO, Fundador, Dono, Owner, Diretores, Sócios).
4. Verificar que o contato não está duplicado na base já prospectada.
5. Coletar apenas telefone — nunca e-mail.
6. Não usar Apollo AI Research, nenhuma outra IA, nem Waterfall em nenhuma etapa.

## Fluxo operacional de disparo de prospecção

### Como o disparo é pedido
O usuário informa: **nome da pessoa** (uma das pastas de nicho) + **quantidade** de leads +, opcionalmente, um detalhe específico do nicho para aquele disparo (ex: "Consultor A, 40 leads, foco em máquinas agrícolas"). A pasta de destino é identificada automaticamente pelo nome da pessoa (mapeamento em `_ferramentas/nichos.csv`).

### Filtros de busca (Apollo — sem AI Research, sem Waterfall)
- Região: estritamente as 4 cidades — Ribeirão Preto, Araraquara, São Carlos, Campinas (sem municípios vizinhos/região metropolitana). **A cidade vale pela localização do contato (decisor), usando `person_locations` na busca. A sede da empresa NÃO precisa estar na cidade** — não descartar lead só porque o CNPJ/sede fica em outro município. (Exceções de cidade por consultor ficam na coluna `Cidades extras` de `_ferramentas/nichos.csv` e valem só para aquela pessoa.)
- Porte: 1-500 funcionários.
- Cargos: CEO, CFO, Fundador/Founder, Dono/Owner, Diretores, Sócios.
- Ferramentas permitidas, nesta ordem (a busca de empresas vem **antes** da de pessoas, para que cada decisor chegue com o `organization_id` conhecido):
  1. `apollo_organizations_lookup` (**gratuito**) — localizar empresas por porte + nicho (prefira códigos `organization_sic_codes` / `organization_naics_codes` a palavras-chave, que trazem muito ruído; NAICS aceita no máximo 5 dígitos). Devolve `id` (organization_id) e `domain` (pode vir vazio). Filtra pela **sede** da empresa, então serve só para descobrir empresas; a cidade que vale continua sendo a do decisor (passo 3). Evitar `apollo_mixed_companies_search`, que custa 1 crédito por chamada, a menos que o usuário peça.
  2. **Filtrar as empresas contra bloqueados, sem custo, antes de buscar pessoas**: `printf 'org_id|empresa|dominio\n' | python _ferramentas/filtrar_bloqueados.py --empresas`. O script compara com o `_global_empresas_bloqueadas.csv` (`Status = Ativo`) por (a) Org ID, (b) domínio normalizado, (c) nome normalizado, e devolve `ORG_IDS=...` só com as aprovadas. Antes disso, **o Sonnet descarta as empresas que não são do nicho** (o lookup traz escolas, revistas, advogados etc.). Quase-duplicados só seguem depois de confirmados pelo usuário.
  3. `apollo_mixed_people_api_search` com `organization_ids=[ORG_IDS aprovados]` + `person_locations` (as 4 cidades) + cargos — localizar decisores dentro dessas empresas. O filtro de seniority do Apollo é frouxo (vêm "HR Business Partner" etc.): sempre classificar o cargo com `cargos.py`.
  4. **Segunda barreira, por pessoa, ANTES de revelar telefone**: `python _ferramentas/filtrar_bloqueados.py <busca.json>` (ou `--manual` com linhas `id|empresa|org_id|dominio`). Mantém uma pessoa por empresa e grava os IDs aprovados em `aprovados.txt`. **Esse filtro tem que rodar antes do passo 5** — nunca revelar telefone de uma empresa que já vai ser descartada por duplicidade, senão gasta crédito à toa.
  5. `apollo_people_match` / `apollo_people_bulk_match` com `reveal_phone_number=true` e **`run_waterfall_phone=false`** (nunca ativar; a conta tem Waterfall habilitado e a ferramenta o sugere como padrão — ignorar) — revelar telefone, só para quem passou o filtro do passo 4.
  6. `apollo_webhook_result_show` — buscar o resultado assíncrono do reveal.
- **Nunca** usar ferramentas `apollo_agent_*` (AI Research) nem ativar Waterfall em nenhuma etapa.

### Seleção de telefone
- Priorizar celular/mobile > corporativo/work > outro tipo.
- Apenas **um** telefone por linha na planilha (o melhor disponível).
- Números marcados como DNC (`dnc_status`, "Não Perturbe") **não são excluídos** — entram na planilha normalmente, mas marcados na coluna `DNC` (Sim/Não) para avisar quem for ligar.

### Regra de nunca repetir (bloqueio)
- Bloqueio por **empresa** (não só por contato individual), **global** entre todas as pastas de nicho.
- Chave de identificação, em ordem de prioridade: **Org ID** (`organization_id` do Apollo, estável, nunca varia com grafia), depois **domínio do site** (`primary_domain`), depois o nome normalizado. O Org ID é gravado em toda linha nova; as linhas antigas foram preenchidas por backfill (ver "Backfill do Org ID" abaixo) e as poucas que ficaram sem Org ID seguem protegidas por domínio e nome. Se não houver domínio, usar o **nome normalizado da própria empresa como valor da coluna `Domínio`** no mestre global (ex: `cooperativa-exemplo-regional`, não o texto literal `(sem domínio)`). Usar um placeholder fixo faria duas empresas diferentes sem site colidirem na mesma chave e uma delas sumir incorretamente da checagem de duplicidade.
- Uma empresa só é bloqueada quando um telefone é efetivamente entregue para um decisor (DNC incluso conta como entregue). Se a busca não revelar telefone nenhum, a empresa **não** é bloqueada e fica disponível para tentativas futuras.
- O bloqueio é permanente por padrão. Só é desfeito se o usuário pedir explicitamente, citando o nome ou domínio da empresa — a reativação atualiza o `Status` para `Liberado` no mestre global e vale para todas as pastas.

### Armazenamento (tudo em CSV)
Gerar os CSVs com BOM UTF-8 e separador `;` (ponto-e-vírgula) — não `,` — para abrir corretamente no Excel em português (que usa vírgula como separador decimal e trata `,` como um único campo/acentos quebrados sem BOM).

A coluna `Telefone` deve ser escrita no formato `'+5519900000000` (apóstrofo + número, texto puro, sem fórmula) em vez do número puro — caso contrário o Excel interpreta o `+` como início de fórmula/número e converte para notação científica, corrompendo o telefone. **Não usar o formato `="+55..."` (fórmula entre aspas)**: embora também evite a notação científica, armazenar o telefone como fórmula quebra copiar-e-colar para quem for ligar (no Excel desktop e principalmente no celular, o pessoal não conseguia copiar o número limpo — vinha a fórmula/aspas literais ou a célula não copiava bem). O prefixo `'` é a convenção nativa do Excel para forçar texto: ele oculta o apóstrofo na exibição e deixa o número pronto para copiar, sem aspas internas e sem necessitar do escaping duplo de aspas no CSV.
- **Mestre global**, na raiz do projeto: `_global_empresas_bloqueadas.csv`
  Colunas: `Empresa, Domínio, Org ID, Nicho, Responsável, Data, Status` (Status = `Ativo` ou `Liberado`). Atualizado a cada disparo, de qualquer pasta. O mestre não está no git (`*.csv` é ignorado), por isso há backups em `_ferramentas/rascunho/backup/`:
  - **automáticos**: o `disparo.py fechar` (nunca no `--simular`) copia mestre e ledger antes de gravar, como `<nome>.AAAA-MM-DD_HHMM.csv`, e mantém só os 10 mais recentes de cada;
  - **manuais** (fora da rotação, nunca apagados): `*.pre_orgid.csv`, `*.pre_semdominio.csv`, `*.pre_backfill.csv`. Para restaurar, copiar o backup por cima do arquivo da raiz.
- **Arquivo do disparo**, dentro da pasta da pessoa correspondente, nomeado com data/hora (ex: `2026-11-03_1430_40leads.csv`):
  Colunas: `Empresa, Domínio, Cidade, Nicho, Responsável, Nome do contato, Cargo, Telefone, DNC, Data`.
- **Um único arquivo por consultor por disparo**: ao fechar o disparo, juntar todos os CSVs parciais (lotes) numa só planilha com exatamente o N pedido (ex.: 30 leads), apagando os parciais. Nunca deixar vários arquivos do mesmo disparo na pasta.
- **Ledger de créditos**, na raiz do projeto: `_global_creditos_gastos.csv`
  Colunas: `Data, Responsável, Nicho, Leads pedidos, Leads entregues, Lotes rodados, Créditos gastos, Saldo após`. Uma linha por disparo, atualizado ao final de cada disparo (base dos valores de `mcp_credits` reportados pelo Apollo durante os lotes) — existe para permitir auditar o gasto de créditos depois, já que antes disso não havia nenhum registro persistido.
  A coluna `Saldo após` **nunca** deve ser escrita como `N/D`: ao final do disparo, chamar `apollo_usage_stats_credit_usage_stats` para obter o saldo real de créditos e preencher essa coluna com o valor retornado. Sem isso o ledger não serve pra auditar nada.

### Divisão de trabalho Sonnet/Haiku
Para não gastar tokens do modelo principal (Sonnet) com trabalho puramente mecânico, o fluxo é dividido em duas camadas:

**Fica no Sonnet (exige julgamento):**
- Mapear o nicho da conversa para keywords/NAICS/SIC da busca.
- Decidir se um cargo ambíguo (ex. "Gerente de Operações", "Gestor Comercial") equivale a Diretor/Sócio para fins do critério de contato — **nunca delegar essa classificação para Haiku**, por ser justamente o tipo de julgamento que, se errado, viola a regra de critério de contato do projeto.
- Decidir sobre leads excedentes de um lote (perguntar ao usuário se quer incluir o excesso).

O trabalho mecânico vai para subagentes Haiku 4.5, em **no máximo duas chamadas por disparo** (não uma por etapa — mais chamadas de agente somam overhead de contexto sem ganho real). A duplicidade é a única etapa que precisa rodar antes do reveal (ver Ferramentas permitidas acima), por isso ela vira uma chamada separada das demais:

**Chamada 1 — antes do reveal (pré-filtro de duplicidade):**
- Recebe do Sonnet a lista de **empresas** do lookup já filtradas por nicho (`org_id|empresa|dominio`) e roda `filtrar_bloqueados.py --empresas` (a API não tem filtro nativo de exclusão por empresa/domínio — a filtragem é client-side, pelo script).
- Devolve ao Sonnet os `ORG_IDS` aprovados e os quase-duplicados para revisão. Depois que o Sonnet busca as pessoas com `organization_ids` e classifica os cargos, roda `filtrar_bloqueados.py` no resultado da busca de pessoas (segunda barreira, grava o `aprovados.txt`) — é essa lista que vai para o reveal de telefone.

**Chamada 2 — depois do reveal (seleção + escrita):**
1. **Seleção de telefone**: aplicar a regra fixa de prioridade (celular/mobile > corporativo/work > outro tipo) e marcar a coluna `DNC` (Sim/Não) direto do campo `dnc_status`.
2. **Escrita dos 3 CSVs**: arquivo do disparo, mestre `_global_empresas_bloqueadas.csv` (usando a regra de chave de identificação acima, incluindo o nome normalizado quando não houver domínio) e ledger `_global_creditos_gastos.csv` (com o `Saldo após` real, vindo de `apollo_usage_stats_credit_usage_stats`) — nos formatos descritos em Armazenamento.

Os CSVs reais (disparo + mestre + ledger) ficam só na máquina do usuário e fora do repositório público (ver `.gitignore`); o commit de qualquer arquivo **não** faz parte do fluxo automático do disparo.

### Completar a quantidade pedida
Se, após filtrar duplicados, faltar lead para atingir a quantidade pedida, buscar lotes extras automaticamente (páginas seguintes) até completar o número exato. **Cada lote extra deve ter exatamente o tamanho do déficit real** (quantidade que ainda falta para bater o N pedido) — nunca um lote cheio de 10 "por padrão" ou como margem preventiva. Parar após **3 lotes extras** sem conseguir completar e avisar ao usuário quantos leads foram entregues + que o filtro parece esgotado.

### Teto de segurança
Pedidos de mais de **50 leads** em um único disparo exigem confirmação explícita do usuário antes de gastar créditos — além do aviso de créditos (`mcp_credits`) que o Apollo já exige mostrar em toda chamada que consome crédito.

Essa visibilidade de créditos não pode ser suprimida no meio de um disparo: mesmo quando o usuário já aceitou o custo estimado de um job com múltiplos lotes (e a reconfirmação de aceite não precisa ser repetida), **o total acumulado de créditos gastos deve ser reportado ao final de cada lote** — isso sobrepõe a instrução padrão do servidor Apollo de suprimir avisos repetidos para um job já aceito. É só informe de progresso, não uma nova pergunta de confirmação.

### Trava mecânica contra duplicidade e ferramentas proibidas
Para a regra "filtrar bloqueados ANTES de revelar telefone" não depender de memória, ela é **imposta por hook** (`.claude/settings.json` + `_ferramentas/`):
- **Antes de qualquer reveal**, rodar `python _ferramentas/filtrar_bloqueados.py <arquivo_do_resultado_da_busca.json>`. Ele descarta empresas já bloqueadas, mantém uma pessoa por empresa e grava os IDs aprovados em `_ferramentas/aprovados.txt`.
- O hook `hook_bloqueio.py` **nega** `apollo_people_match` / `apollo_people_bulk_match` com `reveal_phone_number=true` se qualquer ID não estiver em `aprovados.txt`, ou se a pessoa vier sem ID.
- O mesmo hook **nega** `run_waterfall_phone` / `run_waterfall_email` = true e **todas** as ferramentas `apollo_agent_*`.
- Se o resultado da busca vier direto na tela (não salvo em arquivo), refazer a busca (é grátis) até ele ser salvo, ou usar `--manual` com linhas `id|empresa`. **Nunca escolher candidatos "de cabeça".**
- Reveal só de pessoas com telefone provável **e** empresa/cidade/porte conferidos. Números fora do Brasil (DDI diferente de +55) não entram na planilha e a empresa não é bloqueada.
- **Quase-duplicados**: o filtro normaliza o nome (sem acento, sem Ltda/S/A/ME) e, se o nome for parecido mas não igual a uma empresa já bloqueada/entregue (ex.: "Cooperativa Exemplo" × "Cooperativa Exemplo Regional Federação"), **não aprova nem barra**: lista em "QUASE-DUPLICADOS" (e em `_ferramentas/rascunho/quase_duplicados.txt`). Mostrar ao usuário; se ele disser que são empresas diferentes, liberar com `python _ferramentas/filtrar_bloqueados.py --aprovar <id>,<id>` (vale tanto ID de pessoa quanto Org ID do `--empresas`). Nunca revelar telefone de quase-duplicado sem essa confirmação.
- **Pares liberados (memória)**: o `--aprovar` também grava o par (empresa candidata × empresa bloqueada parecida; Org ID quando existir, senão nome normalizado) em `_ferramentas/pares_liberados.csv` (`A;B;Data`, BOM, `;`; local, fora do git — o repo traz `pares_liberados.example.csv`). Nas execuções seguintes esse par **não volta** a aparecer em QUASE-DUPLICADOS. Outra empresa parecida (Org ID diferente) continua indo para revisão. Para desfazer uma liberação, apagar a linha do par no CSV.
- Limite conhecido: a busca de pessoas não traz `organization_id` nem domínio. Por isso a checagem forte é feita **antes**, sobre as empresas (passo 2, `--empresas`), e a busca de pessoas é restrita a `organization_ids` já aprovados. As poucas linhas do mestre sem Org ID (ver backfill) são protegidas só por domínio e nome; o `fechar` confere de novo por Org ID, domínio e nome na gravação.

### Backfill do Org ID (linhas antigas do mestre)
Feito em 2026-11-22 com `_ferramentas/backfill_orgid.py` + `apollo_organizations_lookup` (gratuito, por `q_organization_domains_list`, lotes de 40). Resultado: **534 de 565 linhas com Org ID** (529 preenchidas pelo backfill + 5 que já tinham); 31 sem Org ID = 27 sem domínio válido (chave é nome normalizado) + 4 sem match exato de domínio no Apollo (sem correspondência única). Só se preenche quando exatamente 1 organização tem aquele domínio exato; nenhuma outra coluna é alterada. Relatório em `_ferramentas/rascunho/backfill/relatorio.txt`.
- `python _ferramentas/backfill_orgid.py status` — quantas linhas têm/não têm Org ID.
- `python _ferramentas/backfill_orgid.py exportar` — gera `rascunho/backfill/lote_NN.txt` (40 domínios por lote) só com linhas sem Org ID e com domínio válido.
- Para cada lote: `apollo_organizations_lookup` com `q_organization_domains_list=<domínios do lote>` e `per_page=40`; salvar a resposta em `rascunho/backfill/resultado_NN.json`.
- `python _ferramentas/backfill_orgid.py aplicar` — preenche o Org ID (backup `*.pre_backfill.csv` antes, idempotente).

### Tabela de cargos (julgamento consistente)
Antes do reveal, classificar o cargo com `python _ferramentas/cargos.py "<cargo>"` (ou `--arquivo <csv>`). Regras em `_ferramentas/cargos_regras.csv` (primeira que casar vale):
- `ENTRA`: C-level, fundador, dono, sócio, diretor, presidente, superintendente e, por decisão do usuário (2026-11-24), gerente geral e head.
- `NUNCA`: cargos operacionais/de apoio (assistente, analista, auxiliar etc.).
- `TALVEZ`: coordenador e supervisor — reserva. Só considerar se a empresa não tiver nenhum contato `ENTRA`, e confirmar com o usuário antes do reveal.
- `PERGUNTA`: ambíguos (gerente, gestor, conselheiro, administrador) e qualquer cargo sem regra — **perguntar ao usuário**; ao ser decidido, adicionar uma linha nova na tabela. Nunca delegar essa decisão ao Haiku.

### Script único da parte mecânica (`disparo.py`)
O Claude continua fazendo a busca no Apollo, o reveal e o julgamento de nicho/cargo; o resto é do script:
- Acumular leads de cada lote: `printf 'id|empresa|dominio|cidade|nome|cargo|telefone|funcionarios[|DNC[|OrgID]]\n' | python _ferramentas/disparo.py add <disparo>` (DNC vazio vira "Não"; **sempre passar o OrgID**, senão a empresa entra no mestre sem ele; evitar `|` no nome da empresa). Recusa telefone fora do +55 e cargo `NUNCA`; cargo `PERGUNTA`/`TALVEZ` só entra com `--cargos-ok` (depois de confirmado com o usuário).
- Fechar: `python _ferramentas/disparo.py fechar <disparo> <Responsável> "<Nicho>" "<Pasta>" <pedidos> <lotes> <créditos> <saldo>`. Valida tudo antes de gravar e então escreve os 3 CSVs (planilha única do disparo, mestre, ledger). Recusa `saldo` que não seja número (usar o valor real de `apollo_usage_stats_credit_usage_stats`), para se sobrar mais lead que o pedido (perguntar ao usuário; `--cortar` descarta o excesso) e confere duplicidade por Org ID, domínio e nome normalizado (não detecta quase-duplicado: isso é do `filtrar_bloqueados.py`). `--simular` mostra o que seria gravado sem escrever nada. Antes de gravar de verdade, faz o **backup automático** de mestre e ledger (ver Armazenamento).

### Registro de tentativas (diagnóstico de crédito)
Depois de cada reveal, registrar o resultado de **cada** pessoa tentada (inclusive as que vieram sem telefone, fora do Brasil ou foram descartadas):
`printf 'id|empresa|resultado\n' | python _ferramentas/log_tentativas.py <disparo>`
Resultados válidos: `ok`, `sem_telefone`, `fora_brasil`, `descartado_porte`, `descartado_cargo`, `descartado_duplicado`. O arquivo `_ferramentas/rascunho/tentativas.csv` fica local (ignorado pelo git) e serve para medir de onde vem o gasto de crédito. Não altera o ledger.

### Comandos prontos (para Haiku/execução mecânica)
Ordem fixa de um disparo. Quem executa só roda o comando e lê a saída curta; **julgamento fica com o Sonnet/usuário** (nicho, cargo `PERGUNTA`/`TALVEZ`, "são empresas diferentes?", excesso de leads). Parar e devolver ao Sonnet em qualquer `ERRO:`, `RECUSADO`, `QUASE-DUPLICADOS (n>0)` ou cargo que não seja `ENTRA`.
0. Filtros de descoberta do consultor: `python _ferramentas/nicho.py <consultor>` → rodar `apollo_organizations_lookup` com cada linha JSON impressa (o Sonnet descarta as empresas fora do nicho).
1. Filtrar empresas do lookup (já filtradas por nicho pelo Sonnet), sem custo:
   `printf 'org_id|empresa|dominio\n...' | python _ferramentas/filtrar_bloqueados.py --empresas` → usar a linha `ORG_IDS=...` na busca de pessoas.
2. (Sonnet) `apollo_mixed_people_api_search` com `organization_ids` + `person_locations` + cargos; resultado salvo em arquivo.
3. Classificar cargos: `python _ferramentas/cargos.py "<cargo>"` (ou `--arquivo <csv>`). Só `ENTRA` segue sem perguntar.
4. Segunda barreira antes do reveal (grava `aprovados.txt`):
   `python _ferramentas/filtrar_bloqueados.py <busca.json>` (ou `printf 'id|empresa|org_id|dominio\n' | python _ferramentas/filtrar_bloqueados.py --manual`).
   Quase-duplicado confirmado pelo usuário como empresa diferente: `python _ferramentas/filtrar_bloqueados.py --aprovar <id>,<id>`.
5. (Sonnet) Reveal: `apollo_people_bulk_match` com `reveal_phone_number=true`, `run_waterfall_phone=false`; depois `apollo_webhook_result_show`.
6. Registrar cada tentativa: `printf 'id|empresa|resultado\n' | python _ferramentas/log_tentativas.py <disparo>`.
7. Acumular leads: `printf 'id|empresa|dominio|cidade|nome|cargo|telefone|funcionarios|DNC|OrgID\n' | python _ferramentas/disparo.py add <disparo>` (`--cargos-ok` só com cargo confirmado pelo usuário).
8. Saldo real: `apollo_usage_stats_credit_usage_stats`.
9. Conferir sem gravar: `python _ferramentas/disparo.py fechar <disparo> <Responsável> "<Nicho>" "<Pasta>" <pedidos> <lotes> <créditos> <saldo> --simular`.
10. Gravar (faz backup automático antes): o mesmo comando sem `--simular` (`--cortar` só se o usuário mandar descartar o excesso).

### Tabela de nichos (`_ferramentas/nichos.csv` + `nicho.py`)
- Os códigos SIC/NAICS de cada consultor ficam em `_ferramentas/nichos.csv` (BOM UTF-8, `;`; local, fora do git — o repo traz `nichos.example.csv` com consultores fictícios), já validados com `apollo_organizations_lookup` (grátis). Nunca inventar códigos na hora do disparo.
- Na descoberta de empresas (passo 1 de "Comandos prontos"), rodar `python _ferramentas/nicho.py <consultor>`: imprime uma linha JSON por bloco, já com cidades (base + extras do consultor), porte 1-500 e os códigos. Rodar o lookup com **cada** linha e juntar os resultados antes do `filtrar_bloqueados.py --empresas`. Sem argumento, lista os consultores.
- O Apollo aplica **E** entre SIC e NAICS (juntos, quase nunca voltam empresas), por isso o script nunca os junta na mesma consulta. Na célula do CSV, `,` separa códigos e `/` separa blocos (ex.: varejo / educação / serviços). SIC tem 4 dígitos; NAICS de 2 a 5 (6 é rejeitado).
- Os códigos filtram por **sede** da empresa; a cidade que vale continua sendo a do decisor (`person_locations` na busca de pessoas).
- A precisão dos códigos é de ~10-15 em 15 por consulta: o **Sonnet ainda descarta empresas fora do nicho** (e públicas/órgãos) antes do filtro de bloqueados.
- Quando o nicho de um consultor mudar: o usuário atualiza o nome do nicho e pede os códigos novos. Editar só a linha dele (Nicho, SIC, NAICS, Palavras-chave, Observação, Validado em), testando os candidatos com o lookup (`per_page` 15, até 3 tentativas), mantendo só os que trazem empresas do nicho e anotando em `Observação` o que trouxe ruído. Consultores com o mesmo nicho compartilham os códigos.

### Tudo dentro do projeto
**Manter todos os arquivos desta operação apenas dentro da pasta do projeto** (`PROSPECÇÃO PAULISTA`). Não criar scripts, rascunhos, exports ou cópias em pastas temporárias, `AppData`, Área de Trabalho solta ou qualquer outro lugar.
- Scripts de apoio: `_ferramentas/` (`filtrar_bloqueados.py`, `hook_bloqueio.py`, `log_tentativas.py`, `cargos.py`, `disparo.py`, `backfill_orgid.py`, `nicho.py`; dados: `nichos.csv`, `pares_liberados.csv`, `cargos_regras.csv`).
- Rascunhos de disparo (JSON com contatos e telefones): `_ferramentas/rascunho/` — ignorado pelo git, pois contém telefones.
- CSVs finais: só nas pastas de nicho e na raiz (mestre e ledger), como já definido acima.
- Ao terminar um disparo, não deixar nada fora dessa pasta. Os resultados brutos que o Apollo salva sozinho (`tool-results`) são geridos pelo Claude Code e não são criados por nós.
