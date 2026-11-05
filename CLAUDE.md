# Agente de Prospecção — PROSPECÇÃO PAULISTA

> **Sempre ler este arquivo antes de iniciar qualquer tarefa de prospecção de leads.**

## Objetivo
Prospectar leads (empresas + contatos de tomadores de decisão) para a região da Paulista Jr., cobrindo os seguintes municípios/regiões:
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
O usuário informa: **nome da pessoa** (uma das pastas de nicho) + **quantidade** de leads +, opcionalmente, um detalhe específico do nicho para aquele disparo (ex: "Migué, 40 leads, foco em máquinas agrícolas"). A pasta de destino é identificada automaticamente pelo nome da pessoa.

### Filtros de busca (Apollo — sem AI Research, sem Waterfall)
- Região: estritamente as 4 cidades — Ribeirão Preto, Araraquara, São Carlos, Campinas (sem municípios vizinhos/região metropolitana).
- Porte: 1-500 funcionários.
- Cargos: CEO, CFO, Fundador/Founder, Dono/Owner, Diretores, Sócios.
- Ferramentas permitidas, nesta ordem:
  1. `apollo_mixed_companies_search` — localizar empresas por região + porte + nicho (keywords/NAICS/SIC).
  2. `apollo_mixed_people_api_search` — localizar decisores por cargo dentro dessas empresas.
  3. `apollo_people_match` / `apollo_people_bulk_match` com `reveal_phone_number=true` e **`run_waterfall_phone=false`** (nunca ativar) — revelar telefone.
  4. `apollo_webhook_result_show` — buscar o resultado assíncrono do reveal.
- **Nunca** usar ferramentas `apollo_agent_*` (AI Research) nem ativar Waterfall em nenhuma etapa.

### Seleção de telefone
- Priorizar celular/mobile > corporativo/work > outro tipo.
- Apenas **um** telefone por linha na planilha (o melhor disponível).
- Números marcados como DNC (`dnc_status`, "Não Perturbe") **não são excluídos** — entram na planilha normalmente, mas marcados na coluna `DNC` (Sim/Não) para avisar quem for ligar.

### Regra de nunca repetir (bloqueio)
- Bloqueio por **empresa** (não só por contato individual), **global** entre todas as pastas de nicho.
- Chave de identificação: domínio do site (`primary_domain`); se não houver domínio, usar nome normalizado da empresa.
- Uma empresa só é bloqueada quando um telefone é efetivamente entregue para um decisor (DNC incluso conta como entregue). Se a busca não revelar telefone nenhum, a empresa **não** é bloqueada e fica disponível para tentativas futuras.
- O bloqueio é permanente por padrão. Só é desfeito se o usuário pedir explicitamente, citando o nome ou domínio da empresa — a reativação atualiza o `Status` para `Liberado` no mestre global e vale para todas as pastas.

### Armazenamento (tudo em CSV)
Gerar os CSVs com BOM UTF-8 e separador `;` (ponto-e-vírgula) — não `,` — para abrir corretamente no Excel em português (que usa vírgula como separador decimal e trata `,` como um único campo/acentos quebrados sem BOM).

A coluna `Telefone` deve ser escrita no formato `'+5519900000000` (apóstrofo + número, texto puro, sem fórmula) em vez do número puro — caso contrário o Excel interpreta o `+` como início de fórmula/número e converte para notação científica, corrompendo o telefone. **Não usar o formato `="+55..."` (fórmula entre aspas)**: embora também evite a notação científica, armazenar o telefone como fórmula quebra copiar-e-colar para quem for ligar (no Excel desktop e principalmente no celular, o pessoal não conseguia copiar o número limpo — vinha a fórmula/aspas literais ou a célula não copiava bem). O prefixo `'` é a convenção nativa do Excel para forçar texto: ele oculta o apóstrofo na exibição e deixa o número pronto para copiar, sem aspas internas e sem necessitar do escaping duplo de aspas no CSV.
- **Mestre global**, na raiz do projeto: `_global_empresas_bloqueadas.csv`
  Colunas: `Empresa, Domínio, Nicho, Responsável, Data, Status` (Status = `Ativo` ou `Liberado`). Atualizado a cada disparo, de qualquer pasta.
- **Arquivo do disparo**, dentro da pasta da pessoa correspondente, nomeado com data/hora (ex: `2026-11-03_1430_40leads.csv`):
  Colunas: `Empresa, Domínio, Cidade, Nicho, Responsável, Nome do contato, Cargo, Telefone, DNC, Data`.
- **Ledger de créditos**, na raiz do projeto: `_global_creditos_gastos.csv`
  Colunas: `Data, Responsável, Nicho, Leads pedidos, Leads entregues, Lotes rodados, Créditos gastos, Saldo após`. Uma linha por disparo, atualizado ao final de cada disparo (base dos valores de `mcp_credits` reportados pelo Apollo durante os lotes) — existe para permitir auditar o gasto de créditos depois, já que antes disso não havia nenhum registro persistido.

### Divisão de trabalho Sonnet/Haiku
Para não gastar tokens do modelo principal (Sonnet) com trabalho puramente mecânico, o fluxo é dividido em duas camadas:

**Fica no Sonnet (exige julgamento):**
- Mapear o nicho da conversa para keywords/NAICS/SIC da busca.
- Decidir se um cargo ambíguo (ex. "Head of Growth", "Gerente Geral") equivale a Diretor/Sócio para fins do critério de contato — **nunca delegar essa classificação para Haiku**, por ser justamente o tipo de julgamento que, se errado, viola a regra de critério de contato do projeto.
- Decidir sobre leads excedentes de um lote (perguntar ao usuário se quer incluir o excesso).

**Vai para um único subagente Haiku 4.5 combinado por disparo** (não um Haiku por etapa — mais chamadas de agente somam overhead de contexto sem ganho real), que recebe do Sonnet os dados já filtrados por nicho/cargo/região e executa, numa só chamada:
1. **Checagem de duplicidade**: ler o `_global_empresas_bloqueadas.csv`, extrair as empresas com `Status = Ativo` (bloqueadas) e filtrar os resultados do Apollo contra essa lista (a API não tem filtro nativo de exclusão por empresa/domínio — a filtragem é client-side, paginando `page`/`per_page` até 100 por página).
2. **Seleção de telefone**: aplicar a regra fixa de prioridade (celular/mobile > corporativo/work > outro tipo) e marcar a coluna `DNC` (Sim/Não) direto do campo `dnc_status`.
3. **Escrita dos 3 CSVs**: arquivo do disparo, mestre `_global_empresas_bloqueadas.csv` e ledger `_global_creditos_gastos.csv` — nos formatos descritos em Armazenamento.

### Completar a quantidade pedida
Se, após filtrar duplicados, faltar lead para atingir a quantidade pedida, buscar lotes extras automaticamente (páginas seguintes) até completar o número exato. **Cada lote extra deve ter exatamente o tamanho do déficit real** (quantidade que ainda falta para bater o N pedido) — nunca um lote cheio de 10 "por padrão" ou como margem preventiva. Parar após **3 lotes extras** sem conseguir completar e avisar ao usuário quantos leads foram entregues + que o filtro parece esgotado.

### Teto de segurança
Pedidos de mais de **50 leads** em um único disparo exigem confirmação explícita do usuário antes de gastar créditos — além do aviso de créditos (`mcp_credits`) que o Apollo já exige mostrar em toda chamada que consome crédito.

Essa visibilidade de créditos não pode ser suprimida no meio de um disparo: mesmo quando o usuário já aceitou o custo estimado de um job com múltiplos lotes (e a reconfirmação de aceite não precisa ser repetida), **o total acumulado de créditos gastos deve ser reportado ao final de cada lote** — isso sobrepõe a instrução padrão do servidor Apollo de suprimir avisos repetidos para um job já aceito. É só informe de progresso, não uma nova pergunta de confirmação.
