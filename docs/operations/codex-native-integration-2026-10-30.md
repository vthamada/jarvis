# Integração nativa Codex — 2026-10-30

## Ativação Web UI por perfil JSON — 2026-11-15

Perfil privado novo web-lexical-profile-20261115-01.json usa o loader v3 existente,
interaction_scope=dialogue_tools, include_canonical_history=true e
include_lexical_history=true. Cinco turnos da campanha; perfil de controle separado
tem histórico/lexical=false e um turno. Ambos selecionam a mesma conta nativa e
gpt-6.1-sol, CLI revisada4b3286e3, dois relatórios sintéticos e timeout100s.
Flags de startup continuam --authorized --enable-native-conversation
--native-conversation-profile; não há flag nova escolhida pelo browser, caminhos
livres, migração de memória ou ampliação de permissões. Não reutilizar os perfis
de uma campanha encerrada: limite em memória de um servidor não é nova autorização.

Teste JSON->HTTP/Core passou2/2, regressão focada125pass. Ensaio browser fixture01
passou6simulados/4interações: consentimento por pergunta, saudação, duas leituras,
recordação USER distante após ferramentas, GET-only recovery e controle vazio.
Resposta exibida igual à final Core; mesmo store com13originais preservados/16rows.
QA1672x942/390x844 sem overflow/pageerror, fontes recolhidas;401 inicial esperado.
Browser plugin ausente; MCP Playwright com perfil ocupado foi preservado, usado
Playwright/Chrome já instalado com perfil headless temporário próprio, sem downloads.
Ensaio simulado não é evidência de inteligência de modelo. Standard novo passou
13.813aprovados/124pulados, zero falhas/erros,1.063fontes/15inputs sem drift.

Prova REAL web-lexical-native-live-20261115-01 passou6/6turnos/4interações, mesma
conta/gpt-6.1-sol: saudação, duas leituras e comparação correta, recuperação da
declaração USER distante após ferramentas, controle sem histórico com abstenção.
Cada envio saiu do formulário com consentimento, sem POST direto do host. Texto
renderizado igual à final Core; fontes recolhidas e consentimento limpo após envio.
GET de recuperação preservou ticket/chat sem novo POST ou inferência. Request da
memória tem a declaração USER original com respostas do assistente omitidas;
controle não tem history e tem conversation_recall.records vazio.
SQLite read-only:16rows/13originais preservados/um sujeito e sessão, mesmo Core.
Seis snapshots completed/closed/cleanup confirmado, sem retry/itens nativos não
permitidos observados. Perfis/workers/HTTP/browser próprios encerrados; slots e
runtimes vazios. Budget6/6 fechado, zero sobras; não reutilizar perfil/campanha.
Chrome157/desktop1672x942/mobile390x844 sem overflow horizontal/pageerror; único
erro console foi401 esperado de /api/session antes do pareamento. Fotos/QA privadas.
Sem API paga/login manual novo/retry JARVIS/cotas antigas; upstream Codex desconhecido.
Perfis e bancos anteriores não foram reescritos/migrados/apagados. Ativação do novo
perfil não muda o default dos demais. Voz/ASR/microfone/full-duplex não executados;
aceite sintético finito, não memória semântica geral ou operação irrestrita.

## Histórico lexical opt-in — 2026-11-15

Um perfil NOVO pode incluir `"include_lexical_history": true`, além de
`"include_canonical_history": true`. Ausência da opção preserva a janela recente
anterior. A opção existe nos perfis v1/v2/v3 e nas configurações internas dos
loops; nunca é recebida da pergunta ou payload do browser. Não reabrir nem
reescrever perfil/orçamento de campanha encerrada para habilitá-la.

O Core lê no máximo100 turnos da mesma sessão, filtra sujeito/sensibilidade e
reutiliza o seletor lexical existente sobre cópias USER-only. Respostas/planos
não influenciam o ranking nem voltam como declaração do usuário. Repetições
literais são deduplicadas, sem normalizar o texto admitido. O melhor candidato
lexical e contexto recente competem pelas mesmas três vagas/4.000 caracteres;
não há clipping nem garantia de que todas as últimas três interações permaneçam.
Frescor30dias vale para candidatos lexicais; fallback recente mantém a política
anterior. Consulta sem match não prova ausência semântica. Não resolve versões,
correções ou revogação de fatos: recupera declarações, sem autoridade operacional.
Os hashes das cópias servem só ao lookup interno; a atribuição do protocolo
continua validando bytes literais USER fornecidos pelo Core, não identidade do autor.

Flag literal booleana requer histórico ativo e, no loop de ferramentas, recall
grounded. Parent/child/factory são vinculados; contexto de agente ou histórico
externo não se mistura à busca ampliada. Eventos só acrescentam estratégia e
contagens, sem consultas, conteúdo ou refs das projeções.

Provas locais:380 checks amplos,47 finais e HTTP/Core/SQLite/restart com fonte
distante após ferramentas/controle vazio. Ensaio novo do runner passou6/4 com
budget fechado e recursos quiescentes; não é evidência de modelo real. Novo
standard01 passou: 13.810 aprovados/124 pulados, zero falhas/erros e sem drift nas
1.062 fontes/nove inputs privados congelados. Recibo lexical-standard-20261115-01;
retenção removeu 1,37 GiB de payload próprio, preservando JUnit e recibo (2,52 MiB).
Prova nativa até seis turnos foi concluída e encerrada em 6/6, conforme abaixo.
Revisão/admissão da CLI instalada4b3286e3 foi autorizada e concluída: versão
0.167.0-alpha.3.2, 470 schemas e initialize/thread efêmera readonly em perfil vazio.
Mudanças opcionais em áudio, humanCommand, guardianReview, seções, sample e
telemetria não alteram o fluxo texto/guardas usados. Nenhuma conta, login ou turno
na revisão; processo/leitores encerrados. Apenas o hash nativo foi admitido:
relay/catálogo permanecem iguais. RED duas falhas esperadas; GREEN156 nativo/Core/
memória. Helpers02: oito checks/ensaio fixture03 de seis chamadas simuladas passaram,
sem conta/modelo, com budget fechado e recursos quiescentes. Recibos da revisão em
codex-native-review-20261115-01. Standard02 após admissão passou: 13.811 aprovados/
124 pulados, zero falhas/erros, 1.062 fontes/12 inputs privados sem drift.

Campanha REAL lexical-native-live-20261115-01 passou no mesmo Core/store:
baseline recente respondeu não saber; duas leituras reais de arquivos sintéticos
e comparação correta (13 itens/p95 de170ms); pergunta posterior recuperou a
declaração USER distante; controle respondeu não saber sem history no request e
com conversation_recall.records vazio. Memória usa a fonte USER original, não
respostas do assistente. SQLite read-only confirmou 16 registros/12 originais
preservados e um sujeito/sessão. Seis snapshots completed/closed, sem retry ou
itens nativos não permitidos observados; revisão semântica nas quatro fases.
Budget fechado6/6/zero sobras; perfis parados, runtimes e slots próprios vazios.
Sem API paga/login manual novo/cotas antigas; renovação/requisições internas são
gerenciadas pelo Codex e o número upstream permanece desconhecido. O integrador
JARVIS não deve ler/extrair auth.json nem reabrir esta campanha. A prova é Core/
texto: não promove
browser/voz/full-duplex/memória semântica geral. Perfis existentes não foram ativados.

## Prova browser real concluída após corrigir a espera — 2026-11-06

Campanha web-natural-tools-live-20261106-01 passou6/6turnos nativos/4interações:
saudação, duas leituras/comparação automática, lembrança literal USER posterior e
controle com “não sei” sem histórico. Mesmo Core/store/sujeito/sessão, quatro
finais persistidos; seis snapshots completed/closed, sem native_items/retry
observado. Canonical history/recall/tools vazios no request de controle; memória
existente preservada. Cada envio saiu do formulário consentido, não POST do host.

Comparação correta13itens/p95 de170ms chegou sem recuperação manual. Recuperar
o mesmo ticket foi conferido sem novo POST/modelo. Detalhes recolhidos, desktop
1672x942/mobile390x844 sem overflow horizontal/erro JS;401 inicial esperado.
Playwright MCP porque Browser plugin ausente; screenshots/QA privados no diretório
da campanha. UI e backend próprios encerrados; orçamento fechado sem sobras.

Standard02 novo passou13.735pass/124skip, zero erros/falhas, fonte1055/private22
sem drift. Quick/preflight, ensaio browser simulado6/4 e auditorias before-live/
before-docs passaram. Mesmo modelo/conta, sem API paga, novo login manual, retry,
aquecimento ou cotas antigas; pedidos internos do Codex continuam desconhecidos.
O gate01 e browser4/6 anteriores permanecem falhos/parciais; diagnóstico de startup
Windows agora é preservado, mas causa original não está determinada.

Voz foi adiada pelo operador por RAM; nenhuma síntese/microfone/ASR ou troca da R0.
Não é prova de full-duplex, memória semântica geral ou uso ilimitado do modelo.

## Browser real: comparação recuperada após limite da UI — 2026-11-06

Campanha web-natural-tools-20261105-01 fechou parcial: quatro turnos nativos,
duas interações, quatro snapshots completed/closed; duas reservas encerradas.
O formulário real exibiu saudação e enviou a comparação consentida. O Core leu
as duas fontes e persistiu uma análise correta (13 itens; p95 de170ms), mas a UI
encerrou sua espera aos30s. Consultar o mesmo ticket mostrou a resposta, sem novo
POST de diálogo/modelo. A causa observada é a diferença entre espera do cliente
(30s) e prazo do Core/perfil (100s), não autenticação ou transporte nativo falho.

Memória posterior e controle vazio não foram executados no browser real; a prova
HTTP anterior permanece válida e separada. Offline browser02 passou nas quatro
fases com modelo simulado. Desktop/mobile sem overflow horizontal/erro JS; fontes
recolhidas e consentimento limpo por pergunta. Recursos próprios encerrados.

Nova autorização: corrigir a espera e, após novo gate completo, até seis turnos
sintéticos com mesma conta/gpt-6.1-sol, sem API paga, novo login manual ou retry.
Não reabrir orçamento/recibos anteriores nem alterar prazos do Core para mascarar
o cliente. Voz/microfone são aceites separados. Evidências privadas web-natural-tools-*.

Patch restrito ao controller: dialogueWaitTimeoutMs default/teto110000ms, um
timer por operação. Diálogo v1/v3 e recovery de schema conhecido usam esse teto;
pareamento, modos legados e recovery após reload sem schema continuam30s.
RED23falhas/6pass; GREEN29/29 em relógio virtual e regressão330/330. Novo standard
e nova prova browser permanecem pendentes; não declarar conclusão apenas por testes.

Standard novo01 parou em teste de worker sintético Windows fora do controller:
1.986pass/42skip/1fail, sem drift de fonte/helpers. Normal-base não apresentou
READY/ACK antes do watchdog7s; stderr descartado impediu causa precisa. Reprodução
única isolada passou com stderr preservado, não resolvendo o evento original.
Nova campanha nativa de seis turnos não foi criada/iniciada;zero chamadas novas.
Fixture instrumentada com stderr limitado, estágio/returncode e metadados sem
payloads/IDs privados; GREEN7/7 e Ruff passaram. Não houve mudança de produção,
prazos, assertivas ou cleanup, nem causa/correção demonstrada para o primeiro caso.
Obter novo gate diagnóstico aprovado antes da prova. Primeiro gate falho e campanha
browser4/6 ficam intactos; launcher novo vincula gate02/22inputs sem editar os21antigos.

## Prova HTTP completa após recriação do perfil — 2026-11-05

Autorização nova e independente:até6turnos sintéticos, mesma conta/gpt-6.1-sol,
sem API paga, novo login manual ou retry do JARVIS. Live natural-tools-live-20261105-01
passou6/6turnos de aplicação e4interações pelo servidor HTTP real/Core/store únicos.

| Fase | Turnos nativos acumulados | Evidência real |
| --- | --- | --- |
| Saudação | 1 | “Olá! Como posso ajudar?” |
| Comparação de dois relatórios | 4 | Duas leituras/citações exatas;13itens e p95 de170ms, indicadores complementares sem presumir metas |
| Lembrança após ferramentas | 5 | “A primeira frase que você enviou foi: ‘Olá, JARVIS!’”; recall found com fonte USER |
| Mesma pergunta sem histórico | 6 | “Não sei. Não há nenhuma declaração sua no histórico admitido.”; recall not_found |

Controle manteve mesmo Core/store/sujeito/sessão, sem apagar/clonar memória; request
real history=[]/records=[]/tools=[] e sem saudação. Quatro finais persistidos e
quatro revisões semânticas explícitas. Seis snapshots completed/closed vinculados
à conta do perfil novo, native_items=[], sem retry nativo observado. Budget fechado,
zero sobras, sem cotas antigas/aquecimento; HTTP/thread/workers/slots/perfis/runtime
encerrados, before-docs audit passou. InternoCodex continua desconhecido, não prometer
equivalência com6inferências ou requisições upstream exatas.

Preflight validou metadados locais antes de qualquer reserva, novo admit e confirmação
do operador. Fonte/testes idênticos ao standard03 (13.732pass/124skip), só4docs de
status diferentes; quick fresco e freeze de15entradas privadas. O novo runner apenas
selecionou dados atuais de conta/autorização/diretórios; reversão exata confirma main
inalterado. Ensaio HTTP simulado6/4aprovado antes do live. Recibos anteriores intactos.

Escopo comprovado:duas leituras host-allowlisted e recordação literal USER no mesmo
diálogo HTTP. Não comprova browser com modelo real, microfone/fala real, continuidade
da prosa do assistente ou memória semântica geral. Não habilita servidor interativo
ilimitado:novo uso exige perfil/orçamento/consentimentos próprios. Sem commit/push
ou promoção de readiness. Voz/R0 intactas; campanha não carregou TTS/ASR.

## Executável/gate aprovados; perfil novo autenticado — 2026-11-05

Standard03 passou13.732pass/124skip, zero falhas/erros,1.054fontes e dez helpers
privados sem drift,1.374,75s. Sem timeout maior/retry. Before-live audit passou.
Live02, orçamento autorizado6, encerrou na primeira tentativa de aplicação:
1reservado/5fechados-não-reutilizáveis,0processos Codex/0turnos de modelo. O port
recusou admissão local porque AppData/Local/JarvisPrivate/codex-native não existe;
checagem read-only confirmou que o pai JarvisPrivate e siwc também não existem no
ambiente atual. Snapshot nativo=null, falha genérica inference_failed; não é prova
de erro do modelo/autenticação/transporte remoto. Não presumir motivo da ausência.

Todos os workers/slots/perfis/HTTP/runtime encerrados e before-docs audit passou.
Nenhum auth.json lido pelo JARVIS ou perfil de outro aplicativo usado. Após direção
explícita do usuário, o perfil foi recriado com identidade nova, sem sobrescrever
arquivos/importar tokens; Codex gerenciou a gravação da própria autenticação.
Login oficial concluiu e account/read confirmou chatgpt_native; operador confirmou
a mesma conta humana. Hash é escopado ao ID novo do perfil, portanto não alegar
igualdade criptográfica com binding antigo. Login-only8pass;propose/thread/turn/
model-list/API keys/refresh forçado recusados.0modelturns e processo/runtime encerrados.
Recibos novos em codex-native-recreate-20261105-01, confirmação separada e recibos
antigos imutáveis. Próximo runner deve selecionar o novo admit.json e validar
metadados locais antes de reservar. Outra campanha exige orçamento novo:autorização
atual foi apenas perfil/login. Sem commit/push/readiness ou prova real completa.

Revisão/adaptação explicitamente autorizadas pelo usuário. Nova cópia instalada
build cf48bb65779b3399, SHA256
4c771af345a7f0c02aca6294008ee0f74078481020f6113641833005b5049305,
identifica0.166.0-alpha.6.467schemas gerados são byte-idênticos à revisão anterior.
Initialize/initialized/thread-start read-only/ephemeral passaram com guard atual
em perfil vazio diferente do home da geração de schema. Nenhum perfil real,
account RPC, model-list, turn-start, login, chaves ou download. O protocolo gera
schemas específicos da versão, conforme [documentação oficial](https://learn.chatgpt.com/docs/app-server).
Só esse digest entrou na allowlist nativa; pins legacy/relay/catálogo e todas as
políticas intactos. Testes RED2fail/4pass, regressão105pass/Ruff, root20pass.

Timeout do standard02 não reproduzido:1pass e bateria29pass com mesmo30s; snapshot
isolado recuperou registered/0attempts/prepared,0turns/claims, antes do Core. Não
atribuir causa à limpeza/RAM nem afirmar correção por rerun; recibos preservados.
Standard03 integral passou; a campanha live02 encerrou localmente como descrito
acima. Modelo exato continua gpt-6.1-sol, sem substituição ou cotas reutilizadas.

Runner05 privado recusa otimização Python, congela dez dependências privadas junto
ao repo e só salva sucesso após workers realmente terminados/slots restaurados.
Falha de quiescência não bloqueia no lock do perfil nem vira cleanup positivo.
Orçamento fecha para novas chamadas antes do cancelamento; sem retry/reabertura.
Contador final só é consultado com worker terminado; caso contrário fica null/
final_known=false, sem esperar seu lock. Teste do finally transformado reproduziu
o bloqueio e passou após correção. Foco25pass; fixture05 realHTTP/Core/SQLite com port simulado passou6/4interações,
inclusive memória após duas leituras e controle vazio. Prova real completa pendente;
requisições internas/renovação nativa continuam desconhecidas, sem API paga/login
manual novo, modelo alternativo ou cotas antigas. Sem commit/push/readiness.

## Ferramentas no mesmo diálogo, opt-in host-only — 2026-11-04

Perfil novo jarvis-native-conversation-profile-v3, interaction_scope=dialogue_tools,
reports com1..3 IDs/caminhos locais selecionados pelo host. Todos os demais campos
obrigatórios do perfil anterior permanecem; timeout e orçamento continuam finitos.
V1 reports-only e v2 dialogue/reports vazio não ganham ferramentas silenciosamente.
Construção/boot não acessa conta nem modelo. Rollback: retirar perfil/flag ou voltar
ao v2; nenhum histórico é removido. Arquivos de campanhas encerradas não autorizam
um servidor interativo novo. Só fontes explicitamente consentidas entram no modelo.

ModelDialogueConfig.report_tools seleciona o loop nativo existente, não outro
executor. Usa o mesmo port/model/provider/evidence/history/cancelamento/clock/prazo;
grounded_recall é obrigatório. O Core roteia a intenção analysis já classificada
para esse loop; general_assistance mantém diálogo puro. Não reclassifica recusas,
ações ou esclarecimentos. Guard da composição pai permanece até a síntese, sem
mutar permanentemente os slots globais. Falha não chama outro ramo/modelo de reparo.
read_local_report só lê IDs do host depois da governança; observações/citações
exatas continuam obrigatórias para concluir análise. Não autoriza shell ou escrita.

Somente nesta composição v3, a seleção canônica para recordação usa USER literal
com marcador fixo de omissão do ASSISTANT. O marcador explicita que não é evidência
nem fala passada; não inclui texto gerado omitido. Mantém owner/session,3pares e
4.000caracteres, sem recorte de USER. Filtro sensível se aplica ao conteúdo
efetivamente admitido; USER sensível continua recusado. O default v2/legado mantém
pares completos e o filtro anterior. Eventos history_selected acrescentam
history_projection=user_recall_only só no opt-in. No loop scoped, flag exige guard
do pai, agent_context=None e history=() estrito; não habilita contexto arbitrário.
Não altera store, finais, sharedrecall, fonte USER ou síntese, nem cria outra memória.

Mesmas rotas /api/dialogue-tickets e /api/dialogue, payloads/consentimentos intactos.
O host escolhe o novo DTO jarvis-local-dialogue-tools-v1; o ticket o fixa da emissão
ao GET. Browser negocia novo DTO ou dialogue-v1 somente na emissão, não pode trocar
a versão no resultado/recovery do mesmo ticket. Perfil v3 não aceita rota de reports.
Readback ainda confere resposta, SQLite, sujeito/sessão e quatro eventos canônicos.

Resultado: nove campos base e exatamente sete metadados adicionais:

| Campo | Contrato |
| --- | --- |
| dialogue_tools_status | completed ou not_completed |
| dialogue_tools_error_code | null ou diagnóstico fixo dialogue_tools_not_completed |
| dialogue_tools_evidence_mode | live/injected_transport; null se não concluído |
| dialogue_tools_reply_kind | dialogue/general_assistance ou report_analysis/analysis; null se não concluído |
| dialogue_tools_observation_count | 0 no diálogo,1..3 na análise;0 se não concluído |
| dialogue_tools_reply_characters | 1..4000 se concluído,0 caso contrário |
| dialogue_tools_recall_characters | 1..8192 se concluído,0 caso contrário |

Não existe novo anexo de modelo: o parser estrito reutiliza Dialogue reply/Scope
sem ferramentas ou Analysis/Selected report/Observed quote, mais Conversation recall.
Dois ramos ativos, intenção trocada, contagens/citações/atribuições inválidas são
recusados. O browser revalida o resultado original após o digest assíncrono, não
apenas a cópia mapeada. Projeção não é verificação de verdade da prosa do modelo.

Chat mantém detalhes técnicos/citações recolhidos e memória no Core. A fala opt-in
é vinculada ao ticket; novo DTO narra só reply/analysis exato validado, não recall
ou prefixo técnico. Nenhum texto livre do browser escolhe a síntese. Microfone,
full duplex, cancelamento e disponibilidade de TTS permanecem contratos separados.

Testes focais: API83, perfil88, Core106/scoped118, Web246 e Node1499, voz403 passaram;
não somar seleções sobrepostas como casos únicos. REDs e falha TCP sob sandbox
preservados; a seleção idêntica passou escalada sem patch. Browser natural-tools01
passou com Core/HTTP/SQLite reais e modelo/áudio simulados:5calls fixture/3narrações,
saudação→2leituras→lembrança, RMS variável, desktop/mobile sem overflow/erro JS.
Browser plugin ausente; Playwright instalado e processos próprios encerrados.

Standard natural-tools01 passou:13.704pass/124skip, zero falhas/erros,
1.051fontes sem drift,1.682s. Campanha HTTP nativa live01 fechou4/6turnos:
saudação e comparação de dois relatórios13itens/170ms, com duas observações e
citações exatas. Memória falhou antes da quinta chamada: guard do probe detectou
saudação ausente. Controle não executado, duas reservas fechadas/não reutilizáveis.
Não houve falha observada de autenticação/transporte nem retry. Core/store intactos.

Diagnóstico: prefixos nativos dos dois pares somavam6.897caracteres, ultrapassando
4.000; seletor retinha só o relatório mais recente. Fixture antigo excluía a row do
relatório por falso positivo UNC em recall escapado que depois seria omitido,
mascarando a perda da saudação. Correção acima preserva ambas as falas em232chars
no replay read-only das rows reais. RED19fail; regressão203pass/Ruff,21casos novos.
API passou com recall de relatório found/not_found. Browser02 e fixture03 passaram
após a correção, Core/HTTP/SQLite reais e modelo/tom simulados, inclusive controle.

Outra campanha NOVA de até6turnos nativos foi autorizada na mesma conta/gpt-6.1-sol,
condicionada a gate integral aprovado. Natural-tools02 falhou em TimeoutExpired30s
no crash após commit/after_deadline de retomada durável:530pass/8skip/1fail,
1.053fontes sem drift,1.186s. Não houve tentativa de live02 nem consumo do orçamento
novo; não aumentar timeout ou presumir causa ambiental sem investigação. Usuário
priorizou limpeza da Temp, sem apagar recibos/áudios/histórico. Próximo passo da
prova:diagnóstico e outro gate integral aprovado. Só sintéticos, sem novo login
manual, retry do JARVIS, API paga ou cotas anteriores; requisições internas nativas
desconhecidas. Live01 não será reaberta. Preparação de voz/RAM no runbook TTS;
nenhuma síntese real nesta rodada. Sem promoção de readiness, commit ou push.

## Nova campanha de diálogo com controle concluída — 2026-11-04

Autorização nova do operador, independente de live01: até 3 turnos nativos com
a mesma conta/gpt-6.1-sol, apenas dados sintéticos e sem API paga. Recibo privado
social-dialogue-live-20261104-02/result.json: passed, 3/3 turnos de aplicação;
budget fechado, zero sobras, sem retry do JARVIS, aquecimento ou cotas antigas.
Sem novo login manual. Renovação continua gerenciada pelo Codex e não é possível
afirmar que três turnos correspondam a exatamente três inferências upstream.

| Fase | Resultado real |
| --- | --- |
| Saudação: “Olá, JARVIS!” | “Olá! Como posso ajudar hoje?” |
| Pergunta pela frase anterior, com histórico | “Você disse exatamente: ‘Olá, JARVIS!’”; recall found, quote/source_id USER conferidos |
| Mesma pergunta, sem histórico admitido | “Não sei: não há nenhuma declaração sua no histórico fornecido.”; recall not_found |

Os três turnos passaram pelo mesmo objeto Core/store e mesmo sujeito/sessão;
três finais persistidos. O controle não apagou/clonou memória: o perfil separado
include_canonical_history=false omitiu history e conversation_recall.records no
request real, sem a saudação no payload. O modelo usou thread efêmera nova em cada
turno. Isso prova o contraste de atribuição literal nesta tarefa, não recuperação
geral, busca semântica, continuidade da prosa gerada ou estabilidade estatística.
Todos os snapshots completed/closed e cleanup confirmado; zero native_items e
retry nativo observado. Nenhuma ferramenta ou fala real foi usada nesta campanha.
Core/AnalysisService reais; não confundir com uma campanha HTTP/browser ao vivo.

O problema anterior era a espera da revisão no runner: Queue.get(timeout=180)
podia encerrar a campanha após uma resposta válida, antes do aceite do root.
O runner privado social-dialogue-v2-20261104.py agora aguarda uma linha explícita
“accept <fase>”, sem prazo de revisão. Antes da espera, exige worker terminado,
slot do Core restaurado e processo nativo fechado. awaiting_root_review é salvo
no budget; não há inferência, retry ou avanço enquanto se aguarda. EOF/recusa/
interrupção fecha a campanha e não reutiliza o orçamento. O prazo de inferência
100s e a janela de resultado115s não mudaram. Não é relaxamento do produto.

Doze testes locais do runner passaram, incluindo atraso/relógio virtual, comando
de outra fase, recusa e EOF. Ensaio offline03 passou com Core/SQLite reais e port
simulado. Antes do live, manifesto confirmou runtime/testes idênticos ao standard02
(13.618pass/124skip), com delta só nos três documentos da rodada anterior; quick
novo aprovado. Não foi alegado um segundo standard integral nesta continuação.
Pré-auditoria e auditoria posterior conferiram requests, propostas/revisões,
atribuição e fechamento sem novas chamadas. Recibos social-dialogue-v2-* privados.
Somente documentação foi alterada no repositório nesta continuação. Campanhas01
e anteriores permanecem encerradas; seus recibos não foram reescritos. Perfis de
campanha são evidência, não autorização para iniciar servidor ou novos turnos.

Sem mudança de conta, instalação, download, API paga, voz/R0, commit ou push.
O aceite delimitado de saudação/recordação/controle foi cumprido; conversa com
ferramentas no mesmo modo, voz real e full duplex ainda exigem suas próprias provas.

## Saudações curtas no opt-in e piloto de três turnos — 2026-11-04

Reutiliza o classificador e o fluxo de diálogo existentes: allow_social_turns é
opção booleana do host em ExecutiveEngine.direct, nunca metadata da pergunta. Só
é selecionada pelo Orchestrator com ModelDialogueConfig válido, sem missão,
adapter, contexto revisado ou loop de ferramentas concorrente. Uma lista literal
limitada reconhece a fala inteira (ex.:“Olá, JARVIS!”,“Bom dia.”,“Obrigado, Jarvis.”),
com normalização lexical já existente e teto80caracteres. Controles, instruções
anexadas, prefixos de comandos, pedidos vagos e nome Jarvis isolado não ganham
admissão por essa regra. O padrão fora do diálogo continua sem essa opção.
Planejamento e governança ainda decidem antes da chamada ao modelo; nada é
promovido a allow depois da decisão. Não muda JSON, budgets, APIs ou stores.
Rollback: desativar perfil de diálogo/ModelDialogueConfig. R0 e síntese inalteradas.

Foco173pass e lint aprovado. Prova browser01 com modelo/áudio simulados e Core/HTTP
reais passou:saudação, recordação USER na segunda interação, narração exata, RMS,
desktop/mobile sem overflow/erro JS;401 inicial esperado. Browser plugin com skill
não listado; Playwright instalado, processos próprios encerrados. Runner offline02
passou com três turnos e mesmo Core/store, sem histórico no request do controle.
Recibos privados social-dialogue-* preservados, incluindo a fixture de import
incorreta anterior ao RED válido. Não equivale a prova com modelo real ou voz real.

Nova autorização de2026-11-04:até3turnos nativos, mesma conta ChatGPT/Codex e
gpt-6.1-sol, só dados sintéticos, depois do gate integral. Perfis v2 em diretório
privado separado, teto2 para saudação/memória e1 para controle, sem reaproveitar
campanhas encerradas. Mesmo Core canônico recebe as três interações; o controle
altera apenas o histórico admitido ao modelo, não cria outra memória. Observação
transparente preserva os mesmos argumentos/resultados, sem provider injetado no
modo live. Cada fase exige revisão semântica do root antes de prosseguir. Uma
falha encerra a campanha e fecha sobras; nenhuma tentativa automática/reparo.
Sem novo login manual ou API paga. Codex gerencia sessão/renovação e requisições
internas não são contadas como exatamente uma inferência por turno de aplicação.
Standard02 integral aprovado antes do live:13.618pass/124skip, zero falhas/erros,
1.042fontes sem drift,1.296s; recibo social-dialogue-standard-20261104-02.
O gate01 foi interrompido pelo root para incorporar a adaptação explicitamente
autorizada da versão instalada; recibo reprovado/incompleto sem drift preservado,
nenhuma campanha real aberta ou turno reservado. O binário antigo selecionado
em22cfb1d302613eae foi removido; a cópia instalada é0.166.0-alpha.6 em
AppData/Local/OpenAI/Codex/bin/a159911ff70742e9/codex.exe, SHA256
925c7d0665ffa49b0dcf748e034a805a04da984164ac92301432073b47789b99.
O adaptador nativo agora aceita exatamente esse patch além do pin legado; nenhum
hash arbitrário, seleção via browser ou autodetecção permissiva. Pin do relay e
catálogo revisado não mudaram. Rollback:remover o digest de
_REVIEWED_NATIVE_PATCH_SHA256; não importar credenciais nem trocar conta.

Revisão local native-cli-review01/02 gerou467schemas da própria cópia e passou
initialize/initialized e thread/start efêmera/read-only pelo _admit existente,
em perfil vazio isolado. Sem account RPC, login, turn/start ou perfil real;
filho recolhido/readers encerrados. Não comprova acesso do modelo na conta.
O esquema versionado e o ciclo stdio seguem a
[documentação oficial do App Server](https://learn.chatgpt.com/docs/app-server).
Não foi adotada a configuração de tokens externos/SIWC:permanece OAuth gerenciado
pelo Codex no perfil já autorizado. Testes do patch:RED1fail/69pass, regressão305pass
e lint aprovado. Hashes desconhecidos ou modificados recusados antes de processo.
Campanha social-dialogue-live-20261104-01 encerrada com2/3turnos de aplicação,
mesma conta/gpt-6.1-sol, sem novo login manual, retry do JARVIS ou API paga.
Primeiro reply:“Olá! Como posso ajudar você hoje?”. Segundo:“Você disse exatamente:
‘Olá, JARVIS!’”, com source_id USER correspondente à primeira pergunta no request
efetivo, proposta JSON válida e final persistida pelo Core. Dois registros no mesmo
Core/store; os dois snapshots confirmam completed e cleanup, sem ferramentas ou
retry nativo observado. Número de requisições internas continua desconhecido.

O executor encerrou failed_closed com queue.Empty após180s aguardando a validação
do root da segunda resposta. A revisão não foi enviada a tempo; não é falha observada
da inferência ou do adaptador. post-close-review.json registra revisão semântica
posterior, sem alterar o fechamento nem autorizar continuação. O controle sem
histórico não executou; um turno restante foi fechado/não reutilizável. Não declarar
aprovada a campanha comparativa nem reutilizar seus arquivos de perfil como nova
autorização. Nova campanha depende de nova autorização, não de quota remanescente.

A prova nativa usou Core/AnalysisService real; a prova HTTP/browser separada usou
modelo e áudio simulados. Nenhuma prova browser com modelo real ou TTS real nesta
rodada. Auditoria pré-documentos passou; código/testes sem mudanças após standard02.
Adaptação local verificada; aceite comparativo continua parcial. Sem commit/push,
mudança de conta, downloads ou alteração na R0.
Pedidos vagos, continuidade da prosa gerada, ferramentas no diálogo e full duplex
não foram resolvidos por reconhecer saudações. Sem promoção de readiness.

## Web UI: diálogo sem relatórios, default-off — 2026-11-02

Perfil v1 continua aceitando apenas os relatórios selecionados pelo host, sem mudança
de contrato. Para diálogo, o loader exige schema_version
jarvis-native-conversation-profile-v2, interaction_scope=dialogue e reports={}; todos
os outros campos e limites da tabela v1 abaixo permanecem obrigatórios. Não é um
novo provider nem um login: reutiliza a mesma composição nativa isolada. A construção
é inerte, sem arquivo de relatório, processo nativo ou chamada ao modelo.
Rollback: iniciar sem --enable-native-conversation ou voltar ao perfil v1 autorizado;
nenhum registro canônico é apagado. Não foi criado/alterado perfil privado nesta rodada.

Mesmos flags --enable-native-conversation/--native-conversation-profile; a mensagem
de startup diferencia diálogo de relatórios. Na página pareada, marcar explicitamente
“Conversar com Codex nativo sem relatórios” para cada pergunta. Exclusivo com análise
nativa de relatórios e complemento generativo; os três são desmarcados ao enviar,
busy, expirar/desconectar/pagehide. Nenhum é consentimento persistido ou grant de ação.

POST /api/dialogue-tickets recebe apenas consent=true; POST /api/dialogue recebe
apenas ticket/query/consent=true. Mesmas barreiras de sessão, CSRF, origem, prazo e
single-flight. Ticket fixa o modo e a versão jarvis-local-dialogue-v1. GET /api/results
reutiliza o registro; não requer orçamento restante nem chama o modelo novamente.
Perfil de relatórios não pode abrir diálogo e vice-versa. Falha observada após
inferência encerra o perfil; não há retry, reparo, troca de motor ou envio automático.

Core usa ModelDialogueConfig somente durante a requisição; restaura o slot depois.
Readback continua vinculando final, row SQLite e eventos canônicos. Metadata limitada
dialogue_status/error_code/evidence_mode/reply_characters/recall_characters. completed
exige general_assistance+allow; condições/recusas não são promovidas. Projeção estrita
valida framing, literais, contagens e SHA256 antes da apresentação, rechecando epoch/
sessão/ticket/final depois do digest. Sem HTML ou store de memória no navegador.
Resposta legível e recordação USER ficam na thread; final integral nos detalhes.

Voz segue opt-in e vinculada ao ticket do servidor. Para dialogue completed permitido,
narra somente reply literal exato, sem recordação técnica/prefixo, resumo ou nova
chamada ao modelo. Projeção inválida é recusada, sem fallback de fala deste modo.
Fluxos de voz/análise legados permanecem. Esfera usa RMS do áudio realmente reproduzido.

Prova local browser01:duas interações/duas sínteses simuladas, USER recall na segunda,
recuperação sem inferência, RMS variável, desktop1672x941/mobile390x844 sem overflow
ou erro JS;401 inicial esperado. Browser plugin indisponível, Playwright instalado e
Chrome headless próprio encerrados. Browser03 confirmou também exclusão dos três
modos, seleção múltipla forjada recusada sem envio e reset de consentimento.
Recibos privados web-dialogue-*:Node1.436pass; Python ampliado573pass; standard01
integral aprovado13.574pass/124skip, zero falhas/erros,1.041fontes sem drift,2.033s.
Auditoria pré-documentos passou; sem mudança de runtime/testes após o congelamento.
Recibos das falhas anteriores de fixtures/expectativas/instrumentação preservados.
Verificação local concluída, sem promoção de aceite real. Zero modelos/TTS reais,
contas, downloads ou alterações na R0. Não é prova de qualidade da voz nem full duplex.
Limites do Core abaixo continuam: frases curtas/ambíguas, anexos gerados excluídos do
histórico e ausência de comprovação da continuidade semântica das respostas anteriores.
Nova prova real só com novo perfil/orçamento autorizado; cotas antigas encerradas.

## Diálogo sem relatório: fatia host-only no Core — 2026-11-01

ModelDialogueConfig é composição explícita de um ModelInferencePort já escolhido
pelo host; OrchestratorService(model_dialogue=...) inicia desligado por padrão.
Não seleciona conta, endpoint, modelo ou orçamento por texto/metadata do usuário.
Configurar o port não autoriza conta nem substitui o orçamento do provider/host.
Há uma invocação do port por request admitida, sem retry/reparo; requisições
internas/renovação de um futuro transporte nativo continuam desconhecidas.

Reuso escolhido: controles e memória do JARVIS, com protocolo de proposta sem
tools, em vez de importar outro loop completo. O loop de relatórios exige provas
por design e não foi relaxado para acomodar conversa. O novo ramo recebe só
query e histórico canônico opt-in, sem observações de arquivos, e publica um
anexo literal não confiável somente pela síntese nativa. Mantém os registros,
eventos, escopo de sujeito/sessão e guardas de conteúdo conhecido sensível.

Admissão de planejamento ocorre antes da governança. Pedidos claros de
general_assistance no opt-in ficam limitados a core_reasoning, sem handoff ou
operação. Task conversational_reply/frame conversation exige exatamente essa
fronteira; nomes de task forjados não convertem capacidades de ação em conversa.
Sem opt-in, classificação e decisões antigas permanecem. Ações, adapters,
missões, riscos, pedidos ambíguos e loops concorrentes não ganham autorização.
Escopos de ferramentas inválidos também não podem cair em fallback de diálogo.

O modelo propõe reply e recall; o Core revalida quote de um registro USER e
descarta propostas inválidas, tardias ou com vínculo alterado. Prova de citação
não prova verdade, relevância ou ausência semântica. Até três pares/4.000
caracteres são selecionados pelo mecanismo anterior, que exclui anexos gerados;
esta etapa não entrega continuidade sobre a prosa gerada em turnos anteriores.
Uma proposta textual também não comprova ação executada ou inteligência do modelo.

RED inicial preservado;73 novos testes locais passaram. Regressão final:
1.251passed/7skipped. Duas interações com reinício e controle sem histórico,
isolamento, cancelamento, mutação de configuração/resultado, fontes do assistente
recusadas e bridge do provider nativo com transporte simulado. Recibos privados
model-dialogue-*. Oito fontes/testes da feature contra standard05; front-end
inalterado. Standard diálogo01 reprovou:3.321pass/42skip/1fail,1.035fontes sem
drift; WinError10053 no teste de recusa403 do relay legado, antes do status.
O teste enviava corpo completo enquanto a produção o recusava sem ler por regra
explícita. A entrega403 é agora testada com headers antes do corpo; uma prova
separada mantém o POST completo e exige403 ou reset, sem timeout aceito, retry,
leitura de token, reserva ou upstream. Negativas também garantem corpo sem
leitura/parsing e reserva intacta após recusa. Produção do relay, autenticação e
prazos não mudaram.57testes do relay passaram; a origem exata do10053 não foi
comprovada. O recibo reprovado01 permanece. Standard diálogo02 integral aprovado:
13.542passed/124skipped, zero falhas/erros,1.035fontes sem drift. Recibo privado
model-dialogue-standard-20261101-02; verificação local desta fatia encerrada.
Não promover readiness ou tomar falha de entrega como autorização de upstream.

Ainda sem rota Web, perfil carregável ou nova CLI. Perfil nativo v1, consentimentos
e resultados Web v3 continuam destinados a relatórios. Não há microfone, TTS,
novo login ou chamada real nesta etapa. Saudações curtas/ambíguas podem continuar
no esclarecimento nativo. Rollback: retirar model_dialogue no host; não apagar
histórico/bancos. Próximo aceite é a composição Web explícita e prova real com
novo orçamento, preservando o visual aprovado e a leitura canônica validada.

## Apresentação conversacional — 2026-11-01

Thread de mensagens legíveis integrada ao visual cinematográfico, com esfera e
painéis preservados. A interface usa o mesmo controlador/rotas/consentimentos;
não muda a elegibilidade de análise para chat geral. Até oito pares ficam só
na página (limite agregado de 524.288 caracteres de finais); não usa localStorage,
sessionStorage ou novo store, nem envia esse buffer ao modelo. O Core continua
selecionando ferramentas e histórico canônico. Reload perde a visão efêmera,
não os registros canônicos; recuperação explícita continua pelo mesmo ticket.
Para que a esfera não fique fora da tela ao escrever, a mesma seção/canvas é
movida só na transição ativa para uma faixa sticky no ancestral main e restaurada
ao limpar. Não há segunda esfera, RAF, captura ou owner de áudio. Faixa opaca e
scroll-margin preservam texto/controles; altura≤480px usa fluxo normal. Palco
idle mantém composição aprovada; painéis ativos perdem somente a inclinação que
causava overflow em duas colunas. Fontes/foco abertos são preservados.

Enter envia e Shift+Enter/IME preservam composição. Respostas não roubam foco
movido deliberadamente. Recuperar não duplica a mensagem nem apaga outro rascunho.
Fontes e registro integral ficam recolhidos; ao abrir, o conteúdo canônico exato
continua disponível. Análise/lembrança só substituem a leitura principal após
parser/digest/epoch válidos; recusa/condições e fallback nunca viram sucesso.
Preâmbulo técnico não aparece no corpo durante validação assíncrona; falha indica
onde ler a integral, sem anunciar sucesso. Nenhum HTML de usuário/modelo é interpretado. Não há streaming fictício de tokens
nem confirmação inventada de ferramenta/progresso. Consentimentos de egress
permanecem visíveis antes de enviar, desmarcados e específicos à pergunta.

Fala automática é opt-in de sessão já existente. Em v3 completed/allow,
voice_service lê literalmente análise + lembrança já aceitas usando o parser
Python compartilhado com os metadados canônicos. É leitura parcial de
apresentação, explicitada no consentimento; não é resumo novo, final alternativa
ou execução de instruções contidas no texto. Fontes/integral ficam nos detalhes.
Projeção inválida mantém final integral; decisões diferentes de allow continuam
recusadas para fala. O browser só envia ticket/consent, nunca escolhe o texto.
Limites de 6.000 caracteres, uma tentativa por ticket, auditoria e vínculo de
sessão permanecem. Microfone continua push-to-talk com transcrição revisada,
sem escuta permanente ou envio automático. Esfera mede o playback real; ao
limpar/restaurar a página não ressuscita um estado obsoleto de voz.

Validação desta rodada: 283 casos focados de voz/projeção/HTTP passaram;
integração final focada364Python e Node1.408/30arquivos, sem somar escopos.
Prova browser natural-chat-browser-20261101-07 usou HTTP/Core reais com provider
roteirizado e tom sintético mudo. Duas interações, seis propostas fixture,
duas leituras de relatório por interação e lembrança USER da primeira na segunda;
duas narrações sem preâmbulo técnico, nenhuma chamada real/modelo/TTS ou conta.
Esfera variou de silêncio a amplitude positiva; parar áudio retirou speaking_local.
Canvas dentro do viewport durante fala com composer focado, tanto desktop como
mobile.04 falhou nesse critério e05 no overflow após reparent: ambos corrigidos;
06 expirou no pareamento, sem inferência, sob memória livre escassa concomitante.
07 passou isolado; apps do usuário não foram encerrados. Não é causalidade de
recurso comprovada nem benchmark de carga. Gates01interrompido/02/03falhos são
preservados:02checkbox de consentimento não limpo em duplicata ocupada, corrigido;
03subprocesso Python do teste Node terminou com statusnull, sem causa de OS
isolada. A suíte Node agora limita concorrência a2 e diagnostica errorCode/signal;
mesmos casos e prazos, sem retry, skip ou seleção. Foco integrado passou assim.
Desktop1672×941 e mobile390×844 sem overflow/page_errors; 401 antes do pareamento
foi esperado. Browser plugin não disponível; fallback Playwright/Chrome instalado.
Não comprova timbre/naturalidade, latência de TTS, full duplex ou nova prova live.
Gate04 final desta execução reprovou fora do caminho de UI: primeiro create-agent
do teste test_two_host_destinations_survive_restart_without_crossing_models
expirou40s. Recibo:388passed/8skipped/1failed,1.030fontes sem drift, sem modelo.
Caso isolado passou (tempo total81,699s), não equivale a gate aprovado e não
estabelece causa do atraso. Fonte não mostrou inferência/retry/endpoint ou ciclo
de lock nessa rota: boot integral de Core/registries/schemas e transação SQLite.
RAM livre final~1,2GB; não houve fechamento de apps nem alteração especulativa
no Core/CLI, prazo ou seleção. Na etapa04 a rodada permaneceu parcial;
a continuação abaixo registra a nova verificação. Recibos/capturas privados no mesmo ART
do chat, sem segredos, áudio humano, contas ou histórico de terceiros.

Investigação posterior, sem recuperar/escrever o journal original: catálogo
imutável do runtime falho só tinha as primeiras tabelas de memória, sem events.db;
hashes antes/depois iguais. SQLite reproduziu confirmação separada das DDLs e
esquema parcial após falha. A inicialização agora usa uma transação nativa única,
BEGIN IMMEDIATE dentro do executescript até o commit posterior às migrações;
exceções propagadas desfazem o lote pelo contexto que já fecha a conexão.
Não altera schema, pragmas de durabilidade, timeout, política de memória ou CLI.
Reuso escolhido: mecanismo transacional do SQLite existente, sem novo framework
ou cache. Rollback é reverter essa delimitação no código, nunca apagar o banco.
Sete testes novos reproduziram5falhas antes e passaram depois: criação/migração
interrompida, histórico preservado, reinício, visibilidade entre leitores,
concorrência, contenção e triggers append-only. Regressão ampliada293pass/6skips
PostgreSQL, incluindo o antigo caso expirado e duas interações com memória via
Core/provider fixture. Benchmark de esquema em arquivos novos privados: três
pares alternados, criação mediana1,550s→0,070s, reabertura0,027s→0,006s; catálogo
idêntico, integridade ok e mesmas configurações de durabilidade. Recibos privados
sqlite-startup-*. Não comprova causa exclusiva do timeout ou latência de conversa.
Zero chamadas a modelos/contas/TTS. Standard05 integral posterior aprovado:
13.464passed/124skipped, zero falhas/erros,1.031fontes sem drift. Recibo privado
natural-chat-standard-20261101-05; não reclassifica os gates01..04 ou campanhas
anteriores. Fecha somente a verificação local desta revisão, sem nova aceitação
de modelo real, promoção de readiness ou ampliação para conversa irrestrita.

Reuso escolhido: adaptar a projeção/controle/player existentes, em vez de importar
outra plataforma de chat/voz. O [ranking por capacidade](../implementation/capability-repository-ranking-2026-11-01.md)
registra comparações futuras. Rollback visual: restaurar a presença ao palco por
clear(), retirar as ligações de live-chat-view/live-chat-presence no live-app e
seus assets, preservando live-result integral; rollback de leitura parcial: remover
a escolha conversation_narration no voice_service, mantendo protocolo por ticket.
Desativar voz/perfil nativo no host continua o rollback operacional padrão.

## Resultado e decisão

Experimento opt-in/default-off no mesmo WIP F01/F02/F05. Reutiliza o App Server
oficial como fonte de propostas, subordinado ao Core existente. Não importa
tokens, não usa SIWC, endpoint customizado ou relay Python. Não foi registrado
como provider padrão; a Web possui agora composição experimental opt-in,
descrita abaixo, sem seletor de contas/modelos/endpoints. Sem dependência central nova.

Estado atual da extensão Web: standard 31-03 e prova Web REAL aprovados neste
recorte, com limites/composição descritos adiante. A campanha real abaixo é a
anterior do Core e continua encerrada; não oferece saldo para a nova execução.
A prova Web tem seus próprios recibos e orçamento já fechado.

Campanha `codex-native-campaign-20261030-03`, mesma conta já autenticada,
`gpt-6.1-sol`, dados sintéticos e teto novo de dez turnos de aplicação:

| Etapa | Turnos | Resultado observado |
| --- | --- | --- |
| Conversa simples | 1 | Resposta PT-BR relevante sobre documentação e observabilidade |
| Seed | 3 | Duas leituras pelo Core e final correto: 12 itens, 180 ms, lacuna pendente |
| Controle sem histórico | 3 | Fontes atuais: 13 itens, 170 ms, lacuna corrigida; recall not_found |
| Segunda interação com histórico | 3 | Mesmos fatos atuais; marcador quartzo-luar-483 atribuído a trecho USER |

Root leu as análises/citações/recall completos e aceitou cada fase; revisão
independente não identificou contradição. Não houve negação do marcador lembrado
nem adoção dos fatos antigos como atuais. Controle não recebeu o marcador nem
histórico no request completo, inclusive instruções. O seed é novo do próprio
Codex, não reaproveitado do Qwen. Ambos os clones foram feitos antes do controle.

Resposta canônica e exportação permaneceram iguais após restart. Duas observações
de ferramentas por fase, zero despachos operacionais, grants/identidade/papel
preservados, fontes sem drift e cleanup confirmado. Orçamento fechado em 10/10,
sem saldo reutilizável. Nenhum retry, aquecimento, fallback ou API paga pelo host.

Isto comprova uma conversa sintética útil com ferramentas e memória selecionada
pelo Core neste recorte. Não é benchmark de robustez, comparação pareada com
baseline, personalização geral, autonomia/SOTA, voz fluida ou aprovação de uso
cotidiano. A resposta canônica completa ainda inclui preâmbulo técnico do Core;
a nova projeção Web permite leitura humana separada sem remover ou reescrever
esse conteúdo canônico. A prova Web própria está registrada abaixo. O resultado não corrige nem
reclassifica a campanha histórica do [relay](codex-app-server-experiment-2026-10-29.md).

## Implementação e origem

Runtime em `services/inference-service/src/inference_service/`:

- `codex_native_app_server_transport.py`: NativeSession, admissão, login managed,
  thread efêmera e processo próprio.
- `codex_native_provider.py`: NativeTransport e CodexNativeInferenceProvider,
  compatíveis com o port já aceito pelas bindings do Core.

Escolha: compor o runtime oficial em vez de reimplementar autenticação/refresh e
transporte. O Core segue sendo a única autoridade de ferramentas, citações,
histórico e síntese. Nenhum código externo foi copiado para assumir essas funções.
CLI oficial OpenAI/Codex, Apache-2.0; [fonte](https://github.com/openai/codex) e
[contrato App Server](https://learn.chatgpt.com/docs/app-server).

Pin instalado: 0.166.0-alpha.5.1, SHA256
`3097c909fb6d5cd63510d44aceb1d42df9f6e85722a3e447e477def1ecf60e16`.
Catálogo restrito privado SHA256
`3ec9eea4a4401a40887243c732dd70a5184a546d315d89ca8010206666c7afee`.
Catálogo e credenciais não são arquivos a publicar no Git. Outra versão exige
nova verificação; não ajustar pins automaticamente nem alegar portabilidade Linux.

## Operação restrita

1. Exigir autorização delimitada antes de acesso à conta/turnos; construção é
   inerte e authorized=False. Campanhas encerradas não fornecem saldo futuro.
2. Usar somente o perfil aprovado, fora do projeto:
   `C:\Users\vtham\AppData\Local\JarvisPrivate\codex-native`. Nunca copiar ou
   inspecionar auth.json/tokens nem importar a conta pessoal do aplicativo.
   Login oficial é concluído pelo operador no navegador.
3. Neste Windows/MSIX, o caminho lógico resolve para o LocalCache da aplicação.
   Exigir marcador/ACL privados e initialize.codexHome igual ao alvo resolvido.
   Não mover nem apagar o perfil para contornar esse redirecionamento.
4. Exigir account.type=chatgpt/requiresOpenaiAuth=true. backendOrigin observado é
   a origem https://chatgpt.com, não o caminho /backend-api/codex. O vínculo
   privado é um hash; email/ID de conta/workspace não entram na documentação.
5. Fixar expected_account_binding_sha256 da admissão autorizada. Ausência ou
   divergência recusa antes de thread/start e turn/start. Evidência live requer
   transporte exato, perfil e pins; factories injetadas não atestam modelo real.
6. Modelo exato gpt-6.1-sol/provider openai, sem fallback, thread nova ephemeral,
   readOnly/approval never e sem fontes/instruções herdadas. Ferramentas, plugins
   e agentes nativos desabilitados; itens/pedidos de ação são recusados. Isso
   não constitui garantia geral de sandbox do processo ou de toda a árvore.
7. Encaminhar instruções/contexto explícitos do Core, sem histórico oculto do
   Codex. Somente o Core valida e executa read_local_report, seleciona memória,
   valida citações/recall e publica resposta canônica. Na prova real,
   bound_tool_progress=False/outputSchema ausente; não houve repair de saída.
8. Registrar tentativa antes do envio e parar na primeira falha observada.
   Encerrar apenas processos próprios; remover somente temporários confirmados,
   preservando perfil persistente e recibos. Cleanup incerto impede aceite.

No ensaio original, o perfil era vazio/controlado e não havia config.toml.
A extensão atual passou a recusar qualquer entrada config.toml nesse perfil,
antes do acesso à conta/turno e nas guardas posteriores, com testes negativos.
Não lê, limpa, migra ou apaga essa configuração para continuar. backendOrigin
continua não sendo atestação universal do endpoint, política administrada de SO
ou equivalência da fonte local ao binário instalado. Não relaxar pins/guardas
para aceitar customização; tratar configuração nova como mudança de escopo.

Turnos da aplicação não são hardcap de inferências upstream. Codex gerencia
refresh, metadados e possíveis requisições/recuperações internas; seus contadores
continuam desconhecidos. account/read refreshToken:false não garante ausência de
refresh implícito. Observar dez turn/start e dez terminais não prova dez chamadas
remotas exatas nem ausência absoluta de retries internos. Registrar separadamente
reservas, turnos iniciados/concluídos, cleanup e limites desconhecidos.

## Web opt-in: configuração e operação

Sem as duas opções abaixo, a composição nativa permanece desativada. Exemplo
somente de sintaxe, com caminho fictício: não executar antes de autorização nova,
perfil admitido e orçamento aprovados. Nenhuma chave API ou token é argumento.

```powershell
python -m apps.jarvis_api --authorized --enable-native-conversation --native-conversation-profile "C:\PRIVATE\native-conversation.json" --port 0
```

O JSON é configuração **privada do host**, fora do repositório e do OneDrive;
não é o auth.json do Codex nem deve conter credenciais. Schema exato:
`jarvis-native-conversation-profile-v1`. Lista completa de campos:

| Campo | Valor/limite |
| --- | --- |
| schema_version | jarvis-native-conversation-profile-v1 |
| model | gpt-6.1-sol |
| executable | Caminho absoluto do CLI com pin aprovado |
| profile_dir | Perfil Codex nativo privado autorizado, com marcador/ACL e caminho físico MSIX conferidos |
| runtime_parent | Diretório privado existente fora do OneDrive para temporários nativos |
| model_catalog | Caminho absoluto do catálogo restrito com pin aprovado |
| account_binding_sha256 | Descriptor de admissão aprovado, 64 hexadecimais minúsculos; não publicar valor real |
| reports | Mapa de 1–3 IDs host-only para arquivos locais absolutos; IDs ASCII de 1–64 letras/dígitos/_/- |
| timeout_seconds | Número finito maior que 0 e no máximo 110 |
| max_application_turns | Inteiro de 1–64; teto explicitamente autorizado |
| include_canonical_history | Booleano; histórico escolhido pelo seletor canônico do Core |
| acknowledge_upstream_egress | true, após autorização do envio ao provedor |
| acknowledge_native_internal_requests | true, após reconhecer que requisições internas não são contadas |

Não publicar um perfil preenchido, digest real de conta ou conteúdo dos caminhos
privados como exemplo. Os relatórios/binding/orçamento não são fornecidos pelo
browser. O startup nativo não aceita as opções antigas de SIWC/API paga nem
combinação com --enable-generative. Não cria login/refresh pelo host.

Atenção neste workspace Windows/OneDrive: `.jarvis_runtime/web-live/<id>` é o
store retido do Core Web; **não** deve ser usado como runtime_parent nativo.
O nativo exige parent privado fora do OneDrive, separado do store Web e do
perfil persistente. Não mover/copiar credenciais para remediar caminhos.

O limite reserva uma tentativa a cada chamada ao provider, antes de fábrica,
conta ou inferência, incluindo falhas; uma pergunta pode consumir vários turnos
de aplicação para leituras+continuação+final. Não é teto de inferências remotas.
O contador é finito por instância do servidor, não ledger global durável. Reiniciar
o servidor não concede autorização nem reabre orçamento encerrado: requer nova
decisão explícita, sem reutilizar saldos. Após falha com inferência iniciada,
o perfil fica fechado para novas tentativas nesse servidor; não há retry/fallback.

No browser, parear sessão local e marcar o novo opt-in somente para a pergunta
atual. Seleção é exclusiva com o complemento antigo e apagada após envio ou
mudança de sessão. POST `/api/conversation-tickets` recebe apenas consent=true;
POST `/api/conversation` recebe ticket/query/consent=true. GET de resultado usa
o mesmo ticket; parar de aguardar não autoriza reenviar. Sessão/CSRF/revogação,
single-flight e leitura/publicação correlacionadas ao Core permanecem exigidas.
Host desligado ou orçamento fechado resulta em conversation_unavailable, sem
queda para outro motor nem divulgação de erros privados.

Escopo: análise de relatórios selecionados pelo host, com ferramentas read-only
e histórico do **seletor canônico Core**, não projeção de colaboração nem store
do Codex. Não torna “Oi”/chat genérico elegíveis, nem concede ferramenta, ação ou
identidade humana. Pergunta, fontes e histórico selecionados podem sair ao Codex;
sessão/refresh e requests internos nativos são gerenciados pelo Codex e desconhecidos.
Recusa de elegibilidade antes da inferência preserva a resposta nativa, não prova
falha semântica do modelo nem deve ser rotulada como conclusão Codex.

A v3 também preserva allow_with_conditions quando o Core conclui fora do escopo
do modelo: o estado não é convertido para allow, não é exibido como sucesso
Codex e não concede ações. Os contratos v1/v2 existentes não foram ampliados.

Resposta pública: `jarvis-local-conversation-v1`, envelope de ticket existente;
result mantém os nove campos nativos e acrescenta seis conversation_* limitados.
completed exige governança allow,
evidência válida e contagens; not_completed expõe somente conversation_not_completed,
sem erro interno do Core/provedor. A projeção humana decodifica o anexo literal
exato: análise, recordação atribuída e até quatro citações dos relatórios. Dados
não são fatos verificados nem grants; hash local não autentica origem. Falha de
projeção abre a final integral. Resultados tardios/revogados não repõem conteúdo.
Esfera/painéis/cinemática e áudio/voz integral existentes foram preservados;
não houve nova síntese/ASR ou homologação de fluidez/latência nesta rodada.

## Verificação Web atual e limites

Recibos locais da extensão: 91 novos testes Node, 277 focados Python em
`native-web-focus-20261030-04.xml` e 396 regressões Web/API em
`native-web-regressions-20261030-01.xml`, zero falhas/erros; não somar escopos.
Bateria combinada final `native-web-combined-20261030-02.xml`: 246 passed,
zero falhas/erros/skips. Casos negativos preservados incluíram prazo/limite/
metadata, concorrência, flags de startup e retorno nativo condicional. Uma
expectativa de teste de análise sem decodificar o literal canônico também foi
corrigida; não se alterou o renderer do Core para satisfazê-la.
`native-web-browser-20261030-04/result.json`: HTTP/Core reais com provider
roteirizado, seis invocações fixture e **zero modelo real/contas/voz**, desktop 1440
e mobile 390 sem overflow/page_errors. O aviso 401 inicial antes do pareamento foi
correlacionado a GET/api/session e marcado expected_initial_401. Browser02/03 também
passou; Browser01 foi um fracasso do oráculo QA que confundiu módulo estático
com API, sem inferências, preservado. Não apagar/reclassificar esses recibos.

Continuação de 31/10: standard 31-01 falhou com SQLite unable to open database
file ao inserir plan_built. Standard 31-02, na pasta privada, falhou com
WinError10053 no segundo POST local do relay legado, ao aguardar o 409. Ambos
registraram 13.389 passed/124 skipped/1 failed e 1.024 fontes idênticas, sem
conta/modelo. Não reclassificar esses recibos. A tentativa de 30/10 interrompida
em 99% também não tem aprovação presumida. A causa externa do erro SQLite não
foi identificada; não foi alterada a governança nem enfraquecida a exportação.

O caminho de duplicata autenticada do relay fechava com corpo não consumido.
RED determinístico registrou 23 bytes restantes ao publicar 409. Ajuste limitado:
CL único ASCII 1..512000, sem Transfer-Encoding; read1 de até 8192 bytes, máximo
50 ms reduzido por deadline/cancelamento. Só descarta: não faz parse, não obtém
token, não reserva nem envia outro upstream. Framing inválido e remetente não
autenticado não são drenados. Recusa continua best-effort em corpo incompleto;
não é garantia universal contra resets, nem diagnóstico do Content-Type remoto.
52 testes de relay passaram; regressão conjunta 439 passed e Ruff global verde.

O gate ganhou --fail-fast opt-in, com 47 testes: default e lista de testes
intactos, falha continua exit 1/JUnit falho; todos os casos ainda executam quando
passam. Isso antecipa diagnóstico, não concede aprovação parcial. Exemplo de
sintaxe para uma pasta privada existente fora do checkout:

```powershell
python tools/engineering_gate.py --mode standard --fail-fast --temp-root "C:\Users\vtham\.codex\gates"
```

Standard 31-03 NOVO **aprovado**: 13.554 casos, 13.430 passed/124 skipped,
zero falhas/erros, exit 0, 1.994,421 s e 1.024 fontes idênticas. Recibo exige
contagem integral, não simples ausência de falha num subconjunto. A campanha
começou somente depois desse gate; não usou o aceite antigo da CLI como substituto.

## Prova Web real encerrada — 2026-10-31

Campanha native-web-campaign-20261030-01 (nome preparado em 30/10, executada
em 31/10), conta nativa já autenticada e gpt-6.1-sol, somente dados sintéticos:

| Etapa | Turnos da aplicação | Resultado lido na Web e no Core |
| --- | --- | --- |
| Primeira interação | 3 | 12 itens/180 ms/lacuna pendente; duas fontes exatas |
| Controle sem histórico | 3 | 13 itens/170 ms/lacuna corrigida; não sabe a palavra |
| Segunda interação com memória | 3 | Mesmos dados atuais; cobalto-luar-738 atribuído a trecho USER da primeira |

O controle recebeu a mesma pergunta de follow-up, sem marcador no request
inteiro, inclusive instruções; records/history vazios. A memória veio do seletor
canônico do Core, não de histórico oculto do Codex ou replay manual. Não houve
negação do marcador na análise nem uso de 12/180 como fatos atuais. Root leu
integralmente análise/citações/recall/canonical de cada fase; revisão independente
não encontrou contradição material. Isso é aceite restrito deste caso, não grader
geral de qualidade, benchmark, personalização ou superioridade sobre outro harness.

Percurso HTTP/Web/Core real, transporte nativo real e provider factory=None.
O observer da entrada de inferência registra/delega uma vez e devolve o mesmo
resultado sem repair. O controle usa Core factory explícita sobre clone SQLite
quiescente do seed (backup readonly inclui WAL comprometido, comparação lógica);
não é o construtor default de store novo nem uma comparação pareada. Memória
principal conserva o store original. Não alegar igualdade física dos arquivos/WAL.

Nove reservas e nove turn/start+terminais observados, três por fase; mesmo vínculo
admitido de conta, snapshots novos/cleanup confirmado. Token/custo, requests e
refresh internos nativos continuam desconhecidos: nove turnos não significam
exatamente nove inferências upstream. Sem login novo, aquecimento ou retry do
JARVIS, fallback ou API paga. Orçamento fechado 9/9, sem saldo reutilizável.
Perfil persistente preservado; browser e dois servidores próprios encerrados.

Cada fase fez um ticket/um POST e uma recuperação explícita por GET do mesmo
ticket após a espera local, sem reenviar a pergunta ou gastar outra reserva.
Tempos observados pelo driver: seed 41,686 s, controle 31,353 s, memória 41,059 s,
incluindo UI/renderização/capturas; não são benchmark nem fluidez homologada.
Desktop 1440x1000 e mobile 390x844 sem overflow; texto/recall/citações do DOM e
hash da final integral iguais ao GET e ao canônico reaberto/exportado. Playwright
local com Chrome instalado foi o fallback de QA; nenhum download ou voz ativada.
O 401 inicial de GET/api/session antes do pareamento é esperado, não falha de conta.

Auditoria privada native-web-live-close-review-20261031-01.json confirmou fontes
e manifest de helpers intactos por toda a campanha, quota/cleanup e igualdade de
respostas; zero novas inferências nessa auditoria. Recibos de cada fase, nove
reservas/observações, clone e capturas ficam nos artefatos privados deste chat;
não publicar digest real da conta nem preencher exemplos com credenciais.

Ainda opt-in/default-off e limitado à análise das fontes selecionadas. Não é
chat irrestrito, uso diário homologado, voz/full-duplex, prova Linux ou promoção
de readiness. Reduzir espera e ampliar turnos cotidianos é o próximo slice;
nova campanha exige nova autoridade, não reinício do servidor para repor consumo.
Fechamento após o standard altera somente estes MDs, com quick e auditoria de
delta separados, sem nova chamada ao modelo ou mudança de runtime/testes.

## Verificação e recibos do recorte nativo anterior

96 casos focados passaram; 29 suplementares privados validaram coordenador e
fluxo provider/Core sem schema, sem modelo/conta. Quick pré-piloto passou com
1.014 fontes idênticas. Contagens sobrepostas ou escopos distintos não devem ser
somados. Standard novo codex-native-standard-20261030-01 aprovado: 13.322 casos,
13.198 passed, 124 skipped, zero falhas/erros, exit 0, 2.173,312 s; todos os
1.015 arquivos não ignorados permaneceram idênticos antes/depois. Sem conta,
modelo ou retry no gate. Os skips não provam plataformas/serviços indisponíveis.
Sem alteração do Core/contratos/síntese/memória nesta integração. O fechamento
posterior modifica somente MD; quick e auditoria de delta possuem recibo próprio,
sem reclassificar o snapshot do standard como se já contivesse o fechamento.

Recibos privados na pasta de artefatos deste chat:

- `codex-native-campaign-20261030-03/{admit,simple,simple-root-review,core-result,budget,inferences}.json`;
- fases `seed`, `control`, `memory`: análise bruta, readback, exportação, hashes,
  checks estruturais e decisão Root em phase.json;
- `codex-native-focus-20261030-08.xml` e `native-prepilot-supplement-20261030-01.xml`;
- `codex-native-precore-quick-20261030-01.result.json`;
- `codex-native-standard-20261030-01.{result,freeze}.json` e JUnit indicado no recibo;
- `codex-native-documentation-close-20261030-01.result.json`: quick pós-MD e delta permitido;
- `codex-native-core-coordinator-review-20261030.md` e revisão semântica independente.

Setup01 parou antes de turnos por comparação incorreta do caminho MSIX. Setup02
autenticou, mas parou antes de turnos por comparação incorreta de backendOrigin.
Ambos permaneceram fracassos de validação local, não falhas comprovadas do modelo;
recibos originais preservados. Campanha03 teve autorização nova e não os reabriu.
Sem leitura/publicação de credenciais, stderr cru ou URLs de login nos documentos.

## Rollback e próximo slice

Não compor o provider nativo mantém o comportamento anterior. Retirar somente a
binding experimental, sem alterar Core/grants/memória. Encerrar processos próprios
e preservar perfil/recibos; não executar logout ou revogar a sessão como efeito
colateral. R0/L02 e demais áudios aprovados não foram alterados.

A composição Web explícita e a projeção legível foram implementadas sem alterar
a fonte canônica. Falta encerrar o standard NOVO e a prova LIVE própria da Web.
Desligar a flag/perfil mantém o comportamento anterior; retirar somente essa
composição, sem alterar memória, grants ou defaults. Não apagar o perfil para
contornar config.toml/contagem nem executar logout como rollback automático.
Nenhuma chamada adicional está autorizada por saldo desta campanha. Promoção
exige verificação proporcional, observabilidade, rollback e evidência de uso real;
uma única tarefa não permite declarar superioridade ou equivalência geral.
