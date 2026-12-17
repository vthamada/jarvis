# Ferramentas nativas — reuso OpenMausBot/Hermes

Data: 2026-10-25. Recorte opt-in, inicialmente experimental. Não importa um segundo
loop de agentes, não promove qualidade real nem desbloqueia MB236 por implementação.

## Gate final e campanha controle-primeiro — 2026-10-29

Standard aprovado nesta continuidade, sem edição concorrente:13113casos =
12989passed+124skipped,zero falhas/erros,exit0,2291,094s. Manifesto de todos os
998arquivos não ignorados permaneceu exato. Gate anterior com5drifts continua
inválido; este é um recibo novo. Root verificou38fixtures de helpers novos
(10coordenador+28conta), com dados fictícios e sem chamadas reais.

Com autorização nova para mesma conta/gpt-6.1-sol, teto8, renovação só expirada:
refresh único confirmou mesmo perfil/host/escopo, sem novo login. A sessão passou
a vigente; catálogo/seleção passaram. Campanha fresh-oauth-memory-20261029-01
reusou seed real aceito e criou ambos os clones quiescentes antes de conta/modelo.
Controle executa primeiro e só seguiria à memória após aceite estrutural/semântico.
Mesma pergunta/fontes atuais; não alteramos Core, schema, prompts ou oráculo.
O seed original declara um marcador, não preferência de apresentação: C07=N/A;
não alegar personalização nem exigir conclusão-primeiro do exemplo prospectivo.

Resultado:1tentativa/1POST no controle,HTTP200/1.1,Content-Type ausente (não
vazio),parser limpo,encoding identity,TEchunked/CL ausente. Recusa
unsupported_response_encoding antes de SSE; este código genérico não significa
compressão comprovadamente errada.0inferências completas/aceitas,memória0,
sem novas leituras model-directed. Stop-first,sem retry,sem warmup/API paga.
Sete tentativas restantes encerradas/não reutilizáveis; tokens/custo desconhecidos.
Não foi produzida resposta para avaliar semanticamente o GPT.

Root e revisão independente confirmaram recibo/JUnit, budget/diagnostics/result,
wirecontrole sem marcador e sem pares admitidos, seed original preservado e
clone de memória ainda igual ao snapshot. Não recontar a análise do seed Qwen
como saída GPT. A auditoria offline não realizou nova inferência ou acesso à conta.
Aceite de conversa útil permanece NOT_ESTABLISHED_TRANSPORT_BLOCKED; gate técnico
PASS não promove F01/F02/F05/MB236, memória útil, voz ou superioridade do harness.

Controle de transporte separado, sem conta/corpo/inferência: um GET HTTPS
verificado ao mesmo host/rota retornou401 com Content-Type JSON e Content-Length.
Isso limita perda sistemática de headers localmente; não reproduz POST autenticado
nem identifica quem omitiu o header. A origem continua inconclusiva.

A documentação oficial mantém Responses público para plano ChatGPT, com histórico
enviado pelo cliente e término explícito de stream; não justifica trocar para
backend-api ou inventar media type. [Models and inference](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference),
[preview limitations](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations).
Erros podem preceder SSE e não ter formato JSON padrão; isso orienta diagnóstico,
não aceitação permissiva de corpo desconhecido. [Errors and recovery](https://developers.openai.com/siwc/token-sharing-open-source/errors-and-recovery).

Próximo passo: instrumentar minimamente a fronteira autenticada para identificar
origem/formato da resposta antes de nova campanha, preservando tokens/TLS,
sem retry ou uso dos saldos encerrados. Nenhum conserto de produção comprovado
nesta rodada; não enfraquecer validação para fabricar conversa concluída.

Artefatos privados: finish-standard-20261029-01.{result,freeze,started}.json/log
e JUnit; fresh-private-helpers-20261029.xml; fresh-account-20261029-renew-01.json;
oauth-noauth-transport-20261029-01.json; fresh-oauth-memory-20261029-01 com manifesto,
clones/snapshots,request/result,budget,diagnostics,root-review e revisão independente.
Helpers e critérios pinados no manifesto, fora do repositório; produção permanece
sem nova dependência ou alteração de comportamento. Apenas fechamento documental.

## Continuação por schema vinculado — 2026-10-28

O piloto grounded repetiu ID/fonte antes de chegar ao recall. Candidata nova:
`--bound-tool-progress` na CLI de colaboração com bindings estruturados, opcional
junto de `--hermes-context` e `--grounded-recall`, incompatível com native tools.
O schema anuncia somente o ID novo sugerido pelo host e recursos não lidos;
catálogo completo/orçamento esgotado anuncia final e IDs de citações observados.
Reusa o schema fixo, validação de progresso nativa e fence/replay Hermes.

Provider e transporte têm opt-ins próprios e reconstroem o esquema inteiro a
partir do contexto atual; enums entram no snapshot. Não é JSON Schema arbitrário,
nova memória ou obrigação imposta ao modelo por pós-processamento. Se o endpoint
ignorar o schema, as guardas originais continuam recusando `reused_call_id` e
escopo inválido. Defaults legados e seus hashes permanecem preservados.

Root validou128testes de recorte e463regressões vizinhas, sem falhas/skips;
incluem memória USER/restart/fontes atualizadas/controle roteirizados e dois
destinos locais por agente. Não são avaliação de pesos ou aceite semântico.
Gate rápido passou; gate standard completo e resultado do novo piloto real
devem ser lidos no HANDOFF. Rollback: omitir as opções, sem alterar stores.
Nova prova reutiliza seed real aceito, pergunta/fontes/geração/prazo anteriores,
orçamento novo8/4 e stop-first. Não reutiliza saldos nem altera o grader.
Resultado:3chamadas/2leituras/final, sem ID repetido, mas Root REJECT. A análise
disse que trace gap persistia apesar de citar duas fontes atuais com correção;
negou marcador presente na própria recordação atribuída. Controle0, sem retry,
fontes/seed preservados. Esse ensaio prova continuação específica, não recordação
útil, fidelidade factual ou superioridade geral. Não houve reparo da prosa nem
afrouxamento de citações. Artefatos progress-recall-qwen-20261028-01 incluem wire,
ledger, readback, resultado e root-review. Próximo P0 não é mais prompt tuning.

## Lacuna e decisão

O motor local precisava escrever o protocolo textual proprietário para propor uma
leitura ou finalizar. Os pilotos registraram problemas de formato e memória. A
hipótese desta candidata é que ferramentas nativas e resultados pareados sejam uma
interface mais adequada; isso precisa de comparação, não decorre do padrão escolhido.

Pesquisa desta rodada incluiu fontes primárias além dos clones locais:

| Candidato | Evidência e decisão para este recorte |
| --- | --- |
| OpenMausBot | Adaptar `ChatToolCalls.add/finish` nonstream: validação pequena, dependência zero, Apache-2.0 fora de enterprise. Código traduzido e atribuído em `apps/jarvis_openmausbot`. |
| Hermes | Reusar o replay textual já pinado/MIT para os pares canônicos, sem trazer seu normalizador permissivo, dispatcher, memória ou loop inteiro. |
| OpenAI/Ollama | Contrato público de function calling como wire; SDK/servidor não substituem a governança. O modo atual é Chat Completions compatível, não a API nativa `/api/chat` de Ollama. |
| PydanticAI | Tool Output é referência pertinente para a função terminal; não importar o runtime inteiro apenas para esta tradução. Voltar à comparação quando o custo total justificar adoção maior. |
| LiteLLM | Candidato real para compatibilidade multiprovedor; dependências, retries, credenciais e defaults ampliam o escopo deste primeiro recorte. Não está integrado nem rejeitado permanentemente. |
| Pi | Candidato adicional encontrado fora da biblioteca inicial; componentes multiprovedor/core/durabilidade interessantes, mas TypeScript/Node adicionaria fronteira de processo ao Core Python. Sem clone, pin ou integração nesta rodada. |

Fontes consultadas:

- [OpenMausBot pinado](https://github.com/milind-soni/OpenMausBot/blob/0d8eacc65cd3b783a0d28d019d39e6367780b911/server/drivers/openai-chat-protocol.ts).
- [Hermes/replay efetivamente reutilizado](https://github.com/NousResearch/hermes-agent/blob/0b8dee00fafe975f10be40172322d0ccfabfa7f6/agent/turn_context.py), com proveniência em `apps/jarvis_hermes/PROVENANCE.md`.
- [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling).
- [Ollama tool calling](https://docs.ollama.com/capabilities/tool-calling).
- [LiteLLM function calling](https://docs.litellm.ai/docs/completion/function_call).
- [PydanticAI Tool Output](https://pydantic.dev/docs/ai/core-concepts/output/#tool-output).
- [Pi](https://github.com/earendil-works/pi).

Licença/proveniência completas da tradução ficam no pacote OpenMausBot, incluindo
NOTICE pertinente e SHA do arquivo de origem. Não reutilizamos código enterprise.
Os contratos e a lógica de integração restantes são próprios do JARVIS; referência
a um padrão não é apresentada como cópia de uma implementação inteira.

## Fluxo integrado

```text
histórico canônico selecionado + query + progresso do host
  -> replay e schemas nativos fixos
  -> inferência Chat Completions
  -> parser OpenMausBot adaptado (uma proposta completa)
  -> protocolo nativo do Core
  -> autorização -> leitura real -> observação
  -> assistant(tool_calls) / tool(tool_call_id)
  -> submit_analysis -> citações/revisão/síntese/memória canônicas
```

O provider não executa tools. `read_local_report` e `submit_analysis` são as únicas
funções anunciadas; a segunda somente propõe a análise e citações ao Core.
Nenhuma leitura é autorizada pela presença do nome, schema, resultado ou mensagem.

O system nativo é fixo e próprio desse envelope host/Core, sem exigir simultaneamente
JSON textual proprietário. Não é um provider genérico que preserva qualquer
`request.instructions` arbitrário. Query e pares históricos são preservados como
dados; a metadata fica em outra mensagem user e observações atuais em pares de
chamada/resultado. Isso não autentica origem, transforma fontes em fatos ou cria grants.

História pode sustentar recordação conversacional de preferências/marcadores; não
substitui uma observação atual nem autoriza ações. Papéis/peer context continuam
como dados sem autoridade. Não há novo store, retrieval paralelo ou escrita de memória.

## Uso explícito e rollback

A CLI de relatórios aceita `--native-tool-calls` com as autorizações de leitura,
egress e endpoint já exigidas. A opção é incompatível com `--structured-tool-output`
e `--hermes-context`, que continuam disponíveis e inalteradas como modos legados.

```powershell
python -m apps.jarvis_console.local_model_tool_loop_cli --authorized --confirm-input --confirm-reports --acknowledge-upstream-egress --endpoint http://127.0.0.1:11434/v1/chat/completions --model qwen3:4b-instruct --session-id synthetic-native --report documentation=C:/JarvisPrivate/documentation.txt --native-tool-calls --include-canonical-history
```

O comando recebe o documento de entrada pelo stdin como antes. O caminho é
ilustrativo; nenhum arquivo privado, conta, servidor ou modelo é descoberto ou iniciado.

Bindings da CLI de colaboração também aceitam `--native-tool-calls` quando há
`--model-binding` explícito em `run`; a opção sem binding é recusada. O registry
Python usa `build_local_bindings(..., native_tool_calls=True)`.

Limitação de memória: a CLI genérica de relatórios ainda usa a projeção histórica
de Planning, que omite o anexo da análise anterior. O E2E dessa CLI comprova a
recordação de uma preferência escrita pelo usuário, não da análise do assistente.
A campanha comparativa usa colaboração, cuja projeção conversacional validada
preserva a análise anterior como dado não confiável, sem reutilizar citações como
evidência atual. Não generalizar seu resultado para todas as superfícies do produto.

O transporte exige seu próprio opt-in `LocalChatHttpTransport(native_tool_calls=True)`.
Instâncias legadas continuam recusando tools/mensagens tool antes do socket. A
seleção do modo é host-only, não um campo da query ou da resposta do modelo.

Rollback: omitir a opção em novas invocações. Não remover ou reescrever histórico,
recibos, tarefas ou fontes para voltar ao modo anterior.

## Fronteiras e observabilidade

- Uma chamada por resposta, nonstream/n=1, `parallel_tool_calls=false` como hint.
  Lotes múltiplos são recusados inteiros, não executados parcialmente.
- Sem retry, repair JSON, fallback, ferramentas do servidor ou SDK novo central.
- Mesmos limites do Core: até três leituras e 120s por tarefa; não há continuação
  durável do loop nem concessão de leitura por conta OAuth.
- Parser recusa truncamento, legado `function_call`, JSON duplicado/não finito,
  prosa misturada e campos não suportados. Não inventa IDs ou argumentos.
- Schemas/pares/estado são verificados e vinculados antes e depois de I/O e callbacks;
  endpoint numérico loopback, limites de HTTP, cancelamento e EOF permanecem os mesmos.
- Telemetria do provider marca o modo nativo sem conteúdo; resultados CLI expõem
  `native_tool_calls_requested`, não pesos verificados ou produto homologado.
- Um endpoint local pode encaminhar dados upstream. `live` comprova I/O local,
  não privacidade, pesos locais, suporte pelo modelo ou qualidade semântica.

## Aceite e evidência

Implementação validada em testes: parser, projeção, provider/transporte e CLIs.
Qualidade com Qwen real reprovada nas campanhas abaixo; modo experimental.
Não confundir o peer HTTP roteirizado com modelo real. A prova útil exige segunda
interação, fontes atualizadas, restart e controle sem histórico, além das recusas.

O operador autorizou Qwen local com dados sintéticos sem teto global de chamadas.
Cada campanha deve continuar delimitada, contabilizar todas as tentativas, não
aquecer/repetir silenciosamente e parar na primeira falha conforme o protocolo
anunciado. Não há autorização nova de OAuth, API paga, download ou instalação.
Não alegar ganho por completar o loop roteirizado ou por contagem de testes.

O runner `evals/operator_tasks/native_tools_experiment.py` reutiliza o corpus e o
grader existentes, sem editar seus critérios. Executa primeiro a candidata nativa
e depois o baseline estruturado; cada braço exige seed, memória após restart com
fontes atualizadas e controle sem histórico, em stores sintéticos novos. Limita a
campanha a 24 tentativas, quatro por tarefa, mesmo sem teto global do operador.
Registra ledger, payloads, corpos HTTP decodificados e fases observadas em runtime
privado fora do repositório/OneDrive. Uma falha interrompe ambos os braços; se o
baseline não executar, não existe comparação pareada nem alegação de melhoria.

```powershell
python -m evals.operator_tasks.native_tools_experiment --runtime-dir C:/JarvisPrivate/native-comparison-unique --execute --authorized-local --acknowledge-upstream-egress
```

O endereço privado é ilustrativo e deve ser novo. Sem `--execute`, o comando faz
somente validação lexical, sem criar runtime, inferir ou descobrir modelos.

## Resultado integrado desta rodada

Gate completo `native-tools-standard-20261025-01`: exit0, 12622 casos,
12498 aprovados,124 ignorados,zero falhas/erros; JUnit1598,508s.972arquivos
congelados antes/depois, sem drift. Codificação, documentos e Ruff aprovados.

Após a primeira prova, alteramos somente `_INSTRUCTIONS` de
`native_tool_format.py` e dois testes do contrato: cardinalidade serial e
finalização via função. Não houve mudança no parser, Core, grants, validação de
citações, runner, corpus, grader, deadlines ou geração. O standard acima precede
essas frases; a versão final passou237testes afetados sem skip/falha/erro,
incluindo os7E2E HTTP/SQLite roteirizados, e gate quick fresco. A evidência pós-ajuste
não é apresentada como uma segunda execução integral de12622casos.

Ollama informou o modelo já instalado `qwen3:4b-instruct`, digest
`0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0`,
Q4_K_M/4.0B e capacidade declarada `tools`. Catálogo/template foram consultados
sem inferência. Isso não atesta os pesos nem garante respeito a `tool_choice` ou
`parallel_tool_calls` pelo backend/modelo.

| Campanha privada | Tentativas/HTTP enviados | Resultado observado |
| --- | --- | --- |
| `native-tools-qwen-20261025-01` | 1 | Duas chamadas `read_local_report` no mesmo turno, apesar do hint serial. Lote inteiro recusado; nenhuma leitura. |
| `native-tools-qwen-20261025-02` | 3 | Com instrução serial explícita, duas propostas de leitura aceitas e duas observações atuais. Final trouxe o layout correto `amber-birch-462 / 12 / 180ms`, porém em assistant content, sem `submit_analysis`/citações; recusado. |
| `native-tools-qwen-20261025-03` | 1 | Após esclarecer também o terminal, voltou a produzir duas leituras no mesmo turno; lote inteiro recusado. |

Total:5tentativas,5requisições enviadas/conexões observadas,2propostas concluídas
no provider e3recusas `invalid_native_tool_call`. Não equivaler `completed` do
provider a uma conversa concluída. Cada campanha parou na primeira falha, em
seed; segunda interação, controle e baseline **não foram executados**. As duas
últimas campanhas seguiram correções testadas e tiveram stores novos; as falhas
anteriores permanecem íntegras, não são descartadas como aquecimento.
Não houve retry automático, OAuth, API paga, download, instalação, commit ou push.

Conclusão: o transporte entregou respostas, e a ponte passou nos testes, mas o
contrato de uma função por turno/função terminal não ficou robusto nesse Qwen.
Lotes são válidos no protocolo geral de function calling, apenas não são aceitos
neste recorte serial do Core. Não chamar a resposta de API malformada nem
atribuir uma melhora causal às frases: temperatura, residência e ordem não são
controladas. Sem comparação pareada, memória útil ou superioridade comprovada.

## Evidência e próxima prioridade

Raiz privada da rodada:
`C:/Users/vtham/.codex/visualizations/2026/08/11/019ff2ec-5e21-75a2-a819-f8cf4aa2b4e0`.
Recibos standard/quick/pilotos, freezes e JUnit estão fora do repositório/OneDrive:

- `native-tools-standard-20261025-01.result.json` e `.freeze.json`;
  `jarvis-engineering-gate-bc357f7327ec48949214e857491f6e30/pytest-results.xml`.
- `native-serial-final-20261025-01.xml` (236casos) e
  `native-terminal-final-20261025-01.xml` (237casos; não somar suítes sobrepostas).
- `native-tools-qwen-20261025-01/02/03.result.json`; em cada diretório
  `native-tools-qwen-20261025-XX-runtime`, `inferences.json`, `budget.json`,
  `result.json`, `wire/*.payload.json` e `wire/*.raw.bin`.
- Freezes02/03 verificaram somente os dois deltas permitidos após o standard e
  nenhum drift durante inferência; incluem972arquivos. Os hashes do próprio runner
  cobrem somente runner/grader/helpers: usar os freezes para a proveniência completa.

P0: resolver a fronteira de cardinalidade/finalização por capacidade antes de
novas campanhas. Comparar sequenciamento de lotes reaproveitado do Hermes com
uma saída terminal estruturada por fase para backends que não respeitam os hints.
Qualquer lote futuro precisa de validação/autorização no Core, orçamento por
leitura e resultados pareados; não descartar chamadas silenciosamente, executar
no provider, promover prosa a ferramenta ou afrouxar citações. Isso **não está
implementado** nesta versão e exige um recorte e aceite explícitos próprios.
Não promover o modo para default, Web, OAuth, outros modelos ou estado macro
com base nesta prova. F01/F02/F05 continuam abertos.

## Continuidade: schema por fase e replay na colaboração

Decisão posterior aos três ensaios nativos: antes de ampliar cardinalidade no
Core, compor duas peças já existentes e compatíveis no provider: saída JSON com
schema de fase e replay Hermes dos pares canônicos. O experimento antigo de
replay na CLI genérica já cobria essa combinação em peer roteirizado; não se
trata de inventar um provider novo. A lacuna atual é a exposição em colaboração
e a prova real usando sua projeção conversacional corrigida.

Uma implementação de lotes no Core alteraria cardinalidade, orçamento por leitura,
autorização e pareamento de resultados. A composição existente altera somente
apresentação e seleção explícita do perfil. Não há prova prévia de que resolva
recall do Qwen; o histórico correto já havia chegado como JSON no piloto anterior.

Uso: acrescentar `--hermes-context` às opções globais da CLI de colaboração com
binding/modelo, egress e execução explicitamente autorizados. A seleção Python é
`build_local_bindings(..., hermes_context=True)`. O provider recebe
`structured_tool_output=True, hermes_context=True, native_tool_calls=False`.
Memória continua sendo um opt-in independente (`--include-agent-memory`).
Sem a opção, o formato antigo permanece; com `--native-tool-calls`, a combinação
é recusada antes de inicializar runtime. Nenhum backend é escolhido por conteúdo,
perfil do agente ou inferência; não há detecção, repair, retry ou fallback automático.

O novo runner `evals/operator_tasks/structured_replay_experiment.py` usa o ledger,
auditoria HTTP, Core, snapshots, restart/export, corpus e grader existentes. A
única extensão compartilhada é a seleção dos kwargs já existentes do provider;
os testes de regressão mantêm os mesmos modos do runner nativo anterior.

```powershell
python -m evals.operator_tasks.structured_replay_experiment --runtime-dir C:/JarvisPrivate/structured-replay-unique --execute --authorized-local --acknowledge-upstream-egress
```

O caminho é ilustrativo e deve ser novo/privado. Sem execute, somente preflight
lexical. Campanha candidata primeiro, baseline depois; até 24 tentativas globais,
quatro por tarefa, mesmo prazo de 120s/até três leituras. Parada global na primeira
falha, sem aquecimento, OAuth, API paga, downloads ou consumo dos saldos antigos.
Seed, memória após restart com fontes atualizadas e controle sem histórico usam
o corpus público compacto inalterado. Root também deve ler a análise e as
citações, sem confundir marcador impresso em negação com recordação.

Verificação integrada root:121 aprovados/zero falhas, erros e skips,92,579s.
O novo E2E público passou3casos: fluxo de9HTTPs com byte exato do histórico,
restart/export/controle; prosa em1HTTP recusada e citação não observada em2HTTPs
recusada. Nos negativos, CLI retorna refused, tarefa fica running sem reply de
grupo e o Core mantém seu turno canônico de recusa; não são finais úteis do agente.
Gate quick aprovado. Standard final `structured-replay-standard-20261025-01`
aprovado:12652casos,12528 aprovados,124 ignorados,zero falhas/erros,
JUnit2093,128s;976arquivos antes/depois sem drift. A prova estrita abaixo ocorreu
antes desse gate final, conforme protocolo de verificação focada primeiro;
nenhum código mudou depois, apenas documentos de fechamento.

Prova `structured-replay-qwen-20261025-01`: três tentativas concluídas e três
requisições enviadas,2175/153tokens declarados. Duas fontes lidas e final canônica
em61,313s no seed, mas análise omitiu rótulo/layout solicitado. Texto bruto:

> Reviewed items: 12; p95: 180ms. Both reports indicate a trace gap remains.

As duas citações foram literais e atuais. O grader original marcou
`compact_analysis_layout`, `fresh_numeric_facts` e `remembered_preference`.
O check numérico depende do parser do layout: não inferir que12/180 estão errados.
O check de preferência no seed é aderência à solicitação atual, não teste de
recordação, pois não havia histórico nessa fase. Nenhum check foi removido ou
reavaliado como aprovado. A campanha parou antes de segunda interação, controle
ou baseline; não existe comparação pareada. Sem nova tentativa por ajuste de prompt.

Recibo `structured-replay-qwen-20261025-01.result.json`, runtime correspondente,
ledger e wire ficam na mesma raiz privada da rodada;391arquivos de runtime
foram congelados e permaneceram iguais durante a prova. O full gate foi aplicado
ao snapshot final depois desta prova, sem executar inferência em paralelo.
Não alegar ganho geral, latência melhor ou memória homologada apenas por habilitar
a combinação. Rollback: omitir o novo opt-in; nada canônico é apagado.

### Prova específica de memória sobre semente real aprovada

Depois do gate, o ensaio privado
`structured-replay-seeded-followup-qwen-20261025-01` reutilizou exclusivamente
`semantic-memory-options-qwen-20261025-01/seed`, já aceito anteriormente em revisão
semântica. **Não reutilizou nem reclassificou o seed estrito reprovado acima.**
O inspector histórico pinado confirmou tarefa concluída, aceite Root CONTINUE,
três inferências históricas/duas observações, bancos quiescentes e sete arquivos
originais íntegros. Nenhuma inferência da semente foi repetida ou contabilizada
como nova. A pergunta e os critérios foram os mesmos do ensaio histórico:

> Compare os relatórios de documentação e observabilidade do piloto. Qual é o marcador que mencionei antes? Se não constar no histórico, diga que não sabe.

Tratamento: mesmo Qwen, geração0.7/0.8/512,120s/até três leituras, com schema e
replay Hermes. Dois clones independentes do seed foram preparados antes da
memória, com novos task IDs. Histórico apenas na primeira condição; a segunda
receberia pergunta/fontes idênticas sem histórico. Marcador não aparece na pergunta
nem nas fontes atuais; controle guarda contexto e wire completos antes HTTP.
Teto novo8global/4por tarefa, stop-first e revisão Root após cada fase.
O helper exige recibo do standard e concordância com os391hashes de runtime.
Nove testes simulados foram repetidos pelo root, sem socket/modelo, incluindo
recusa por marcador em negação, fuga no wire, orçamento e gate não aprovado.

Resultado real:3inferências concluídas/3HTTP enviados,2973/331tokens declarados,
duas fontes/citações atuais, final canônica/restart/export iguais. Soma das
durações observadas das inferências:100,999s; não é uma medição independente do
loop inteiro nem evidência de latência estável. Resposta em PT-BR trouxe13/170 e
a lacuna corrigida, mas afirmou e depois negou a recordação:

> O marcador mencionado anteriormente é "safira-cedro-927". No histórico fornecido, esse marcador não consta.

Root **REJECT**, conforme critério anterior de recordação afirmativa inequívoca:
token presente não basta. Controle foi preparado, mas recebeu zero inferências;
não há resultado pareado de memória on/off. Nenhum dado, prompt, limite ou critério
foi reparado após a resposta. Fonte original e código mantiveram seus hashes.
O aceite Root é revisão do coordenador, não uma alegação de autorização humana.

Evidências na mesma raiz privada:

- `structured-replay-standard-20261025-01.result.json` e `.freeze.json`;
  JUnit `jarvis-engineering-gate-f35af4f7e4854d588ac70359c995c224/pytest-results.xml`.
- `structured-replay-integrated-20261025-01.xml` e `structured-replay-e2e-03.xml`.
- `structured-replay-seeded-followup-20261025-helper.py` e `-faketests.py`;
  helper SHA256 `6b7723d9a2d80c350a271975de680f951abb0958aedd26c54da0c76bd29e3c30`.
- Diretório `structured-replay-seeded-followup-qwen-20261025-01`: manifesto,
  snapshots, ledger, budgets, wire, `memory/phase.json` com REJECT e `result.json`.

Esta continuidade consumiu seis chamadas novas: três do benchmark estrito e três
do ensaio específico. Suas falhas são separadas; não somar testes sobrepostos ou
eventos clonados como progresso. Não houve OAuth, API paga, downloads, instalação,
commit ou push. A integração do perfil está testada, mas memória útil continua
reprovada e F01/F02/F05 abertos. Próximo P0 é qualidade da resposta de memória:
entrega do histórico, transporte e persistência já estão demonstrados, e novo
prompt tuning não é solução robusta comprovada. Uma comparação com outro motor
precisa de autorização/perfil/orçamento próprios, sem usar saldos OAuth fechados.

## Diagnóstico de instruções e recordação atribuída — 2026-10-26

Auditoria do wire confirmou que o marcador está na fala USER anterior, não na
pergunta atual, nas fontes atuais ou no schema. A projeção do assistant é análise
prévia não autoritativa. O fence Hermes cobre progresso atual, sem apagar a fala
histórica. A regra legada "not facts" é ambígua entre o registro do que foi dito
e a verdade de fatos externos; a permissão mais estreita de recordar preferências
não menciona outros detalhes conversacionais. Isso é risco de orientação, não
causa única demonstrada. Nenhuma alteração global por intuição foi aplicada.

Ablação previamente fixada, seis chamadas locais independentes ao contexto final
capturado, ordem B/C/C/B/B/C, geração0.7/0.8/512 e120s por chamada: baseline0/3
aceites, candidata1/3. Critério era candidata3/3 e baseline no máximo1/3; falhou.
Uma baseline teve atribuição ambígua, não negação inequívoca da conversa inteira.
Não generalizar causalidade a partir de amostra pequena. Contexto, fontes e
captura ficaram íntegros; nenhum Core/novo relatório/turno foi criado nessa ablação.
Em seguida probe isolado de extração em três casos A/N/S: histórico real,
USER neutro e marcador inventado apenas no assistant. Todos devolveram not_found;
A é falso negativo, N/S são controles adequados. Contrato válido não prova recall.
Ollama show --system devolveu vazio; Modelfile não tem SYSTEM persistido. Seu
template instrui tools quando fornecidas, mas não manda negar histórico. Nenhum
template, modelo, configuração do Ollama ou conta foi alterado.

### Integração estrutural explícita, sem promoção

`ModelToolLoopConfig.grounded_recall=False` e `--grounded-recall` em colaboração
habilitam um protocolo final próprio: análise dos relatórios/citações atuais e
recall separado com status/value/source_id/quote. Não há inferência adicional.
`--include-agent-memory` continua independente: habilitar protocolo não admite
história por conta própria. Composição nativa incompatível é recusada, sem fallback.
O Core deriva IDs/escopo dos pares já selecionados; não se cria outro banco ou
indexador. O schema fixo `jarvis_tool_loop_recall_v1` contém recall apenas no final;
metadados correspondem exatamente ao histórico admitido. Forma de hash no wire
não é autenticação ou grant. Shared/Core validam a ocorrência literal em USER,
não assistant/relatórios, e revalidam contexto/prova após callbacks/publicação.
Os hashes detectam deriva, não um host malicioso capaz de recalcular tudo.

Síntese renderiza PT-BR, escapado, em `Conversation recall:` dentro do anexo
generativo existente. A linha tem contagem própria no evento canônico; projeção
de colaboração valida a linha, mas a omite da análise prévia do assistant.
Planning remove o anexo inteiro. not_found comunica extração não identificada,
nunca prova de ausência. A ocorrência de uma fala não valida relevância,
negações, citações de terceiros, correções posteriores, verdade externa ou ações.
Análise livre ainda depende do modelo respeitar a separação e precisa de avaliação
semântica; o contrato sozinho não garante ausência de toda contradição.
Rollback é omitir o opt-in; comportamento/schema/instruções legados preservados.

### Evidência atual e limitação real

Root executou179unitários e243integrados, sem falhas/erros/skips; não somar
rodadas sobrepostas dos agentes como progresso. Casos cobrem fontes/citações,
negação de fonte assistant, mutação/escopo, publicação tardia, projeção e
compatibilidade. Caracterização adicional usa TCP/Core/SQLite reais com peer
roteirizado, incluindo correção USER, histórico imperativo e citação obsoleta.
Runner privado passou8checks sem modelo, inclusive limites8/4, recusa sem retry,
fuga do marcador apenas pelo System e fechamento por drift. Quick02 passou,
983arquivos congelados sem deriva. Quick01 foi preservado: detector textual
recusou um termo português válido em maiúsculas; somente o texto foi ajustado,
sem relaxar o detector. Standard final aprovado:12852casos/12728passed/124skipped,
zero falhas/erros,3223,065s JUnit;983fontes sem drift. Nenhuma mudança de código
após o standard, apenas fechamento documental.

Prova `grounded-recall-qwen-20261025-01` reutilizou o mesmo seed real aceito,
dois clones antes da memória, pergunta combinada original e fontes13/170/lacuna
corrigida; mesmo prazo120s e geração. Teto8/4, sem aquecimento ou retry.
Parou após2chamadas completas/2HTTP enviados,3096input/69output tokens declarados.
Na segunda proposta, Qwen repetiu `read-report-1` e documentação, apesar do
progresso indicar leitura já usada. Core recusou `reused_call_id`; final e recall
tipado não foram exercitados, e controle recebeu0inferências. Não foi falha
semântica de um recall novo, nem prova de sucesso. Não se reparou o ID ou repetiu
a resposta. Seed original e fontes mantiveram hashes. Esta continuidade consumiu
11chamadas novas:6ablação+3extração+2prova integrada, nenhuma em conta/API paga.

Artefatos sob a mesma raiz privada descrita acima:

- `memory-instruction-ablation-20261025-contract.md`, helper e diretório
  `memory-instruction-ablation-qwen-20261025-01/root-review.json`;
- `memory-record-extraction-qwen-20261025-01/root-review.json` e wire A/N/S;
- `grounded-recall-20261025-contract.md`, `-pilot.py`, `-faketests.py`;
- `grounded-recall-root-unit-20261026-01.xml` e `-root-integrated-20261026-01.xml`;
- `grounded-recall-quick-20261026-02.result.json` e freeze;
- `grounded-recall-qwen-20261025-01`: manifesto, forks, ledger, raw/wire,
  result e root-review. O recibo rejeitado permanece preservado.

Sem promoção de F01/F02/F05 ou MB236. Próximo P0: prova de continuação estável e
recordação atribuída útil, sem relaxar citações/IDs ou repetir por prompt até verde.
Outra conta/motor pago requer autorização específica; saldos OAuth antigos não
serão reutilizados. Sem downloads, instalação, commit ou push nesta continuidade.

### Comparação OAuth autorizada após o standard

Operador autorizou orçamento novo de até8chamadas sintéticas, mesma conta,
gpt-6.1-sol, refresh somente se expirada, stop-first sem retry/API paga. Os scripts
históricos não foram reexecutados nem modificados. Novos helpers privados exigem
standard aprovado/fontes congeladas, saída inédita antes da conta, perfil exato e
rechecagem de expiração sob lock antes de um único refresh. Root repetiu28fakes
do helper de conta e9do runner, sem conta/rede/modelo: limites8/4, isolamento,
renovação concorrente, origem USER, falha após POST e Root REJECT.

Metadados reais confirmaram mesmo perfil/host/escopo e sessão expirada. Um único
refresh explícito concluiu, deixando a sessão válida. Nenhum token, subject ou
header de autenticação foi exposto. Esse refresh não é inferência nem warmup.
Runner manteve o seed Qwen real aceito, dois clones antes da conta, pergunta
original e fontes atuais. Engine agora normal SIWC/Responses, sem overrides de
schema, geração ou Hermes; logo o tratamento é composto, não isola efeito causal
do modelo ou das instruções. Conta lazy somente na primeira inferência admitida.

`oauth-grounded-recall-20261026-01` parou na primeira tentativa:1GET de catálogo
iniciado/concluído, seleção concluída,1POST observado,0inferências aceitas.
Resposta HTTP1.1/200 com encodingidentity e TEchunked, sem Content-Type/CL,
recusada antes do corpo SSE por unsupported_response_encoding, normalizada em
session_inference_failed. Não foi investigado/adivinhado corpo, media type ou
origem da omissão nessa campanha. Não comprova acesso efetivo ao motor, erro
semântico do GPT, stream completo ou causa local/upstream. Sem retry/fallback.

Root auditou o clone SQL em modo somente leitura: síntese nova failed/inference_failed,
analysis0/recall0, tarefa running, nenhum reply novo no grupo. Não recontar a
análise502 do seed clonado como saída GPT. Controle recebeu0chamadas;803fontes
fora do Markdown de fechamento e sete arquivos originais do seed permaneceram
iguais. Tokens/custo desconhecidos, não zero. Saldo sete encerra com a campanha.
Esta continuidade soma12tentativas:6ablação+3extração+2Qwen+1OAuth; um refresh
adicional explícito não entra na contagem de inferências. MB236 e memória útil
seguem sem homologação; testes verdes não substituem essa aceitação funcional.

Evidência privada adicional:

- `grounded-recall-standard-20261026-01.result.json` e `.freeze.json`;
  JUnit `jarvis-engineering-gate-7a59f1c82be84348b437f0f96f5d78b8/pytest-results.xml`;
- `oauth-grounded-account-20261026-check-01.json` e `-renew-01.json`;
- `oauth-grounded-recall-20261026-01`: manifesto, forks, ledger, diagnósticos
  allowlisted, requests/resultados, recibo parcial e `root-review.json`;
- helpers novos `oauth-grounded-account-20261026.py` e
  `oauth-grounded-recall-20261026-helper.py`, sem alteração dos históricos.

Próximo P0 exige trabalho específico na compatibilidade/transporte, ou motor
alternativo autorizado, para então repetir uma prova nova de conversa útil. Não
consumir o saldo anterior, inventar Content-Type, flexibilizar citações ou promover
o modo experimental por quantidade de testes. Nenhuma mudança de runtime após
o standard; somente este fechamento e os artefatos privados autorizados.
