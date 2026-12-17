# Agentes persistentes, grupos e comunicação — plano de implementação

Data: 2026-10-24. Fila executável: [Execution Backlog](execution-backlog.md).
Este documento detalha o recorte; não cria outra fila ou estados macro.

## Resultado de produto

O usuário poderá manter agentes com identidade e responsabilidade, conversar
individualmente ou em grupos por projeto, observar quem está trabalhando,
delegar entre agentes e receber resultados sem copiar contexto entre chats.
Core soberano não significa um único agente: identidade, governança, memória
e publicação continuam nativas, com vários participantes e modelos possíveis.
Uma fonte canônica não significa que todos possam ler todos os contextos.

O primeiro recorte começa a fundação persistente e sua entrega pelo Core.
Não equivale ainda a agentes LLM personalizados, colaboração autônoma, Web UI,
multiusuário autenticado, scheduler ou melhoria de qualidade comprovada.

## Referências, reuso e decisão

Atualização de referências em 2026-10-27: a
[comparação Nightly/CopilotKit/OpenMausBot](agent-workspaces-comparison-2026-10-27.md)
distingue os dois projetos chamados OpenBot e registra filas/sessões, delegação,
providers e voz. A Nightly usa licença não comercial; não presumir autorização
de cópia comercial. O estudo não altera as fases/aceites deste plano nem
substitui a implementação nativa ou os experimentos já registrados.

- OpenBot: revisão
  [46642d6c91daa663bccff673595f4e12a419a496](https://github.com/CopilotKit/OpenBot/tree/46642d6c91daa663bccff673595f4e12a419a496),
  licença MIT. Referências examinadas: [perfis](https://github.com/CopilotKit/OpenBot/blob/46642d6c91daa663bccff673595f4e12a419a496/docs/coworkers.md),
  [grupos](https://github.com/CopilotKit/OpenBot/blob/46642d6c91daa663bccff673595f4e12a419a496/server/src/channels/group.ts),
  [delegação tipada](https://github.com/CopilotKit/OpenBot/blob/46642d6c91daa663bccff673595f4e12a419a496/server/src/agents/handoff-tool.ts)
  e testes de grupos. Mensagens têm autoria; delegação nomeia tarefa, restrições
  e resultado esperado; encadeamento tem limites e entrega durável.
- Grok Bot: [bots persistentes](https://docs.x.ai/grok-bot/bots),
  [colaboração](https://docs.x.ai/grok-bot/chat-and-collaboration),
  [Team Bots](https://docs.x.ai/grok-bot/team-bots) e
  [skills/rotinas](https://docs.x.ai/grok-bot/skills-routines-and-automations).
  Funcionalidades documentadas, não código aberto nem benchmark independente.
- Não confundir chat de grupo, execução paralela e agente compartilhado.
  O grupo OpenBot examinado executa os destinatários de um envio em sequência;
  sem destinatário explícito todos respondem. Esse broadcast não será nosso
  default. Mensagens entre agentes não são instruções administrativas.

| Opção | Custo/compatibilidade | Decisão deste recorte |
| --- | --- | --- |
| Incorporar OpenBot inteiro | TypeScript/Bun/PostgreSQL/Intelligence e outro loop/store; exige migração arquitetural | Não ativar implicitamente |
| Extrair seus módulos diretamente | Forte acoplamento de storage, identidade e execução; não são biblioteca Python isolada | Reavaliar por componente, sobretudo UI/browser/AG-UI |
| Adaptar semântica sobre contratos/serviços nativos | Reusa MemoryService, governança, handle_input e síntese; nenhuma dependência central nova | Escolhida para a fundação local |

Este slice adapta padrões e contratos de produto; não alega ter copiado código
OpenBot nem ter integrado sua plataforma. O replay Hermes já existente continua
experimento separado/default-off. Origem e aviso MIT devem ser preservados se
uma extração de código posterior os exigir.

## Fases e aceites

### 1. Fundação local executável — verificada localmente

- Perfis persistentes com nome, função, referência de modelo e pausa/ativação.
- Grupos privados do operador com dois a oito agentes e histórico com autoria.
- Mensagem humana, grant explícito entre agentes, tarefa estruturada, claim,
  execução pelo Core e publicação da resposta canônica atribuída ao destinatário.
- Todas as tabelas no mesmo SQLite da memória nativa. Autorização antes do
  lazy schema; backend não suportado recusa, sem fallback silencioso.
- IDs idempotentes com conteúdo exato; conflito recusa, sem sobrescrever.
- Limites de profundidade, filhos e descendentes; sem autodelegação ou ciclos.
- Cancelamento, pausa ou revogação impede publicação tardia. Tarefa running
  após queda não é reexecutada automaticamente: resultado é incerto.
- Eventos de colaboração na transação da mudança, sem texto bruto dos usuários.
- CLI local com runtime privado explícito e conteúdo omitido por padrão.

O perfil não concede grants e model_ref não seleciona provider nesta fase.
Role/constraints/expecting ficam como contexto inerte; não prometer que alteram
o comportamento do modelo. A task exata entra no Core assist_only, sem escopo
operacional; a mensagem de resposta vem da síntese e do registro canônicos,
nunca de um endpoint público que aceite um speaker arbitrário.

Aceite: criar agentes/grupo, enviar, autorizar delegação, executar, reiniciar,
ler a mesma resposta e observar os mesmos estados/eventos; provar isolamento
por proprietário, deduplicação, corrida de claim, recusa de grant e cancelamento.
O teste scripted/Core prova integração, não qualidade real ou autonomia LLM.

Rodada local:312testes integrados verdes e standard12005passed/124skipped/
0failed/0errors;13hashes sem drift. Resultados e limites no
[runbook](../operations/persistent-agents-and-groups.md). Fases2–4 não entregues
por inteiro; a fatia local da fase2 é detalhada abaixo.

### 2. Conversa e colaboração por modelo — fatia local verificada, aceite real pendente

Implementação iniciada nesta rodada: registry host-bound por model_ref, contexto
isolado por invocação com papel/restrições/expectativa, handoff de final canônica
dirigida e projeção opt-in de memória entre tarefas do mesmo agente/grupo.
Reutiliza provider/reader/loop/seleção histórica nativos; importar outro runtime
não resolve a lacuna local e duplicaria autoridade. Nenhuma dependência nova.
O fluxo CLI/TCP/Core/SQLite já foi exercitado com peers roteirizados, dois modelos
distintos e controle sem histórico; isso não comprova obediência de pesos reais.
Resultados de gate e campanha ficam no runbook, não nesta descrição de desenho.
Correções de geração e projeção passaram no standard de25/10; Qwen ainda reprovou
recordação/semântica e OAuth parou antes SSE. Não fechar qualidade por estrutura.

Não implementados neste slice: menções, scheduler, paralelismo automático,
orçamento global de grupo e agentes delegando autonomamente pelo modelo.

- Projeção nativa explícita de papel/tarefa/contexto permitido no loop já
  existente; seleção de provider/modelo pelo host, não por conteúdo recebido.
- Mensagens dirigidas, resposta a mensagem e solicitações tipadas entre agentes.
- Separar histórico privado do agente, transcrição do grupo e fatos compartilhados.
- Paralelizar tarefas independentes; revisão e síntese respeitam dependências.
- Um orçamento global do trabalho limita também as delegações e inferências.
- Usar três agentes em uma tarefa sintética útil; evidências/citações atuais,
  preferência lembrada após reinício e controle sem histórico continuam exigidos.

### 3. Experiência Web

Atualização2026-11-16: chat coletivo com destinatários/@menções, memória compartilhada
do grupo, ferramentas e repasses humanos autorizados integrado sobre a base nativa.
Ver [operação/aceites](../operations/web-group-chat.md) e HANDOFF para gate corrente.
Ainda não inclui autodelegação do modelo, execução paralela, vários motores,
multiusuário remoto ou voz de grupo. Não reclassificar toda esta fase como pronta.

Atualização2026-11-15: criação/nome/papel/model alias default, pausa/ativação,
conversa individual com afinidade persistente e configuração de grupos chegaram
à UI como opt-in --agent-profiles. A fatia preserva diálogo/ferramentas/memória;
validação e limites no [runbook Web](../operations/web-agent-profiles.md) e HANDOFF.
Não fecha esta fase: edição/arquivamento, vários motores, chat coletivo/menções e
coordenação paralela continuam pendentes. Grupos configurados não são executores.

- Criar/editar/pausar agentes e abrir chats/grupos na UI existente.
- Mostrar autores, tarefa/responsável, estados reais, bloqueios e aprovações.
- Preservar visual cinematográfico; animação não representa trabalho inexistente.
- Autenticação/membros, convites e revogação antes de expor grupos a outras pessoas.

### 4. Trabalho recorrente e aprendizado

- Conectar fila de colaboração ao job-service, com fencing/recibos e reconciliação.
- Rotinas/eventos autorizados, notificações e canais móveis; nada roda só por
  esconder um agente ou fechar a janela.
- Processo bem-sucedido pode propor skill versionada; testes/revisão/publicação
  explícitos, com rollback. Não é alteração de pesos nem autopromoção de código.

## Frentes independentes desta rodada

| Responsável | Ownership | Evidência |
| --- | --- | --- |
| Agente memória | Novo repository colaboração e testes | SQLite real, restart, atomicidade, tenant/grants |
| Agente Core | Fachada e lazy wiring Memory/Core, testes E2E | Governa antes de I/O; handle_input e final exata |
| Agente conversa | Orientação de intenção/preferência no loop e testes | RED/GREEN; protocolo e recusas preservados |
| Integrador | CLI, plano/fila/HANDOFF, regressão integrada | CLI pública e standard completo |

WIP integrado replanejado, sem depender de MB236. Nenhum novo commit/push,
login, instalação externa ou chamada a modelo real é implícito neste plano.

## Verificação e limites

Executar testes focados e E2E, depois
`python tools/engineering_gate.py --mode standard`. O gate usa temporário novo
fora do checkout e guarda JUnit; não usar prefixos excluídos pelo scanner.
Não relaxar guardas para obter aprovação e não rotular contagem de testes
como ganho de inteligência. Registrar resultados reais no HANDOFF/runbook.

Rollback: não usar a nova CLI/fachada. Tabelas aditivas ficam inertes; não apagar
stores, migrar memória para OpenBot ou ativar executores externos. A primeira
versão é host-local: authorized-local é consentimento do operador, não login,
prova de identidade humana ou autorização para ferramentas externas.
