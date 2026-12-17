# HANDOFF

## Piloto isolado de remodelagem somente leitura — 2026-11-29

Experimento em worktree destacado no head da PR #3; não altera o checkout de
trabalho nem a PR #4. Duas opções do host, desligadas por padrão, permitem
comparar a rota nativa com entrega de rascunho por leitura e, separadamente,
preservar uma evidência válida quando a segunda fonte não está autorizada.
O Core, os recibos e o leitor são reais; modelo e qualquer efeito são fixtures.
Resultado, reprodução, limites e rollback no
[runbook do piloto](docs/operations/read-only-remodeling-pilot.md).
Binding foi tratado e testado em outro worktree, sem misturar métricas.

## Publicação solicitada — 2026-10-20

Operador autorizou commit e push de todas as54alterações pendentes para
codex/publish-canonical-history-continuation-2026-10-18, sem merge para main.
Escopo: experimento Hermes, integração REA, protocolo estruturado/diagnósticos
locais, correções do gate, estudos e documentação das rodadas pendentes.
Conferência pré-commit confirmou37arquivos de código/configuração/licença
idênticos ao freeze03 do standard aprovado:11904passed/124skipped/0falhas/errors.
Artefatos privados, stores, modelos, credenciais e gravações permanecem fora
do commit. Publicação não promove a candidata ou comprova memória: o piloto
real encerrou no seed reprovado, conforme o registro da rodada abaixo.

## Experimento Hermes e gate portátil — 2026-10-20

Operador autorizou experimento concreto, comparação com baseline e resolução do
gate, com multiagentes. WIP integrado atual replanejado para F01/F02/F03/T02;
MB236 continua independente/blocked. Três frentes disjuntas: replay/proveniência
Hermes, runner/grader/E2E e portabilidade do gate; root integra provider/CLI,
executor local reproduzível e campanhas. Trabalho pendente anterior preservado.

Fatia real Hermes pin0b8dee00: composição/substituição de contexto e wire copy,
não loop completo, native tool calling ou dispatcher. Novo --hermes-context
default-off, schema de fase pelo JSON original, mesmo Core/prazos/citações e
memória canônica; sem store, dependência central ou reparo/retry novos. MIT
preservado e incluído em package-data; wheel offline não validado por ausência
de setuptools.build_meta após corrigir o TEMP do build; nada instalado.

Comparador/executor local usa corpus9024e8fb e duas configurações, seed/memória/
controle, snapshots iguais e readback/export exatos. Teto24tentativas,4por turno,
120s; cada braço para na primeira falha, outro braço não é retry. Default
preflight é inerte; execução exige flags explícitas. Modelos/contas não são
descobertos/iniciados. Ordem fixa/defaults de geração e residência não controlados;
não permite alegar ganho causal/superioridade geral. Recusa proibida fica em
teste scripted separado. Revisões corrigiram falsos positivos do grader antes
de qualquer inferência real.

Primeiro ajuste do gate introduziu regressão ao colocar temporários no workspace:
runtime privado corretamente recusou ROOT. Standard interrompido, não aprovado;
29testes inalterados de canonical mission/conta passaram fora do repositório.
Correção passou28testes, incluindo runtime canônico original; usa raiz UUID no
TEMP do sistema fora de ROOT, com pai
privado explícito opcional. Mantém checks, TEMP/TMP/TMPDIR por subprocesso sem
exclusão preexistente/globalenv, recusa PYTEST_ADDOPTS herdado e JUnit fora do
basetemp. Permissão de sockets do executor é separada, sem bypass no código.
Standard02 concluiu reprovado:11901passed/2failed/124skipped/0errors,2115,180s.
As duas falhas de mojibake são causadas pelo prefixo .tmp_ no run-root, que faz
o scanner ignorar ancestrais das fixtures. Nome corrigido para
jarvis-engineering-gate-UUID;29testes verdes/23,99s incluem os dois casos
originais e missão canônica. Scanners/exclusões intactos. Freeze03 mudou somente
gate e testes do gate; standard03 aprovado:11904passed/124skipped/0failed/
0errors,2052,195s JUnit.37hashes e conjunto de arquivos iguais a freeze03 após
o gate. Campanha real Qwen encerrada em diretório novo:6tentativas/3por braço,
sem retry/warmup/OAuth/API paga. Ambos Corecompleted/2observações, final canônica
exata em restart/export, mas ambos seed reprovados por formato/preferência.
Fatos12itens/180ms corretos na revisão humana; check numérico depende do layout.
Baseline declarou preferência indisponível; candidata omitiu label. Memória e
controle não executados conforme stopfirst, nenhum snapshot criado. Tempos
73,172s/46,281s não permitem ganho causal por ordem/cache/defaults não controlados.
Candidata permanece default-off; nenhuma promoção de qualidade.
Runbook:
docs/operations/hermes-context-comparison-2026-10-20.md. Nenhum commit/push/merge.

Verificação integrada root:670passed/149,81s e211inventário/contratos/48,12s,
zero falhas.37arquivos de código/configuração/licença/proveniência congelados
por hash para o primeiro standard interrompido; correção congelada em freeze02,
segundo standard concluído com duas falhas descritas acima.
Gate global aprovado acima. Experimento encerrado com resultado parcial; WIP
de conversa/memória segue aberto. Próximo recorte: investigar tensão entre
query/intenção/formato e autoridade no prompt nativo (causa não isolada), além
da síntese visível com prefácio interno2637chars. Só depois novo aceite seed e
campanha independente de memória/controle. Detalhes e limites no runbook.
Auditoria read-only confirmou contagens, final SQLite e17artefatos sem alteração.
Quick pós-campanha aprovado;37hashes/conjunto iguais a freeze03, diffcheck limpo.
Nenhuma alteração Python/JSON/TOML após standard; mudanças finais só documentais.

## Direção de composição tecnológica — 2026-10-20

Operador pediu que absorver o melhor de projetos existentes deixe de ser apenas
conversa e vire norte, prática e evidência, com avaliação crítica da estratégia.
Visão explicitada no Documento-Mestre §3.1; estratégia existente
docs/architecture/technology-absorption-order.md revisada, sem documento de visão
paralelo. Reuso/adaptação de código passam a ser opções reais antes de reescrita;
não há escada obrigatória de padrões primeiro ou inferioridade automática de
problemas de produto. AGENTS/README/mapa mestre/fila única apontam a direção.

Recomendação: composição seletiva guiada por tarefa, uma base por responsabilidade
e melhoria medida no conjunto. Não promessa de superar todos, nem vários agentes
como cérebros concorrentes; Core/memória/governança/síntese seguem soberanos.
Código atual pode ser substituído com evidência; custo já investido não o protege.
Alternativas, custo de manutenção, pin/licença, comparação e rollback registrados.

Próximo recorte planejado: fatia de loop Hermes reaproveitada/default-off contra
baseline, com duas fontes, memória corrigida/restart/controle e recusa pre-I/O.
Ainda sem pin/extração/instalação/execução ou ganho comprovado; não novo MB ready.
WIP1 preservado; replanejar/fechar atual antes de ativar seguinte. MB236 e estados
macro intactos. Esta rodada altera somente documentos/instruções; sem inferência,
credenciais, runtime novo ou publicação. Quick (encoding/guardrails/Ruff) passou;
23 links locais em7documentos existem; diff --check passou. Standard tentou a
suíte, encontrou erros de setup e foi interrompido, não aprovado. Reprodução
isolada do primeiro caso falhou ao criar diretório numerado no TEMP do sandbox;
o mesmo teste passou com basetemp único no workspace (1passed/aviso de cache).
Não atribuir todos os erros do gate a essa causa sem reexecução integral.
11 testes focados de guardrails/gate/absorção passaram; nenhuma nova inferência.
Hashes dos arquivos Python/JSON pendentes permanecem iguais aos do início.
Não confundir essa verificação parcial com o standard11712/124skips histórico
registrado abaixo; o gate global novo permanece não concluído.

## Qwen, memoria e estudo ai-memory - continuidade 2026-10-20

Opt-in structured_tool_output/--structured-tool-output implementado: tres schemas
fixos por fase; quando Core recomenda read_unread_report, mixed vira read-only.
Default-off e Core/parser/governanca/memoria/sintese/limites permanecem intactos.
Hint nao garante recurso novo nem cobertura; backend pode ignora-lo sem novo
guard nativo. Testes cobrem esse contraste, fences e tres CLIs/restart/controle.
REDs antes dos fixes;376 focados/146,20s e standard Windows11712 passed/
124 skipped/zero falhas/errors,11836 coletados/2527,353s pytest.20 hashes Python
e inventario permaneceram identicos durante gate. Docker daemon indisponivel,
sem reset/build; testes foreground conforme autorizacao anterior.
Depois da sincronizacao documental: quick e256 testes inventario/MCP/guardrails
aprovados/52,72s. Sem edits Python posteriores ao standard.

User ampliou autorizacao Qwenlocal/sinteticos sem teto global; ensaios ficaram
limitados voluntariamente10cada, sem warmup/retry/repair/OAuth/API paga ou prazo
maior. Total5ensaios/14tentativas/12respostas completas. Evolucao: final prematura,
comparacao incompleta, depois duas fontes lidas mas finaltimeout. Ultimo ensaio
com residencia declarada via GET fechou1comparacao util/2fontes/3calls e final
3719chars exata. Segundo turno transportou1par canonico, leu duas revisoes,
mas final expirou no prazo120s: nenhum aceite de memoria; controle nao rodou.
Todos pararam na primeira falha e preservaram bancos/logs, sem saldos reutilizados.
Causa da latencia98s nao isolada. Nenhuma inferencia nova em curso.
Runbook: docs/operations/structured-local-conversation-2026-10-20.md.

Pedido aditivo ai-memory analisado por tres agentes (arquitetura, seguranca/evals
e fit local), root revisou fontes primarias. Pin5519b89c/v3.1.2. Recomendacao:
FTS/RRF/context packing e handoffs, via projecao derivada/reidratacao canonica;
nao importar wiki como autoridade, hooks/backfill ou autoapproval. Estudo estatico,
sem clone/install/execucao/integracao/conta. Detalhes e experimentos propostos:
docs/implementation/ai-memory-assessment-2026-10-20.md.

MB236/estados macro preservados; conversa ampla e memoria real continuam abertas.
Sem commit/push/merge. Registros abaixo sao historicos, nao o estado atual.

## Conversa com memoria e confiabilidade do gate - continuidade 2026-10-20

Tres agentes independentes: testes do gate, diagnostico/conversa e viabilidade
Harness2; root revisa e executa. Os dois mecanismos de falha dos testes foram
reproduzidos deterministicamente: join20 recusa trabalho valido dentro do ticket
120; expiracao pre-Core faz teste de binding nao atingir a adulteracao. Correcao
somente nos testes: espera pelo contrato publico, cleanup finally e clock local
isolado no teste de binding com mutator atingido.145 testes servico/MCP passaram;
nao e prova da branch exata do gate historico. Producao/deadlines/guards intactos.
CLI local agora oferece --include-phase-diagnostics default-off: ate28 metadados
allowlisted sem conteudo ou persistencia.132 testes de conversa/diagnostico
passaram, incluindo HTTP/SQLite/restart reais, segundo turno contextual e controle
sem historia, com9respostas scripted. Nao e prova de qualidade de modelo real.
Regressao CLI adicional42 passed/100,68s. Primeiro novo standard interrompido
apos falhas MCP: update documental do root excedeu8 itens/lista no inventario.
RED do loader confirmou; inventario consolidado sem ampliar limite/schema,
snapshot MCP21706/24576bytes e200 testes inventario/MCP aprovados/137,06s.
Segundo standard integral concluido:11591 passed/124 skipped, zero falhas/errors,
11715 coletados/2075,648s de pytest; encoding/docs/Ruff aprovados.17 hashes
Python e inventario congelados permaneceram identicos. Primeiro gate interrompido
nao foi contado como aprovado. Skips nao promovem plataforma/capability.
NOVO piloto Qwen max9 executado uma unica vez apos standard:1 tentativa/1 resposta
concluida/primeiro byte24140ms,414 input/30 output tokens. Transporte/EOF/parser
aceitos, mas Core recusou invalid_model_message antes de ferramentas; zero
reads/analise aceita. SQLite confirmou codigo em finished/synthesized; runner
mostrou diagnostic_code_withheld por allowlist incompleta, nao causa da recusa.
Mensagem interna incompativel comprovada, variante textual desconhecida sem raw.
Final nativa2635chars conferida exatamente em SQLite/export/restart. Parada
imediata na primeira falha, sem warm-up/retry/OAuth/API paga;8nao usadas, sem
autoridade de reuso. Segundo turno/controle nao executados: memoria real pendente.
REA MCP vivo6.7.0 detecta Ghidra12.1.4/Java21 disponivel, sem alvo aberto;
IDAFree9.4/plugin presentes, provider not_configured. Nenhum binario analisado,
config global alterada ou listener iniciado. Servidor tem build_commit null;
nao equivale a bind criptografico ao pin do experimento REA anterior.
Harness2 pode encaixar pelo comparador/Evolution existentes; adapter do framework
externo nao implementado nem executado. Estudo atualizado com APIs e limites.
Runbook: docs/operations/conversation-gate-reliability-2026-10-20.md.
Inventario final21768/24576bytes, listas<=8/textos<=390, estados macro nao
promovidos. Quick aprovado e200 testes frescos inventario/MCP/guardrails passaram
em120,469s apos sincronizacao;17 hashes Python ainda sem drift. Revisao readonly
independente sem weakening acionavel. Thread cleanup nao e hard-kill/SLA.
Sem OAuth/API paga/commit/push/merge. MB236 e estados macro preservados.
Registros abaixo sao historicos e nao substituem o standard/piloto desta continuidade.

## REA, diagnostico de inferencia e OpenMausBot - 2026-10-20

Pedido novo: continuar frentes independentes e absorver REA com multiagentes.
Tres workers disjuntos (projecao REA, ponte/Core, fases locais); root integra,
revisa, executa processos/testes e sincroniza estado. Importador opt-in
apps.jarvis_rea implementado: Evidence JS estatico bounded -> projecao somente
contagens/coverage -> source-review -> Core/governanca/final/memoria canonica.
Nao executa REA e nao autentica origem/RFC8785: authority none, semantic false,
rea_call_governed_by_core false. API/defaults Core/MCP permanecem intactos.
Fases locais default-off instrumentam transporte/parser sem conteudo; EOF,
deadline/cancel/config binding e fences de callback preservados. RED antes de
implementar;257 testes REA/source-review e327 de inferencia/HTTP passaram.
Standard novo terminou com exit1/11689 testes coletados/duas falhas: espera
join(20) do worker nativo de analise e ausencia da excecao esperada no teste de
binding MCP. Os dois arquivos, repetidos sem mudancas, passaram:66 testes/246,14s.
Causa global nao comprovada; inspecao nao mostrou bypass do guard MCP nem
participacao do novo transporte no caso nativo. Nao houve novo standard verde;
WIP continua in_progress, sem aceite de fechamento.12 hashes Python preservados.

Fork REA pin00a055be/6.7.0 obtido em artefatos privados, nao vendorizado. Node25
global incompativel e addon Windows ausente. Docker Desktop iniciado sem reset;
daemon29.8.1 respondeu. Dois builds isolados falharam antes da compilacao:
Debian HTTP80 e HTTPS443 recusaram conexao; certificados nao foram relaxados.
Alternativa offline funcionou: 549 dependencias publicas exatas em cache isolado,
sem contas/install scripts, Node 24.19.0 e compile do fork em Docker sem rede.
Duas analises REA reais de dois JS sinteticos geraram Evidence 56.187 bytes,
9 nos/8 arestas/zero parse failures, sem executar o alvo e com cleanup.
Importacao/Core/SQLite/restart da segunda: uma final de 1717 caracteres/3 eventos,
defer_for_validation/quoted_for_review, sem forcar ALLOW. Oraculos privados
iniciais supunham ALLOW/imports e falharam; readback concluiu sem terceira
analise/modelo. Importacao nao e dispatch governado/utilidade homologada.
Imagem/cache/source archive retidos fora do repo; nenhuma config global.

OpenMausBot SHA1db45cab avaliado estaticamente: referencia util para tarefas,
eventos/replay, refs/takeover e motores; nao importar cerebro/contas/defaults
permissivos/enterprise. Estudo em docs/implementation/openmausbot-assessment-2026-10-20.md.
Runbook: docs/operations/rea-static-evidence-and-local-phase-timing.md.
Harness2 pin1cfe254e analisado: laboratorio para Evolution/OperatorLearningLoop,
nao motor; contrastes/experiencias, sem sandboxoff/redeampla/selecao sembaseline.
Estudo: docs/implementation/harness2-assessment-2026-10-20.md.
Proximos aceites: utilidade e dispatch REA governado, depois outras familias;
prova de memoria/modelo exige campanha nova, sem reutilizar saldos interrompidos.
MB236 e qualidade de voz seguem abertos. Zero modelo/OAuth/API paga/commit/push/
merge nesta rodada. PR#3 anterior OPEN/head71ecd0f/CIaprovado quando consultado.

## Preparacao da publicacao solicitada - memoria e continuacao - 2026-10-18

Operador autorizou subir as pendencias ao GitHub. Conjunto:31 arquivos;
18 Python inicialmente conferidos contra snapshot posterior ao standard, sem
divergencias. Staging revelou duas linhas extras no EOF de testes novos:
normalizadas em test_mission_routing_core e test_tool_loop_continuation_guidance,
AST identica confirmada e bateria fresca24passed/21,89s. Runtime nao alterado.
Destino: codex/publish-canonical-history-continuation-2026-10-18 em vthamada/jarvis,
com PR para main; merge nao solicitado. Base local/remota ae454a0 confirmada.
Sem credenciais, audios, pesos, bancos, logs ou XML de teste no conjunto.
Standard anterior a essa normalizacao:11421 passed/124 skipped/zero falhas/errors;
quick de publicacao aprovado. A checagem
de publicacao nao repete inferencias. Memoria real Qwen e MB236 seguem pendentes;
nenhuma promocao de capability por publicar codigo. Estado efetivo de envio/CI
deve ser conferido no remoto/PR; as notas seguintes precedem esta publicacao.

## Continuidade/finalizacao do loop e memoria no segundo turno - 2026-10-18

Novo pedido autorizado, mesmo WIP1. Runtime novo somente em shared/model_tool_loop:
guidance host-derived de budget/observacoes/IDs e sugestao de finalizacao, sem
novos grants/enforcement ou repair. Memoria opt-in anterior preservada; instrucao
explicita permite preferencia conversacional, nunca autoridade. Tres agentes:
testes de guidance, segundo turno e revisao readonly; root runtime/integracao/
workloads/prova/docs. RED KeyError continuation;157unit/75Core/175CLI-HTTP passaram,
selecoes sobrepostas; Ruff/diffcheck passaram. Standard desta continuidade exit0:
11421 passed/124 skipped/zero falhas/errors,11545 casos,2212,79s.
Operador autorizou NOVO piloto local max9 Qwen/sinteticos, sem retry/OAuth/pago;
duas chamadas anteriores nao usadas continuam intactas. Piloto parou no primeiro
turno:4tentativas/3concluidas/3reads, quarta timeout;1final nativa2635/39eventos.
Primeira inferencia levou~94,46s, quarta tinha~9,42s no budget total120s; causa
do custo nao isolada. Sem segundo turno/snapshot/controle/retry;5novas nao usadas.
Modelo descarregado/pesos mantidos. Complemento offline por fase: READ so antes
de observacao, FINAL primeiro apos evidencia, somenteFINAL sem saldo; nao
sugerir ID de leitura ao sugerir finalizar. RED3schemas+1ID,160unit passaram
antes do ultimo ajuste; bateria final171passed e standard aprovados, sem prova
real da versao final. Uso de memoria real ainda nao demonstrado. Proximo passo:
medir fases do transporte sem inferencias e planejar nova prova contabilizada;
nao reusar saldo interrompido. XML gerado com nome relativo incorreto foi
validado/movido para artefatos, sem mudar resultado. Runbook:
docs/operations/tool-loop-continuation-and-memory-2026-10-18.md.
Sem commit/push; registros seguintes sao historicos.

## Conversa com memoria/ferramentas e prova gpt-6.1-sol - 2026-10-18

Continuidade do WIP1 autorizado: workers memoria/avaliacao/review; root
CLI/integracao/prova/testes/docs. Historico canonico opt-in nas duas CLIs:
mesmo sujeito/sessao,6fontes/3pares/4000chars, sem anexos e screening sensivel
antes projecao, events/binding/fences. Fontes das missoes usam seam reviewed,
nao content de intent;512bundle/2048brief, envelopegrader ainda aberto.
128focados e389regressao passaram, inclusive CLI/subprocess/HTTP/SQLite/restart;
8falhas HTTP no ambiente restrito nao se repetiram com permissao de sockets,
sem mudar codigo/testes. Standard Windows concluido exit0:11390 passed,
124 skipped/zero falhas/errors;14 hashes Python preservados durante o gate.
Autorizacao: mesma conta gpt-6.1-sol/ate6 chamadas sinteticas/refresh so expirado.
Um refresh concluiu mesmo vinculo; uma inferencia falhou HTTP200/Content-Type
ausente/TEchunked. Zero concluidas/tools/segundo turno/retry/fallback; final
nativa2635/25eventos/readback confirmado. MB236 blocked; nao e conversa util
homologada/Webtools.
Download e piloto local separados foram autorizados: qwen3:4b-instruct instalado
no Ollama,2497293803 bytes. Apos o gate,4 inferencias concluidas/3 leituras
governadas (documentacao/observabilidade/documentacao); quarta proposta recusada
reused_call_id. Sem analise aceita/segundo turno/retry;2 chamadas nao usadas.
Readback local:1final nativa2635/40eventos, export exato. Modelo descarregado,
pesos mantidos; nao mudou preferencia gpt-6.1-sol ou habilitou Web. Proximo slice:
investigar instrucoes de continuacao/budget/finalizacao, sem relaxar guardas;
hipotese, nao causa comprovada. Sem commit/push nesta continuidade.
Runbook: docs/operations/canonical-history-conversation-pilot-2026-10-18.md.
PR#2 anterior integrado squash ae454a0 apos CI Linux11224/195skips aprovado;
main sincronizada antes deste novo trabalho. Notas abaixo historicas.

## PR#2: revisao SQLite e telemetria - 2026-10-18

CI do head021e10e aprovado:11213 passed/195 skipped/zero falhas, run39163449556.
Essa prova e anterior aos corretivos de revisao abaixo, nao aceite do novo head.
Tres threads triadas: IPv6 mapped ja corrigido em021e10e; SQLite sem API opcional
e telemetria pos-callback confirmados reais. Dez regressoes demonstraram RED,
depois10 passed/2.15s. Bateria integrada Windows554 passed/221.54s/zero skips:
recibo/retomada duravel, exportacao Core, provider/HTTP/CLI e guardas de publicacao.
_open so chama enable_load_extension quando a API existe; mode=ro/query_only/
authorizer continuam bloqueando escrita, tabelas alheias, ATTACH e load_extension.
Teste real de Core/SQLite prova conclusao e resume sem outra chamada ao Core
com Connection sem essa API. Nao e execucao fisica Python3.14.
Observer que revoga publicacao recebe, no maximo, uma correcao terminal
inference_finished com supersedes_previous/previous_status; contadores devem
compensar o status anterior, nao somar duas tentativas. Formato normal preservado,
correcao sem texto/query/path, callback best-effort, sem retry do modelo.
Ruff/diffcheck passaram; resultado completo do head seguinte deve ser conferido
nos checks do PR antes de merge. Nenhuma promocao de capability/conta/voz real.

## PR#2: corretivos comprovados pelo CI Linux - 2026-10-18

Implementacoes publicadas em5c4e8ae, PR https://github.com/vthamada/jarvis/pull/2.
Primeiro gate Linux completo:11198 passed/195 skipped/11 failed, exit1;
run39162142329. Nove falhas eram fixtures usando o symlink sys.executable:
fixtures agora resolvem somente o interpreter confiado do teste, sem relaxar
as guardas de paths do runtime. Novo teste exige recusa de interpreter symlink.
Duas falhas de runtime corrigidas: IPv6 mapped explicitamente recusado mesmo
quando ipaddress muda classificacao/renderizacao; arquivo pending POSIX mantem
descriptor proprio aberto ate cleanup para impedir reuso imediato de inode.
Teste determinista mapped demonstrou RED (1 failed/1 passed) antes da correcao;
caso original de substituicao falhou no CI e novo teste POSIX atesta inode/fd.
Bateria Windows afetada512 passed/2 skipped/44.75s; skips de contrato POSIX e
criacao de symlink sem privilegio no host. Nao e aceite Linux nem ML/microfone.
Regressao vizinha TTS/Core/Web:264 passed/146.50s. Quick, Ruff e diffcheck passaram.
Docker Linux indisponivel no pipe consultado;
nenhum daemon iniciado, imagem baixada ou configuracao alterada. Corretivos
exigem novo gate completo no CI antes do merge, sem bypass ou force push;
os checks do PR registram o resultado remoto posterior a esta verificacao local.
Falha inicial Windows de recuperacao duravel abaixo continua nao reproduzida;
nenhum corretivo aqui e apresentado como sua causa ou solucao.

## Preparacao da publicacao solicitada - 2026-10-18

Operador autorizou publicar as implementacoes pendentes e integrar na main.
Conjunto local:167 arquivos, branch codex/publish-harness-voice-local-2026-10-18,
base250b128; nenhuma credencial, audio privado, modelo ou runtime ignorado incluido.
Diffcheck e busca de padroes comuns de segredos/conflitos sem ocorrencias.
Primeiro standard de publicacao observou uma falha na posicao430 e foi
interrompido sem traceback/XML final. Coleta oficial11404 identificou o caso
durable crash after core commit[True]; as duas variantes passaram isoladas
(2 passed/30.81s). Web isolada65 passed/29.29s, incluindo a bateria Node.
Nova execucao standard diagnostica passou estaticos e as duas variantes no
fluxo integrado, mas a sessao do executor desapareceu em~5%, sem veredito;
consulta posterior nao encontrou os processos do gate/pytest em execucao.
Causa da primeira falha nao reproduzida; nao declarar correcao ou flakiness
comprovada. Nenhuma mudanca de runtime/testes feita para contornar essa falha.
Este e o registro pre-publicacao: gate completo Windows permanece parcial;
CI Linux do PR executa o mesmo standard e deve concluir antes do merge.
Resultado remoto deve ser conferido nos checks do PR; publicacao nao homologa
voz fluida/modelo real/MB236 nem promove capacidades experimentais.
PR documental#1 preservado separadamente. Detalhes no runbook da continuidade.

## Ollama instalado no host - 2026-10-18

Operador informou nao ter servidor local, pediu recomendacao e autorizou
instalar Ollama. Instalado0.40.5 via winget/source winget/scope user, installer
oficial GitHub com hash conferido pelo gerenciador; sem modelo/login/inferencia.
Binario: C:\Users\vtham\AppData\Local\Programs\Ollama\ollama.exe.
OLLAMA_HOST=127.0.0.1:11434 e OLLAMA_NO_CLOUD=1 persistidos no usuario;
cloud desativada confirmada no log, listener so127.0.0.1 e APIs de metadados
confirmaram versao0.40.5/zero modelos instalados/zero carregados.
Driver572.70/RTX3050Laptop4096MiB consultados, sem alterar driver.
Nao conecta automaticamente JARVIS/Web nem homologa modelo/latencia.
Standard da continuidade abaixo interrompido intencionalmente em~25% para
priorizar esta instalacao, com RAM livre~388MiB; processos do gate confirmados
encerrados, log retido, sem veredito/aprovacao. Bateria integrada475 passou
antes; standard completo continua pendente, WIP1/MB236 intactos. Runbook:
docs/operations/local-model-cli-and-asr-lifecycle-2026-10-18.md.
Quick/diffcheck pos-registro passaram;138 hashes de codigo/testes/config
preservados, sem arquivos removidos. Sem commit/push/merge.

## CLI local, HTTP chunked e ciclo de vida ASR - 2026-10-18

Continuidade do mesmo WIP1, implementacao em validacao; gate standard desta
rodada ainda pendente. Tres workers com ownership disjunto, root unico executor.
ASR Windows opt-in com handshake pre-SDK e handle real atestado; Web habilita
guard, preserva captura/runtime e quarentena em saida incerta. Cleanup so do
diretorio proprio inalterado apos saida confirmada. Linux/default lab intactos;
TTS nao usa o novo guard. HTTP JSON chunked limitado implementado, sem SSE nem
partial, mantendo CL/peerclose/deadline/cancel. CLI local explicita com modelo,
endpoint numerico loopback, relatorios selecionados e acknowledgement de
possivel egress cloud; mesmo fluxo soberano Core/ferramenta/sintese/memoria.
Sem selecionar por Web, falsear conta SIWC ou promover modelo/pesos locais.
`live` significa sockets, nao pesos reais. Primeira coleta bloqueou por basename
duplicado, renomeado; primeiro lote voz/HTTP270 passou/1falhou em linger/venv.
Janela exited->terminate tratada so com novo wait no mesmo handle. Bateria
fresca lifecycle/captura53 passou, incluindo Windowsbase/venv stdlib real.
CLI recusava por atributo de provider nao exposto (corrigido no wrapper);
fixture subprocess precisava catalogo curado absoluto com cwd/DB isolados.
Nova bateria integrada fresca475 passou/142,46s; quick e diffcheck passaram.
138 hashes congelados; standard interrompido para a instalacao autorizada
acima continua pendente. Nao usar gate historico
abaixo como aceite desta continuidade.
Na bateria de codigo nao houve ML/GPU, dispositivo fisico, download de pesos,
voz externa, conta/OAuth ou
commit/push/merge. Perfil privado e MB236 intactos. Runbook:
docs/operations/local-model-cli-and-asr-lifecycle-2026-10-18.md.

## Latencia de voz e adapter local - 2026-10-18

Recorte de codigo verificado; aceite funcional de conversa segue parcial.
Standard Windows exit0:11035 passed/122 skipped/zero falhas/errors;
129 hashes de codigo/testes/configuracao preservados. Tres frentes paralelas
com ownership disjunto; coordenador unico dos testes/processos/modelos.
Diagnostico TTS privado opt-in limita fases/bytes sem mudar stdout/resultado;
reuso de condicionamento Qwen apenas em RAM/mesmo lote, defaultoff e SDK
incompativel recusa. ASR quality/beam5 preservado; conversation/beam1 opcional
no perfil privado/CLI, sem autossubmit nem ganho real homologado. Adapter textual
ChatCompletions e HTTP loopback sem proxy/DNS/auth/retry prontos em isolamento;
HTTP/Core/ferramenta/sintese/SQLite provados com motor scripted, nao modelo real.
Ainda nao selecionavel na Web/CLI de produto; SIWC/MB236 intactos.
Revisao por fonte Ollama/Go mostrou possivelchunkedlegitimo nonstream recusado
pelo contrato inicial CL+peerclose: proximo slice e decoder HTTPchunked bounded,
nao streaming/SSE. Nao anunciar Ollama plug-and-play a partir de fixtures.
Bateria integrada658 passed/1 skipped; Ruff achou dois imports fora de ordem,
corrigidos antes do gate. Qwen real curto29chars:2,08s WAV em44,14s totais;
worker imports25,437s/model_load6,422s/generate10,344s. Nao isola o timeout
historico da final longa nem aprova qualidade vocal. Duas tentativas ASR pararam
na primeira condicao quality (~90s) com WinError32 no cleanup de temporarios;
sem comparacao beam1 valida. Prova opt-in Qwen120,03s/timeout sem partes:
imports89,281s/load16s/condicionamento4,625s; API aceitou, WAV nao concluiu,
sem ganho demonstrado/retry. Repro stdlib unica confirmou launcher morto/worker
ainda vivo e unlinkWinError32; worker saiu16ms depois sem termino extra. Nao
prova causa exata do ASR; contencao deterministica fica proximo slice. JS1282
passaram; quick e standard completos passaram. Microfone
fisico nao acionado; sem upload/conta/OAuth/install/download/commit/push/merge.
Estudo: docs/operations/fluid-conversation-options-2026-10-18.md.
Evidencias/limites: docs/operations/voice-latency-diagnostics-2026-10-18.md.
Previa restaurada em http://127.0.0.1:55203/ (novo runtime isolado), nao pareada,
generativo off/perfil de voz antigo inalterado. IAB/CUA-Playwright624x668:
DOM significativo/sem overlay, console sem erros/avisos, secao WAV abre/fecha;
sem arquivo, mic, audio, pareamento automatico ou novo pedido ao Core.
WIP1 funcional mantido; nenhuma promocao de conversa fluida ou macrostatus.

## Conversa Web por voz local e pesquisa de motores - 2026-10-17

Ponte experimental integrada/verificada; WIP1 funcional mantido: microfone
explicito -> Whisper local -> revisao separada ->
compositor/Enviar existente; fala opt-in de novos tickets allow/Core final exata
via loteQwen/Chatterbox existente e RMS real na esfera. Semcloud STT/OS fallback,
autossubmit, speakeridentity, nova autoridade ou renovacao OAuth. Hostperfil
explicito, defaultoff,mesmoOrigin/CSRF, limites e cancel/fences/auditoria local.
Servico135/perfil95/regressaoHTTP/Core/Web256 e JS1282 passaram (sobreposicoes);
TTSreal unico atingiu300s/voice_timeout sem parte concluida/reproducao; final
preservada, semretry/fallback. Probe deimportssemmodelo confirmou SDK em14,66s;
gargalo carga/geracao nao isolado. Nao e conversa fluida homologada. Microfone
fisico nao acionado; ASRreal separado concluiu10s/160charsdraft em27,81s,
semcloud/Core/confirmacao. Primeiro standard revelou5 falhas no cleanup opcional
do startup: servidor minimo legado nao expunha voice_service. Extensao agora
opcional, testes antigos intactos;68 testes de startup/regressao passaram.
Standard final Windows aprovado exit0:10704 passed/121 skipped/zero falhas;
25 hashes de codigo/testes preservados. Bateria integrada pos-correcao422 passou;
JS1282 passou. Browser desktop1280/mobile390 sem overflow/erro de console;
Core/SQLite real + tomfixture comprovou autoplay, esfera0/0,517 e stop0, sem
replay ao recuperar ticket. Isso nao e fala Qwen real nem microfone fisico.
Pendente para fechar conversa utilizavel: diagnostico carga/geracao TTS,
latencia ASR, prova fisica do mic e aceite vocal. Sem escuta continua/duplex.
Pesquisas paralelas concluidas: OpenRouter/Groq/Ollama/OmniRoute e alternativas;
VoiceStudio/GGUF candidato nao instalado nem qualidade vocal homologada.
Runbook: docs/operations/local-web-voice-conversation.md. MB236/macro intactos.
Sem commit/push/merge. Historico visual abaixo nao e aceite deste novo recorte.

## Presenca cinematografica Web - 2026-10-17

Recorte visual solicitado/aprovado pelo operador concluido no escopo local: esfera
Canvas2D volumetrica azul/ciano, quatro paineis holograficos e compositor na base,
em fixture offline e Web pareada. Reusa player WAV/RMS real; nao e captura/STT
ou voz automatica do Core. Governanca, consentimento por pergunta, tickets e
final canonica integral intactos. Sem assets remotos/dependencias/CSP relaxada.
1186 testes JS e82 Python Web/atividade passaram no host; browser confirmou
silencio0/som0,179 e stop0, com foco WAV visivel mobile390 sem overflow.
Gate da primeira revisao passou exit0:10415 aprovados/121 ignorados,15 hashes
preservados. Operador reapresentou conceito e pediu fidelidade visual direta;
revisao de composicao/brilho integrada, sem usar esse gate como seu aceite.
Marca central, quatro paineis angulares, esfera mais luminosa e piso perspectivo;
configuracao abaixo da conversa. Browser: Core nativo/final integral, sem modelo;
320/390/1280 sem overflow, dock live integral em1280x800/1672x940. Pareamento e
WAV revelam campo focado visivel. Gate standard desta revisao passou exit0:
10418 aprovados/121 ignorados, zero falhas/errors e16 hashes preservados.
Recorte visual fechado; captura/STT/TTS automatico e integracao de agenda pendentes.
Runbook: docs/operations/cinematic-presence-web.md. Sem commit/push/merge.

## Campanha de missoes F01/F04 - 2026-10-17

Implementado protocolo opt-in com25 missoes publicas sinteticas (16dev/9probe),
grader independente, comparacao pareada e CLI/Core isolado com readback exato.
V1 intacto; nenhum produto reparado, recibo de efeito inventado ou Hermes fake.
Baseline nativo:38despachos/36turnos/zero produtos aceitos,12unsupported no
denominador50; referencia ausente50naoexecutados. Gargalo observado no adapter/
roteamento lexical de brief+binding+fontes, nao prova de incapacidade geral.
Piloto OAuth gpt-6.1-sol autorizado ate10: uma tentativa de inferencia, zero
concluidas; catalogo recusou siwc_credential_expired. Parou sem refresh/retry/
fallback; nenhuma nova prova sobre o Content-Type do MB236. Tokens/custo unknown.
272 testes focados passaram apos REDs de interrupcao e cancel/prazo antes do
Core;38clarificacoes observadas/36decisoes nativas requeridas. Primeiro gate
interrompido para incluir correcoes, nao aceite; standard final Windows exit0:
10403 passed/121 skipped,10524 casos/zero falhas/errors em1717.77s;15 hashes
preservados. Recorte local fechado, campanha util/modelo real nao homologados. Runbook:
docs/operations/harness-mission-campaign.md. WIP1/estados macro/MB236 blocked
mantidos; sem commit/push/merge. Renovacao e nova tentativa exigem autorizacao.

## Retomada duravel nativa F05 - 2026-10-17

Recorte local concluido: input privado opt-in no jobs.db existente, runner
assist-only/Core nativo e recuperacao por recibo canonico sem nova chamada.
Prepared pode transferir claim expirado; started incerto nunca e reexecutado.
Cancelamento/pausa sticky, binding/CAS/fencing e reserva global Core intactos.
Tres workers disjuntos; integrador runner/CLI/verificacao. Regressao final612
passed/6 skipped/zero falhas; smoke CLI em tres processos recuperou final sem
Core e com uma tentativa. Standard Windows exit0:10131 passed/121 skipped,
10252 casos/zero falhas/errors em965.62s;12 hashes preservados.
Primeira integrada140/10 e regressao559/6/4fail/40errors sao historicas: fixture
de especialista, sandbox Windows e bug lease fracionaria comprovados/tratados.
REDs de busy/input/preflight tambem corrigidos; detalhes preservados no runbook.
Sem modelo/ferramenta externa/scheduler, promocao macro ou commit/push/merge.
F05 foundation/MB236 blocked/ultimo MB235 mantidos. Inicio16/fechamento17.
Runbook: docs/operations/durable-native-task-resume.md. Notas abaixo historicas.

## Loop modelo/Core/ferramenta F01/F03 - 2026-10-16

Slice nativo opt-in implementado: proposta JSON do modelo, politica de leitura
por chamada/recurso/fingerprint no Core, reader real de ate 3 relatorios UTF8
selecionados pelo host e continuacao com observacoes/citacoes exatas. Sintese
nativa/memoria canonica soberanas; anexo nao confiavel fora de Planning.
Budgets/cancel/drift/binding por rodada e falhas sem parciais; default desligado.
CLI exige consentimento query+reports, perfil escolhido lazy e nao login/refresh.
Tres workers disjuntos (loop, reader, E2E/policy), integrador Core/Synthesis/CLI.
Validacao local concluida: 287 focados/3 skips; 428 regressao ampliada/3 skips.
Gate standard Windows exit 0: 9972 passed, 121 skipped, zero falhas/errors;
10093 casos no XML e 12 hashes de runtime/testes preservados. Primeiro gate
completo teve 13 falhas de compatibilidade na sintese, corrigidas por acesso
opcional/default None sem editar os testes legados; historico no runbook.
MB236 blocked/ultimo MB235 mantidos; zero conta, modelo externo, publicacao,
executor geral ou retomada duravel promovida. Sem commit/push/merge.
Runbook: docs/operations/model-tool-loop-core.md.

## Continuidade F02/F05/F11 - 2026-10-14

Prazo unico opt-in da revisao de retencao agora cobre SQLite VM/lock e fecha
conexoes em falha; default recall/export preservado, nenhuma escrita canonica.
Jobs opt-in ligam quatro fixtures Docker fixas ao ledger existente, CAS/fencing,
binding revalidado, cancelamento sticky e uma tentativa sem replay no restart.
Estado terminal nao persiste prova fisica nem concede grant. Piloto CLI usa
somente ledger temporario proprio; Core/API/Web e scheduler nao ativados.
Dois workers disjuntos/revisor readonly/root integrador. REDs comprovados;
Code305 focados e121 apos hardening; memoria serial fresca51 passaram.
Primeira bateria memoria teve dois subprocess timeouts20s (291 passed/1 skip);
isolados e serial passaram sem alterar budgets; causa inicial nao comprovada,
nao ocultar como resolvida/preexistente. Prova Docker4 passou/cleanup e restart
confirmados. Primeiro standard9801 teve8 MCP failed; repro controlado de
entry expiry demonstrou falsa expectativa de drift anteshandle, nao causa
original capturada. Harness apenas2testes +2expiracoes reais,176 focados
passaram. Novo standard exit0/9803 casos:9684 passed/119 skipped/zero falhas;
13 hashes preservados. CLI extra needs_decision; outro job diagnostico passou,
sem correcao/causa original comprovada. Confiabilidade CLI ainda inconclusiva,
nao homologada por repeticao. MB236 blocked,
ultimo MB235/F02 partial/F05-F11 foundation mantidos. Sem conta/modelo,
commit/push/merge. Detalhes e proximos aceites:
docs/operations/memory-deadline-and-code-fixture-jobs.md.

## Continuidade F02/F03/F11 - 2026-10-13

Plano de revisao de retencao readonly e comparacao de trechos locais entregues
com CLIs opt-in. Labels nao autenticam operador, hashes nao anonimizam,
texto igual/diferente nao comprova verdade. Nenhuma escrita em memoria/fonte.
120 testes integrados +1 extra de historico antigo misto e43 unitarios do
runner passaram. Docker Linux real:4 cenarios passaram, cleanup confirmado;
baseline3 falhas esperadas/candidato3 acertos/isolamento5 checks/timeout real.
Nao executor generico, geracao ou aplicacao de patch. Revisao independente
corrigiu interrupcoes/evidencia de timeout; template Docker ajustado por causa
comprovada (Volumes opcional ausente). Primeiras recusas fisicas nao sao aceite.
Primeiro standard9701 casos exit1:9583 passed/115 skipped/3 failed/zero errors.
Dois positivos MCP expiraram na entrada; somente teste usa callerbudget10s.
Drift negative sem reason capturado/isolo passou; harness separa clock da
entrada e exige mutacao efetiva antes da recusa. Runtime/cliente/asyncio/UTC/
expiry guards intactos;174 focados passaram apos revisao.15 hashes congelados;
Reexecucao standard integrada Windows exit0:9701 casos,9586 passed/115 skipped,
zero failed/errors (marcadores -qq).15 hashes identicos apos gate; skips nao
validam outra plataforma ou modelo. Linux fisico F11 comprovado separadamente.
296 consumidores readonly de inventario/MCP passaram apos docs finais; quick
final e diff-check aprovados. Nenhum teste novo usa conta externa.
Runbook: docs/operations/local-retention-source-comparison-and-code-fixture.md.
F02/F03 partial/F11 foundation/MB236 blocked/ultimo MB235 preservados; sem
conta, modelo, refresh, capability promovida ou commit/push/merge. Notas abaixo
historicas; trabalho preexistente preservado.

## Continuidade F05/F06 - 2026-10-13

Atividade readonly agora tem profile opt-in e painel manual na Web local
pareada, com scope fixado no host, CSRF e fence apos leitura. Sem conteudo/refs,
ticket, Core/modelo, polling, executor ou reconciliacao. Dois workers disjuntos,
revisor independente e integracao central; corrida de sessao detectada/corrigida.
259 Python integrados e89 Node novos passaram; contagens sobrepostas. SQLite
real/HTTP/fetch/modulos DOM preservam ledger e desligamento limpa resumo.
Browser IAB sintetico validou consulta/verificacao/reload/limpeza ao desconectar,
zero erros; aba propria fechada. Primeiro standard interrompido antes do final,
9533 casos coletados; Codex Process Jobs indisponivel em win32 (exit1/sem job).
Reexecucao pelo terminal oficial concluiu: standard Windows exit0/9533 casos,
9422 passed/111 skipped, zero failed/errors (coleta/marcadores -qq).13 hashes
de runtime/corpus preservados apos docs/inventario;329 consumidores readonly
de inventario/MCP finais passaram/zero skips. Quick final e diff-check aprovados.
Skips nao validam Linux novo, voz ou modelo; sem fechamento das frentes macro.
Runbook:
docs/operations/local-job-activity-web.md. F05 foundation/F06 partial, ultimo
MB235/MB236 blocked. Nenhuma inferencia/refresh/MCP terceiro/REA ou publicacao.
Notas anteriores abaixo sao historicas; trabalho pendente preexistente preservado.

## Rodada paralela e sondagem limitada - 2026-10-12

MB236 segue blocked. Nova autorizacao permitiu uma unica tentativa gpt-6-astra
com mesma pergunta/conta e leitura limitada do corpo recusado. Sessao expirada,
um refresh oficial da mesma conta passou. HTTP200/CT ausente/TE chunked, parser
sem defeitos; unica leitura416/4096 bytes tem prefixo SSE aparente nao validado.
Sem corpo bruto armazenado/modelo aceito, sem guard relaxado ou retry/fallback.
Browser proof falhou e nao repetiu POST; instancia propria encerrada. Export
readonly quiescente confirmou unico turno/final nativa2635/21 eventos,
ALLOW/rejected/inference_failed/analysis0. DOM/reload novos nao comprovados.
Fonte exata da omissao ainda nao comprovada; outra inferencia novo consentimento.

Operador autorizou outras frentes multiagentes: T03 portabilidade fixtures
Linux; F13 novo piloto readiness MCP -> relatorio Core/Memory sem dispatch
governado; F05 resumo readonly de jobs selecionados. Ownership/testes/runbooks
exclusivos registrados em execution-backlog.md. Integracao local validada,
sem promocao de capability, conta compartilhada, commit/push/merge implicitos.
F05 final71 e F13 final160 passaram com revisao cruzada/locks de evidencias e
pipes reais fechados; T03 voz512 passou Windows/Linux. Gate Linux completo
apontou3 falhas auxiliares corrigidas: Dockerfile exato no source archive e
ROOT explicito em dois filhos -I de testes SIWC. Runner32 e storage88 passaram
nos dois SO; locks/timeouts/contencao preservados, nenhum runtime de conta
alterado. Standard Linux9185 passed/239 skipped/9424 casos, Windows9303
passed/111 skipped/9414 casos: exit0/zero falhas, contagens dos marcadores -qq.
Windows global cobre apps finais e foco/quick cobrem ferramentas auxiliares
atuais;14 hashes de apps/diagnostico/corpus preservados depois dos gates.
Detalhes: docs/operations/parallel-wave-readiness-activity-and-linux.md.
Notas abaixo descrevem rodadas anteriores; runbook OAuth traz atualizacao atual.

## Origem HTTP e revisao PR-1 - 2026-10-12

MB236 continua blocked. Investigacao readonly do transporte nao comprovou
defeito local corrigivel; guard/schema/caps preservados, sem mudanca no codigo
do runtime. Instancias temporarias proprias sao descritas abaixo.
GET publico sem conta/corpo:401/JSON, TLS verificado/issuer publico conhecido/
peer publico, server cloudflare, sinais API/CF presentes, via ausente, sem
overrides de routing.142 HTTP/TLS/Core/Memory passaram; hashes iguais ao
standard anterior. Sonda local ignorada por Git, self-test sem rede/conta,
usa factory observadora sobre HTTPS real e marca injected_transport.
Uma tentativa unica autorizada gpt-6-astra/pergunta exata pela Web/Core:200,
CT ausente, headers presentes/parser sem defeitos, TE chunked declarado.
Server cloudflare/CF trace presente/cache hint presente, sinais API ausentes,
via/envoy ausentes; TLS issuer conhecido/peer publico. Isso e compativel com
resposta de borda, NAO identifica componente que omitiu CT, cache hit, WAF,
quota ou conta. Sem corpo/headers/certificados/IDs brutos, refresh/retry/fallback.
Final nativa2635 exata a Memory/export/GET/reload; ALLOW/rejected, analysis0,
consentimento apagado, zero pageerrors; browser/servidor proprios fechados.
Store/SQLite retidos. Prova instrumentada nao homologa modelo/qualidade.
PR-1 docs/autoevolucao revisado no head e9f4144: exatamente2 Markdown,31 links
relativos validos, proposta nao aceita coerente, sem bloqueador novo no diff
identificado. CI vermelho; erro terminal tambem no baseline. Docker readonly/
sem rede reproduziu INTERNALERROR exit3 do teste TTS: paths C:/ invalidos em
POSIX e patch global de Path quebra o reporter. Reproducao pura confirmou
recusa legitima/zero filesystem IO. Nao corrigi TTS nesta investigacao OAuth,
nao publiquei review/comentario nem resolvi thread/merge/push. Detalhes:
docs/operations/pr-1-documentation-review-2026-10-12.md e runbook OAuth.
Proximo passo: triagem da entrega externa, sem outra inferencia automatica;
correcao CI em recorte separado. Notas abaixo historicas.
Gate standard final Windows:9222 casos,9111 passed/111 skipped/zero failed/errors.
Runtime/corpus inalterados por hashes; PR segue aberta no mesmo head e9f4144.
Este gate nao substitui o CI Ubuntu da PR; reproducao Linux esperadamente falhou.

## Parsing e enquadramento OAuth - 2026-10-12

MB236 blocked para aceite real. Operador autorizou diagnostico e uma nova
tentativa unica, mesma conta/modelo/pergunta, refresh somente se expirada.
Seis fases opt-in/26 categorias fixas para versao HTTP, headers empty/present,
defeitos do parser, presenca de media type e enquadramento CL/TE. Schema5/max256,
None/default, guard/caps/recusa publica intactos; sem corpo, header bruto,
texto de defeito, identidade/credencial ou dependencia central nova.
48 unitarios novos e9 TLS/Core/Memory/restart;62 casos adicionais de allowlist.
723 focados antes da ampliacao de10 adversariais,48 unitarios finais aprovados.
Standard global Windows9222 casos:9111 passed/111 skipped/zero failed/errors.
Runtime/corpus com hashes iguais apos gate. Preflight real selecionado validou
vinculo e escopo; sessao nao expirada, zero refresh.
Uma tentativa unica gpt-6-astra/pergunta exata em UUID Web novo: catalogo,
selecao/provider passaram; HTTP1.1/200, headers presentes, parser sem defeitos
detectados, Content-Type ausente, Content-Length ausente e Transfer-Encoding
chunked declarado. Recusa unsupported_response_encoding antes de ler corpo.
Nao apareceu MissingHeaderBodySeparatorDefect; nao atribuir causa ao servico,
gateway ou conta, nem provar corpo valido. ALLOW/rejected/inference_failed,
final nativa2635 exata a Memory/export/GET/reload (hash no runbook), zero
pageerrors, consentimento apagado, um POST Web. Browser/servidor proprios
fechados, dois SQLite/store preservados. Sem reenvio/fallback/tools/promocao.
Proximo recorte: investigar origem da resposta sem declaracao SSE; nova
inferencia exige novo consentimento. Ultimo validado MB235, F01/F06 partial.
Sem commit/push. Notas abaixo historicas; runbook real-oauth-acceptance.md.
Pos-metadados:307 consumidores readonly inventario/MCP passaram. O primeiro
resumo autoral excedeu512 caracteres e foi recusado pelos validadores; somente
texto reduzido para500, nenhum cap/schema/assertion relaxado. Runtime/corpus
mantiveram hashes do standard; gate quick e diff-check finais aprovados.

## Retomada OAuth - 2026-10-12

MB236 blocked para aceite real: login oficial concluido, operador confirmou
mesma conta; novo registro local validado/plan_scope_granted=true/DPAPI, pois
mapping/client/host antigos ausentes. Isso nao prova restauracao/binding ao
registro perdido. Nenhum token de outro app importado; sessao nao expirada,
zero refresh. Hashes de runtime/corpus iguais ao standard8992 passed/111 skipped.
Uma tentativa unica gpt-6-astra/pergunta exata em Web UUID novo: catalogo,
selecao/provider passaram, HTTP200, response_media_type_missing e
response_encoding_identity, depois unsupported_response_encoding antes de
ler SSE. Categorias indicam media type ausente/vazio e encoding identity/vazio/
default; nao distinguem header ausente de valor vazio ou provam bytes do corpo.
Nenhum corpo lido/registrado; nao afirmar stream valido, causa do servidor ou
resposta concluida do modelo. ALLOW/rejected/inference_failed, final nativa2635
exata a Memory/export/GET/reload; SHA256 no runbook. Um POST Web, zero pageerrors,
sem reenvio/fallback/tools. Somente instancia/browser proprios fechados, stores
retidos. Proximo recorte candidato: investigar falta de media type esperado,
sem relaxar parser/aceitar corpo por hipotese; nova inferencia exige novo
consentimento. Ultimo validado MB235; modelo/qualidade nao homologados.
Sem commit/push. Notas abaixo registram estados anteriores.
Pos-metadados da retomada:296 consumidores readonly de inventario/MCP
passaram; quick, CLI readonly e diff-check aprovados. Runtime/corpus mantiveram
hashes do standard; somente docs/estado da prova atualizados nesta retomada.

## Rodada ativa - MB236 - 2026-10-12

MB236 blocked para prova real: diagnostico MIME/encoding refinado e validado.
69 unitarios novos e16 TLS/Core/Memory,24 casos parametrizados adicionais e
772 focados integrados passaram. Standard global Windows9103 casos:8992
passed/111 skipped/zero failed ou errors; auditoria readonly sem bloqueador.
Hashes de runtime/corpus iguais antes e depois do gate. Duas fases host opt-in
com12 categorias fixas; schema/max256/default None/recusa publica intactos.
Sem headers brutos/corpos, descompressao, retry, fallback ou limite ampliado.
Operador autorizou uma nova tentativa unica gpt-6-astra/mesma pergunta e
refresh somente se a mesma sessao expirada. Preflight local selecionado
recusou siwc_storage_unavailable. Checagem dirigida confirmou diretorio privado
escolhido ausente (parents existentes); nao prova revogacao, expiry ou autoria
da ausencia. Nenhum refresh, catalogo real, inferencia, login ou outro store
acessado. Nenhuma instancia Web/browser real nova iniciada nesta rodada.
Tentativa autorizada nao realizada, nao consumida como envio de pergunta.
Depende de restaurar o store escolhido ou autorizar novo login da mesma conta;
nao criar/importar outra conta implicitamente. Ultimo validado MB235; F01/F06
partial e qualidade nao homologada. Sem commit/push. Notas abaixo historicas.
Pos-metadados:296 consumidores readonly de inventario/MCP passaram; quick,
CLI readonly e diff-check aprovados. Runtime/corpus continuam com hashes do
standard; somente docs/estado e expectation de inventario mudaram depois dele.

## Publicacao solicitada - 2026-10-07

Operador autorizou publicar todas as implementacoes pendentes na main:
MB229 aMB235 locais e correcao de catalogo/diagnostico local MB236. Publicacao
nao homologa modelo/qualidade nem fecha MB236, que permanece blocked. Branch
local main, origin/main conferido por fetch; sem merge/force-push necessario
se referencias permanecerem alinhadas. Gate standard da rodada anterior
aprovado (8883 passed/111 skipped),296 pos-metadados e quick; runtime/corpus
inalterados. Revisao de publicacao exclui credenciais/stores/logs/screenshots
locais ignorados. Nenhuma nova inferencia, refresh ou implementacao nesta rodada.

## Rodada ativa - MB236

MB236 blocked para aceite real. Diagnostico host opt-in implementado/testado:
326 novos (273 unitarios transporte,34 composicao host,19 TLS/Core/Memory),
535 focados integrados e177 regressoes em bateria separada passaram. Baterias
podem se sobrepor; nao somar como casos unicos. Auditoria readonly revalidou
binding apos callback terminal. Standard global Windows aprovado:8994 casos,
8883 passed/111 skipped/zero failed ou errors. Skips nao homologam outro ambiente.
Sessao escolhida comprovadamente expirada; um refresh explicito autorizado
concluido. Uma nova tentativa unica com gpt-6-astra/pergunta sintetica recebeu
HTTP200, depois unsupported_response_encoding antes de aceitar SSE. Codigo
abrange Content-Type invalido OU Content-Encoding nao identity; nenhum header
remoto bruto/corpo foi registrado, nao afirmar compressao ou MIME especificos.
ALLOW/rejected/inference_failed; final nativa2635 exata a Memory/export eGET/
reload. Zero pageerrors; um POST Web; nenhuma resposta de modelo aceita.
Somente instancia/browser proprios fechados; stores retidos. Sem reenvio,
fallback, tools, conta alternativa ou promocao. Proximo recorte: distinguir
MIME/encoding por categorias fixas, corpus/gate antes de corrigir causa provada.
Nova inferencia requer novo consentimento. Ultimo validado MB235; F01/F06 partial.
Runbook real-oauth-acceptance.md. Notas abaixo sao historicas.
Pos-metadados desta rodada:296 testes de inventario/consumidores MCP readonly
passaram; quick, CLI readonly do inventario e diff-check aprovados. Runtime e
corpus de diagnostico nao mudaram apos standard; somente docs/estado e
expectation de inventario atualizados. Nenhum commit/push nesta rodada.

MB236 blocked para aceite real: fechado DOR da correcao minima de catalogo. Coordenador
altera somente oauth_http.py: cap2 MiB para200 GET api.openai.com/v1/models;
demais endpoints/sucessos/erros ficam256 KiB, schema/count/JSON/deadline/cleanup
intactos. Worker corpus unitario em test_siwc_catalog_budget.py; worker E2E
Core/Memory em test_large_catalog_core.py; worker auditoria readonly. Sem
edicao concorrente de centros compartilhados nem acesso de workers a contas.
Gate standard antes de nova consulta do catalogo real; escolha de modelo e
consentimento para pergunta continuam humanos. Ultimo validado MB235.
Nao homologar MB236 sem evidencia real exigida; notas abaixo sao historicas.
Runtime/corpus congelados:114 unitarios e12 E2E novos passaram sem skips;
540 existentes passaram fora de OneDrive, incluindo credenciais sintéticas.
Primeiro focused498/7F/35E recusou credstore dentroOneDrive corretamente;
repetido emTemp proprio sem relaxar guard. Auditoria readonly sem bloqueador.
Gate standard global Windows aprovado,8668 casos coletados. Uma nova consulta
real CLI de catalogo da conta explicitamente escolhida passou:5 escolhas,
fixed_https_transport, authority=none. Sem inferencia/refresh/fallback.
Operador escolheu gpt-6-astra e autorizou uma unica pergunta sintetica. Uma
tentativa Web em runtime UUID novo recebeu ALLOW, generative_status=rejected,
inference_failed; final nativa2635 caracteres exata ao export apos parar a
instancia propria. Um POST Web, recovery/reload GET exatos, zero pageerrors.
Nao houve reenvio/refresh/fallback. Diagnostico atual colapsa causas internas:
nao prova HTTP status, etapa da falha ou que o modelo recebeu a pergunta.
Modelo/qualidade nao homologados. Proximo recorte e diagnostico bounded sem
corpo/credenciais e corpus local; nova prova real exige novo consentimento.
Pos-metadados:296 testes de inventario/consumidores MCP readonly passaram;
gate quick, CLI readonly do inventario e diff-check aprovados. Runtime e
corpus126 nao mudaram apos standard. Sem commit/push nesta rodada.

## Atualizacao 2026-10-06 - MB235 done; OAuth real conectado

MB235 done local: tres workers com ownership disjunto; coordenador browser,
Core/export/docs/gate. Standard global Windows completo aprovado, 8542 casos
coletados.45 Node novos (33 DOM/12 layout), Web1053,14 negativas Python e121
focados passaram. Em390x844 pareado, Enviar passou de1670.63 para736.08 px,
menos934.55 px e operavel na primeira tela. Keyboard/manual recovery/GET/
native/disconnect/parserfail aprovados; final3298 exata ao export canonico
apos parar instancia propria. Parser/controller/API/Core/Memory intactos.
Runbook: docs/operations/compact-local-conversation-web.md. F06 partial mantida.
Depois de sincronizar estado/documentos,379 testes de inventario/UI/Core/MCP
passaram, incluindo stdio real e Web1053; gate quick, CLI do inventario e
diff-check aprovados. Lista F06 consolidada para8 referencias apos recusa do
validador; nenhum limite foi ampliado. Runtime aprovado nao mudou depois do gate.

Operador escolheu ChatGPT/Codex via OAuth e conta nova no diretorio privado
proposto fora de Git/OneDrive. Connect SIWC real concluido com conta externa
validada e plan_scope_granted=true; DPAPI CurrentUser, sem importar tokens
do Codex ou expor credenciais. Catalog CLI recusou; um diagnostico redigido
confirmou siwc_response_limit_exceeded (body maior que256 KiB). Nenhum modelo
foi escolhido, nenhuma inferencia/refresh/retry automatico/fallback pago foi executada.
MB236 blocked para homologacao real: corrigir budget do catalogo com corpus/
gate antes de pedir selecao do modelo. Nao aumentar limite OAuth global por
conveniencia nem alegar inferencia/qualidade aprovada. Runbook:
docs/operations/real-oauth-acceptance.md. Consumidor MCP Core F13 e candidato
independente ainda sem DOR fechado; F11 Linux depende do daemon disponivel.
Notas seguintes sao historicas, nao estado vigente desta rodada.

## Atualizacao 2026-10-06 - MB233/234 done local; MB235 ready

MB233 fechou leitura humana readonly do complemento Web; MB234 fechou MCP
stdio proprio do inventario autoral e CLI opt-in, sem consumidor no Core.
Dois workers parser/UI e um worker MCP em arquivos disjuntos; coordenador
assets/CLI/provas/gates. Desenvolvimento isolado paralelo, aceite integrado
MB233 seguido de MB234, WIP 1. Ultimo validado MB234; protocolos, final
canonica e soberania preservados. Nenhuma conta/modelo real ou capability
externa promovida. Inventario continua authored_snapshot/product_ready=false.

145 testes parser/33 DOM Node novos; Web1008 passou duas vezes e no gate global.
159 Python worker (117 unit/42 stdio) e 55 root novos: 214 novos; bateria de
217 com 3 existentes passou. Browser Chrome headless em perfil temporario/Core proprio:
final de 3298 codepoints exata por SHA256 ao export canonico apos parar instancia;
projecao/citacao, reload/GET/unico POST generativo/retorno nativo/mobile/disconnect.
CLI real valida selecao/inventario sem Core. Import-I/contagem selecionada e
diagnostico stdout corrigidos com testes apos auditoria readonly cruzada.
Standard global Windows completo passou com 8528 casos coletados. Ferramentas visuais do app tiveram
timeouts, nao contados como provas; processo/browser proprios encerrados.
Runbook: docs/operations/web-projection-and-readiness-mcp.md.

MB235 e o unico proximo integrado ready: compactar pareamento/introducao e
aproximar compositor operavel e resposta. Leitura humana validada em destaque;
final integral recolhida apenas apos parser+fences validos e sempre acessivel,
nativa/falhas abertas. Ownership UI/layout disjuntos e browser/docs/gate no
coordenador; parser/controller/API/Core/Memory intactos. Aceites na fila unica.
F06 partial e F13 foundation mantidos; voz/conta/modelo reais, consumidor MCP
governado, demais frentes e sistema completo continuam abertos. Sem banco
humano, modelo externo, nova prova Linux, commit ou push. Conferencia apos
sincronizar metadados: 311 testes passaram no host; gate quick, CLI MCP textual
real e git diff --check passaram. Sandbox Windows bloqueou numbered temp dirs
do pytest; runner proprio confirmado/encerrado, repeticao em basetemp novo
validado no workspace, sem relaxar assertions. Notas abaixo historicas.

## Atualizacao 2026-10-06 - MB232 done local, MB233/234 ready

Tres workers disjuntos configuracao/port lazy, Core/readback por ticket e Web v2.
Coordenador contrato/startup/HTTP/E2E/browser/docs/gate. V1 nativa preservada;
default off e consentimento por pedido, perfil/modelo somente no host. Nenhuma
conta/modelo/rede externa ou store humano acionado nesta prova: transporte
injetado e Core real em runtime proprio, sem alegacao live.222 Python novos
e141 Node novos passaram sem skips;830 Web Node completos. Browser final3131
exata ao export canonico, reload/GET e perda GET simulada com um POST, DEFER
visivel e retorno v1; mobile/disconnect aprovados. Auditoria readonly cruzada
sem bloqueador; standard global Windows completo passou com 8314 casos
coletados. Ultimo validado MB232; conta/modelo reais e qualidade permanecem
aceites separados. Runbook:
docs/operations/local-generative-analysis-web.md. Notas seguintes historicas.

Proximo integrado MB233 ready: painel humano readonly do complemento,
parser bounded e UI em paralelo, final canonica inteira intacta. MB234 ready
independente: MCP stdio de inventario autoral com tool/script fixos e scope
readonly, sem bridge no Core, conta ou sandbox de SO alegado. Ownership e
aceites na fila unica. Inventario continua snapshot, nao produto pronto.
Nenhum store humano, modelo externo, nova prova Linux, commit ou push.
Conferencia final apos sincronizar metadados: 132 testes focados passaram;
gate quick, consulta readonly do inventario e git diff --check passaram.
Pytest focado apenas avisou que nao podia escrever seu cache; testes intactos.

## Atualizacao 2026-10-06 - MB231 done local, MB232 ready

Tres workers disjuntos auth/HTTP, Core/readback e cliente LIVE. Coordenador
startup/E2E HTTP/Core/restart/browser/gate. App opt-in separado da fixture:
--authorized --port0, runtime fresco preservado, pareamento unico120s, sessao900s,
ticket/result120s/max64; um Coreativo, nenhuma repeticao POST. Final soapos
Memory/eventos/readback, DEFER/BLOCK visiveis; Operational.execute deny-before-body,
sem modelos/egress/conta/tool.302 Python novos e136 Node novos passaram/0skips,
Web689 Node completos. Browser final congelado pair/PT -> final2635 codepoints
exata ao export readonly canonico; reload/GET e perda GET simulada recuperam
mesmo ticket com unico POST. Mobile390x844 sem overflow/scroll interno; disconnect
limpa DOM e resultado antigo401. Gate standard global Windows completo passou,
8092 casos coletados. MB231 done neste recorte; sem nova prova Linux/modelo real.
Metadados finais verificados:112 testes focados, gate quick e diff-check passaram.
Auth de posse da sessao local nao pessoa/OS/multiusuario; stopwaiting nao Core
rollback; unknown aposfalha pode ter commit; restartnaorecuperaticketefemero.
Nada em storehumano, nova provaLinux ou commit/push. Runbook:
docs/operations/local-authenticated-analysis-web.md. Notasseguinteshistoricas.

Repriorizacao: MB232 ready para complemento generativo opt-in na Web via seam
MB229 existente; v1 nativa intacta, contrato v2 explicito, default off,
consentimento por ticket e configuracao somente no host. Workers separados
config/adapter, Core/readback e cliente; coordenador contratos/startup/HTTP/E2E.
Prova prevista Core real/transporte injetado, nunca live por inferencia;
aceite de conta/modelo reais separado e posterior. Criterios/rollback na fila.

## Atualizacao 2026-10-06 - MB230 done local, MB231 ready

Tres workers disjuntos: intent/binding tests, exportador/Core E2E e leitor Web.
Coordenador integra aliases de dominios, binding aditivo Orchestrator nativo/
Graph, painel separado e prova browser.599 Python e209 Node novos passaram
sem skips nas baterias; suite Web553 Node incorporada ao pytest por wrapper.
Paridade EN/PT preserva pesos/especialistas/autonomia; DEFER nao chama modelo.
Final canonica de registros novos pode ser exportada readonly apos restart e
vista manualmente na Web, origem nao autenticada; nao e API/live conversation.
Prova browser publica sintetica: texto exato, recusa hash/contexto, lifecycle
e mobile390 sem overflow. Gate standard global Windows completo aprovado,
7790 casos coletados. Primeiro gate revelou scroll interno contrario ao design
(removido, teste intacto) e recusa MCP nao reproduzida: assertion agora inclui
motivo fixo; prazo/runtime inalterados.106 Web/MCP focados e nova prova browser
passaram, segunda execucao global completa passou. MB230 done neste recorte.
MB231 ready: conversa Web local autenticada, app opt-in separada da fixture,
browser -> Core assist_only -> Memory/eventos -> final exata. Pareamento de
sessao local nao e identidade humana/multiusuario; sem efeitos/tools/login.
Workers auth/HTTP, Core/readback e cliente live disjuntos; contratos/gate com
coordenador. Criterios/rollback na fila unica execution-backlog.md.
Nenhum modelo/conta/store humano, commit
ou push. Runbook docs/operations/pt-analysis-and-offline-conversation.md.
Notas seguintes historicas; objetivo completo permanece aberto.

## Atualizacao 2026-10-06 - MB229 done local, MB230 ready

Operador retomou implementacao com multiagentes. Workers disjuntos entregaram
leaf de analise generativa, session port lazy e corpus Core/HTTPS persistente;
coordenador integrou Synthesis/Orchestrator/Memory/CLI, contratos e gate.
Complemento opt-in naturalmente ALLOW/core_guidance_only, core_reasoning
interno preservado, sem especialista/efeito/confirmacao pendente. Modelo
recebe entrada atual e quote revisada bounded, nao historico/corpo/identidade.
Final unica canonica; projecao Planning omite anexos nao confiaveis sem apagar
memoria. CLI standalone explicita, no login/refresh/retry e readback obrigatorio.
TLS real sintetico revelou retiming de socket fechado EOF, corrigido tambem
no catalogo. Cleanup catalogo falha fechado. 527 testes novos MB229 e94 do
inventario paralelo passaram, total621/zero skips nas baterias novas. Gate
standard global Windows completo aprovado apos corrigir corrida de startup no
teste MCP, sem ampliar prazo de producao ou dispensar RPC/cancel/cleanup.
MB229 done neste recorte, nao promovido. Painel de prontidao16 frentes derivado em
paralelo, sem substituir norte/fila. Sem conta/modelo externo/store humano,
nova prova Linux, commit/push. Runbook docs/operations/generative-analysis-core.md.
MB230 ready: paridade EN/PT de intent E dominios de analise delimitada, em
paralelo com exportador e visualizador Web manual de turno canonico. Prova
nativa mostrou PT DEFER por aliases de observabilidade/telemetria e verbos;
nao alterar pesos/priors/autonomia ou remover especialistas para obter ALLOW.
Pacote offline nao autenticado nao fecha Web live; API propria fica separada.
Criteria/ownership/rollback em docs/implementation/execution-backlog.md.
Notas seguintes historicas; objetivo do sistema completo permanece aberto.

## Consolidacao Git autorizada - 2026-10-05

Operador confirmou commit e push de todas as implementacoes pendentes ate
MB228 na main. Nao havia branch separada: esta entrega consolida o trabalho
local sobre o baseline MB217, sem nova implementacao de MB229. Gate standard
global Windows completo e619 testes novos do MB228 passaram na rodada anterior;
codigo permaneceu inalterado nesta consolidacao. Dados privados, modelos,
audios e stores/artefatos de runtime ignorados nao integram o snapshot.
Identidade e resultado do envio devem ser conferidos em git log/status/remoto.

## Atualizacao 2026-10-05 - MB228 concluido localmente

Fonte revisada local request-scoped implementada nos contratos opcionais e
Knowledge/Orchestrator/Synthesis; tres workers entregam intake, consumer e
TLS->Core/restart. Texto remoto nao entra em query/snippets/roteamento; evidencia
permanece caller_declared, unknown e unverified. Governance assist_only nativa
pode DEFER; citacao literal para revisao nao conclui tarefa nem concede efeito.
Final citada retida normalmente; projecao de turnos para Planning omite somente
o bloco literal nao confiavel, sem apagar a memoria canonica.
CLI opt-in implementada com readback da final/eventos e redacao integral
inclusive quote crua; auditoria sem bloqueador restante.619 novos testes
consolidados passaram/zero skips;151 relacionados passaram apos falha do
primeiro standard26% (input legado sem campo opcional, fallback None corrigido).
Novo standard global Windows completo passou100% com runtime congelado;
MB228 done neste recorte local, sem promocao do sistema inteiro.
MB229 ready apos repriorizacao: complemento generativo no
subset analysis/core-only naturalmente ALLOW, sem elevar autonomia/efeitos.
Sem fetch externo/modelo humano/capability promovida/commit/push nesta rodada.
Runbook: docs/operations/reviewed-source-core.md. Notas seguintes historicas.

## Atualizacao 2026-10-05 - MB227 HTTPS concluido localmente

Adapter credentialless e CLI standalone implementados; URL/IPv4 publico443,
bindings exatos, TLS nativo sem DNS/proxy/redirect/retry/keylog ambiente.
Parser CL OU chunked bounded/EOF, observacao UTF8 exata sem autoridade e
default content-free.699 testes focados distintos passaram/zero skips; TLS real com CA
sintetica/loopback proprio, nenhum alvo externo ou Core/store humano acionado.
Tres workers entregaram parser/transporte/corpus; auditoria cruzada sem
bloqueador e runner Linux dev ajustado (22 testes; sem rebuild/prova Linux nova).
Gate standard global Windows passou completo; MB227 done no recorte local,
sem promocao de capability ou aceite externo. CLI endurecida contra texto
forjado oversized antes de encode; 78 CLI/runner passaram apos ajuste.
Runbook: docs/operations/credentialless-https-observation.md.
MB228 ready: fonte revisada request-scoped -> conhecimento/Core/sintese/memoria,
nao autoimportar corpus nem tratar envelope exportado como prova autenticada.
Ownership intake, consumer e E2E disjuntos, centros com coordenador.
MB226 e notas seguintes historicas; objetivo do sistema completo aberto.

## Atualizacao 2026-10-05 - MB226 player Web longo concluido localmente

Tres workers disjuntos: playback/RIFF, parser adversarial e lifecycle/UI tests.
Coordenador: app/HTML, Pythonaggregate->Node, browser e docs/gates.600s/32MiB,
PCM16mono/stereo, preparacao em macrotarefas cancelaveis, sem autoplay/upload.
344 JS e173 Python focados passaram/zero skips;126s/600s reais assembler->JS
com PCM/digest exatos. IAB selecionou600s sintetico, speaking_local/RMS0.033,
cancel durante preparacao idle/0; mobile390 sem overflow, override restaurado.
Gate standard global Windows final passou; MB226 done no recorte local.
Teste MCP de evidencia recebeu budget10s e contador de consulta;56 MCP passed,
sem alterar runtime/prazo default. Tentativas/gate no runbook. Nenhum audio/modelo/store humano,
Core live, conta/API mutante ou commit/push. Naturalidade da voz nao avaliada.
Runbook: docs/operations/long-local-wav-web-playback.md. MB225 e anteriores
abaixo sao historicos; objetivo do sistema completo permanece aberto.
Proximo MB227 ready: leitor HTTPS credentialless de escopo fechado; contratos,
limites e referencias TLS/HTTP verificados. Nao e browser engine/navegacao autonoma.

## Atualizacao 2026-10-05 - MB225 lote integral concluido localmente

Workers disjuntos entregaram segmentador/assembler, SDK batch, E2E e bateria
publica do supervisor; coordenador integrou adapter/CLI/docs. `--tts-batch`
recompoe exatamente final ate6000 codepoints/16 partes600; uma carga de modelo,
deadline unico e agregado ate32MiB/600s, sem retry Core/playback automatico.
Core nativo final1097 chega ao lote fixture, memoria/restart preservados.
732 testes focados/zero skips,13 registry/assets e172 JS passaram. Regressões
de prazo pos-audit/cleanup, leitura readback e recusa corretiva tambem passaram.
Gate standard global Windows final passou; MB225 done no recorte local.
Auditoria cruzada final sem bloqueador restante. Gate iniciado antes das duas
correcoes de prazo foi interrompido e substituido por nova execucao completa.
Nenhum modelo/audio/store humano/login ou commit/push acionado. Qualidade
vocal nao aprovada. Runbook: docs/operations/full-final-local-tts-batch.md.
Proximo MB226: compatibilidade manual Web para agregado longo; esfera/RMS ja
existe, player atual120s nao cobre teto600s, nenhum autoimport/upload planejado.
Notas abaixo sao historicas, nao fila atual.

## Atualizacao 2026-10-05 - MB224 final persistida -> TTS local

Rodada concluida com tres workers: adapter/bindings/audio/tests, opcoes CLI/tests,
e E2E/auditoria. Coordenador integra transcript-review, localizador temporario,
docs/gates. Autorizacao vocal separada, paths/config antes IO, memoria/final
exatas antes laboratorio, nenhuma truncagem ou retry Core.542 testes focados
passaram/zero skips (93 adapter,154 options,57 E2E e238 regressoes relacionadas).
Auditoria endureceu consumo atomico, volume local, preflight sem probe de temp
e eventos locais com readback; falha de audit impede sucesso de audio.
Gate standard global Windows passou; MB224 done no recorte local. Final nativa
sintetica observada com1097 caracteres ultrapassa limite600: segmentacao exata
sera MB225 ready, nao encurtar final para alegar voz completa.
Runbook: docs/operations/persistent-final-local-tts.md. Nenhum modelo/reference
humano/mic/playback/store humano/conta externa ou commit/push acionado.

## Atualizacao 2026-10-05 - MB223 transcricao Web -> Core

Tres workers disjuntos entregaram controller/testes JS, CLI/validador e E2E/DOM;
coordenador integrou painel, app handlers, registry47/asset e factory persistente
local sem mirror externo. Consentimento/prazo/export unico no browser; pacote
nao e auth/ticket. Console revalida bytes/schema/hash, revisao nova MB221 e
Core real assist_only/scope vazio/memoria/governanca/final.273 Python e172 JS
focados passaram/zero skips; browser picker/export/discard sinteticos/CRLF e
mobile sem overflow verificados. Gate standard global Windows passou;
MB223 done no recorte local, auditorias finais sem bloqueador.
Runbook: docs/operations/reviewed-transcript-web-to-core.md. Sem conta/modelo,
audio/mic humanos, API mutante, commit/push ou bootstrap em store humano.
Web conversa continua fixture; apenas handoff manual explicito chega ao Core.
Proximo MB224: final persistida -> fala local opt-in, qualidade vocal separada.

## Atualizacao 2026-10-05 - MB222 OAuth e catalogo locais

Tres workers disjuntos: PKCE/callback/CLI E2E, JWT real/storage adversarial,
HTTPS/catalogo/session E2E. Coordenador: contratos, DPAPI/store/lock, composicao
e CLI standalone chatgpt-account (46 comandos). Cliente publico explicito,
state/nonce/PKCE, ID token RS256/JWKS por PyJWT opcional, perfis opacos e
refresh serializado entre processos. Account switch/refresh/disconnect cercam
providers antigos; nenhuma autoridade Core. Cancel apos commit atomico mantem
sessao/disco consistentes. Tests RSA/loopback/DPAPI reais com dados sinteticos,
HTTPS/browser injetados;613 focados passaram/6 skips POSIX/symlink Windows;
storage final82 passed/6 skips apos ultima regressao e auditoria sem bloqueador.
Gate standard global Windows passou; MB222 done no recorte local. Sem
login/request/modelo real, token humano,
revogacao remota ou API mutante. Runbook/threat model/rollback:
docs/operations/siwc-local-account-and-catalog.md. Extra siwc PyJWT[crypto]
instalado somente no venv para prova; sem dependencia central no Core.
Proximo recorte MB223: revisao ASR em superficie local F07/F06; qualidade
vocal permanece aceite separado. MB218/219 local e no-go API intactos.
Sem commit/push ou stores humanos alterados.

## Atualizacao 2026-10-05 - MB221 transporte/revisao/jobs

Tres workers disjuntos: HTTPS/SSE SIWC opt-in sem login/modelo real, bridge ASR
review exato sem envio automatico e ledger readonly existente. Coordenador:
job-inspect standalone (45 comandos), Core port com consumo atomico/no replay/
downgrade e erros/status content-free. Revisao cruzada corrigiu downgrade do
modo local para fixture; nenhuma autoridade nova. Core continua assist_only,
scope vazio, memoria/governanca/sintese soberanas.472 focados passed/2 skips
symlink indisponivel no Windows; gate standard global Windows passou. MB221
done no escopo local, auditorias finais sem bloqueador. Nao melhora voz nem ativa conta/
API mutante. Runbook: docs/operations/parallel-wave-transport-transcript-and-job-inspection.md.
Sem commit/push, request externo/modelo, mic ou stores humanos. MB218/219 done
local e no_go_for_public_mutating_api intactos.
Estado historico desta onda: MB222 planned, depois implementado na nota acima;
superficie de revisao ASR F07/F06. Qualidade vocal exige aceite proprio.

## Atualizacao 2026-10-05 - MB220 produtos locais de revisao

Pos-MB219: utilidade diaria nas frentes existentes code/knowledge, sem API ou
autoridade nova. Dois workers disjuntos, terceiro auditor read-only. Coordenador
integrou code-review/research-review standalone, stdinUTF8 bounded/duplicates/
depth/nonfinite guard, erros fixos e conteudo opt-in JSON escapado. Redacao
necessaria => conteudo inteiro omitido, nunca quote/diff alterado com hash antigo.
Assets/completions regenerados;44 comandos. Patch usa reviewer existente sem
host read/test/apply. Research: spans Unicode/hash exatos por overlap lexical,
validade declarada unknown/current, stale/future withheld, verdade/conflito nao
avaliados. Nao e sintese Core, modelo, ingestion ou capability promovida.
310 testes focados passaram/zero skips; auditoria sem bloqueador; Ruff global ok.
Gate standard global Windows final passou; MB220 done. Exemplos/limites:
docs/operations/local-review-products.md. Sem commit/push, rede/contas ou stores
humanos alterados. MB218/219 done e no_go_for_public_mutating_api intactos.
Primeiro gate teve timeout30s de subprocess novo; budget de startup do teste
agora60s (runtime/guards intactos);28 CLI passaram em39.24s; standard repetido
e aprovado. Quick final verifica somente docs apos sincronizacao; nao e
release Linux nova, promocao Core ou conclusao do JARVIS inteiro.

## Atualizacao 2026-10-05 - MB218/MB219 fechados no escopo local

Continuidade com dois workers disjuntos: aceite CLI entre containers e auditoria/
corpus de concorrencia/storage. Coordenador implementou runner opt-in persistent:
volume Docker novo com nonce/labels, local driver sem Options, ownership revalidado
por fase, mount fixo sem host bind, image SHA/source archive pinados, rede none.
Erro/interrupcao preserva volume; cleanup nao confirmado nao vira sucesso.

Seis fases reais em containers distintos/ext4: prepare/inspect/diff opt-in,
confirm/replay refusal, os._exit86 apos efeito antes do commit, recover com a
mesma autorizacao, replace/rollback independente e verify de Governance/Memory/
lineage/outbox/eventos redigidos. Corpus final no volume:224 passed/5 skips
exclusivos Windows,274.60s. Tmpfs final:224/5 em30.95s. Windows focado:74/13
skips Linux. Gate release Linux e standard Windows finais passaram; doc quick
gate segue a sincronizacao. Volumes/containers finais ausentes por inspect exato;
somente dados sinteticos removidos, imagens/cache preservados. Sem commit/push.

Novas provas: apply/rollback com writer em OUTRO processo SQLite recebe busy/locked
durante claim/rename; pausa antes => zero claim/efeito. Seis falhas storage:
ENOSPC no fsync staging e EIO no commit journal/receipt/canonical; reload real,
preclaim sem efeito, apos efeito recovery historico mesmo pausado sem nova claim.
Seams pontuais nao provam disco realmente cheio, VFS/fsync C ou perda de energia.
Auditoria de binding/fallback/first-effect scope nao encontrou bypass concreto.

MB218 done: os criterios de aceite tecnico automatizado do console local foram
cumpridos; nao exigiam homologacao humana no backlog. MB219 done: corpus,
runbook/security audit e gates satisfeitos, decisao go_for_bounded_local_linux_sqlite_opt_in
e no_go_for_public_mutating_api. Nao confundir fechamento com sistema completo,
autenticacao humana, executor Windows, PostgreSQL first-effect ou deploy geral.
SFC005/API mutante continua ausente; identidades sao bindings locais/TCB.
Garantias de power loss/host reboot exigem campanha propria antes de ampliacao.

Evidencia/criterios/limites:
docs/operations/mb218-mb219-persistent-readiness-2026-10-05.md.
Fila MB212-219 esgotada; proxima repriorizacao deve focar produto diario pelas
frentes mapeadas, sem abrir SFC005 automaticamente nem promover fixtures.

## Atualizacao 2026-10-05 - Docker recuperado e prova fisica Linux

Operador retomou explicitamente a prova Docker/Linux, confirmou que o reset
acidental pela interface atingiu somente ambiente de testes e autorizou update.
Docker Desktop atualizado via WinGet/instalador oficial com hash verificado:
4.36.0 -> 4.93.0; Engine 29.8.1 linux/amd64. Sem novo reset, reboot do Windows,
limpeza manual de sockets, contas ou mounts do host. O backend Linux subiu.

Primeira prova encontrou falha real: rollback antes de sua reserva fisica
confundia journal da mutacao fonte com journal de rollback. Kernel agora
distingue somente receipt/cleaned sem metadata de rollback, confere vinculo
exato e receipt Governance, e exige pedido original; console revalida missao
antes de retry, sem nova confirmacao nem autoridade historica inventada.
Regressoes reais: restart/retry/idempotencia, missao pausada e plano estrangeiro.
Runner physical agora mostra contagens e motivos dos skips.

67 testes Windows focados passaram antes da ultima ampliacao do corpus;
prova Docker final: 202 passed/5 skipped em 28.77s na imagem dos gates,
todos os skips exclusivos de Windows; primeira prova aprovada levou 18.24s.
Python 3.11.17, tmpfs temporario/rede none/read-only/caps none, fontes selecionadas.
Primeiro gate Linux expôs sintaxe multiline f-string Python3.12 em tres tools,
incompativel com minimo3.11 declarado. Expressoes corrigidas sem mudar saida;
33 testes report/grammar e20 testes runner Windows passaram. Gate intermediario
tambem detectou linha longa, corrigida. Gates standard e release Linux passaram.
Primeira suite global completa expôs11 falhas: interpreter symlink na imagem,
Git ausente, dois imports psycopg antes da guarda e duas bordas de manifest.
Runner resolve apenas seu interpreter confiado; guardas voz/modelos/sources
nao relaxadas. Git ausente registra unknown; PG sem backend continua skip.
Fixture traversal agora cria nested para POSIX; manifest rele o mesmo descritor
bounded e compara bytes, mantendo metadata/hash/path e sem alegar snapshot
contra adversario same-UID. 64 testes Windows focados passaram/6 skips PG.
Release chama active-cut como modulo, sem depender de install editable; regressao
CLI em subprocess sem site/PYTHONPATH. Baseline development e smokes SQLite
passaram no container, sem PostgreSQL/Node controlados. Active-cut: 8 cenarios,
7/7 route matches e 7/7 workflow matches; nenhuma promocao atual inferida disso.
Teste de redacao MCP Windows excedeu 3s sob carga, recusando corretamente;
reteste isolado passou. Esse teste agora usa timeout 10s explicito, sem mudar
runtime/default nem testes de expiracao/cancelamento. 63 testes focados passaram.
Gate standard Windows final passou: encoding, guardrails, Ruff e suite completa.
Cleanup dos containers temporarios aprovados confirmado por nomes exatos;
imagem/cache de desenvolvimento preservados. Nenhum commit/push nesta rodada.
MB218 in_progress/MB219 blocked e API SFC005 ausente preservados: aceite
operacional, auditoria/readiness e campanha em storage persistente sao distintos.
Evidencia/reproducao: docs/operations/linux-physical-validation-2026-10-05.md.

## Atualizacao 2026-10-04 - intent readonly e inferencia extrativa integrada

Continuidade com tres workers/coordenador. Executive usa familias de palavras e
negacao local: draft textual nao e execucao, planning readonly nao e operacao.
Positivo misto, quotes/sources, negacao dupla, controles e oversized pedem
clarification; markers highrisk continuam conservadores. Planning legado sem
restricao e preservado; diretiva nao concede grant nem autorizacao.

Synthesis opt-in ModelInferencePort complementar aceita somente refs/offsets/quotes
exatos da entrada atual. Default off; composicao confiada vincula provider e
evidence mode, somente fixture/injected_transport, sem HTTP/conta/modelo real.
Final nativo nunca substituido; quotes verificadas rotuladas untrusted/escapadas,
nao fatos. Guarda: exatamente allow, native coherent, analysis, sem operacao,
adapter, clarification, confirmacao pendente ou objetivo contido. Snapshots de
request contra tamper; fallback exato se invalid/late/failed. Campos observaveis
fixed status/code/mode/count; Memory persiste o mesmo final. Common native e
LangGraph; scheduler opcional e fixture, nao prova LangGraph controlado.
Deadline exige port cooperativo; nao mata Python arbitrario.

259 testes focados passaram (100 intent/Core +27 Synthesis +49 adversarial
+8 flow +75 harness). Core TEMP positivo: bounded_core_action explicito na
fixture, allow e zero Operational dispatch; assist_only/default off fazem zero
infer calls. Duas falhas de review fechadas: markup ativo e mutation de
request binding/output budget. Corpus/grader intactos: antes5 finais/121 eventos,
depois5 finais/136 eventos;3 needs_decision permanecem, agora1 allow_with_conditions
e4 defer nos5 turnos. Nenhum produto util ou modelo real promovido.
Gate standard global final Windows passou: mojibake, guardrails, ruff e suite
completa.3344 testes coletados, nao3344 passes; skips de plataforma/optional
backend permanecem sem prova. Quick gate final verifica docs sincronizadas.
Runbook: docs/operations/parallel-wave-intent-and-extractive-synthesis.md.
MB218 in_progress/MB219 blocked/Linux deferred/SFC005 API ausente preservados.
Sem commit/push, rede, contas, arquivos humanos ou mudanca Web/voz.

## Atualizacao 2026-10-04 - recall lexical, patch review e fronteira de sujeito

Continuidade autorizada com tres workers disjuntos. Seletor lexical readonly
de StoredTurn com scope/frescor/budgets/correcoes explicitas e evidencia
untrusted; comando standalone memory-recall inspeciona SQLite existente
quiescente com snapshot/whole-history subject check, conteudo opt-in e saida
redigida. Nenhum Core/default DB criado pelo comando. PatchReviewer em memoria
gera diff/preimages/hashes revisaveis e verifica stale/tamper; nao aplica patch,
executa host code ou concede autoridade. Sem dependencia central nova.

Auditoria encontrou exposicao cruzada session_id: corrigida verificacao
metadata-only de todo historico antes de request claim/resolucao de pause,
recover e specialist shared memory. Sessao/missao estrangeira, mista, legacy
unbound com sujeito explicito ou orfa e recusada. Referencias de missoes em
turnos/continuity/checkpoint tambem verificadas antes de replay; related mission
nao herda owner por session_origin. Origem de specialist previous context
revalidada antes do reuso: exact user_id da row nao sobrevive a contaminacao
posterior da sessao/refs de missao. Historico proprio continua elegivel,
reutilizacao concreta ainda obedece lifecycle nativo. Entradas opcionais
LangGraph cobertas; fixture antiga agora tem turno canonico de origem.
Nao e autenticacao nem reserva atomica de first-use; user_id=None permanece
legacy/unbound. PG recebeu inicializacao faltante de pause resolutions existente;
paridade SQL estrutural nao substitui banco PostgreSQL real.

Auditoria confirmou por que operator_tasks continuam needs_decision:
classificacao lexical confunde negacoes/draft com execucao; planejamento pede
clarificacao e Governance preserva isso. Sintese nativa ainda estrutural, nao
produto pedido. Nao enfraquecer governance/grader; proximo recorte util deve
melhorar interpretacao e integrar candidato de inferencia pela sintese soberana.
177 testes focados passaram/1 skip Windows;34 regressões centrais passaram.
Gate standard global final Windows passou com codigo congelado apos as ultimas
correcoes: mojibake, guardrails, ruff e suite completa.3192 testes coletados no
estado final; isso nao significa3192 passes, ha skips opcionais/plataforma.
Quick gate documental final confirma a sincronizacao sem nova mudanca de runtime.
Runbook: docs/operations/parallel-wave-recall-and-patch-review.md.
MB218 in_progress/MB219 blocked, Linux deferred/API SFC005 ausente mantidos.
Sem commit/push, rede, contas, arquivos humanos ou promocao.

## Atualizacao 2026-10-04 - MB218/219 e avaliacao de utilidade paralela

Operador pediu implementacoes pendentes MB218/219 e pacotes independentes.
Tres workers disjuntos entregaram hardening console, corpus/runbook seguranca
e operator tasks; coordenador integrou guarda Memory/Operational/kernel.
Dispatch marker nao basta para novo efeito: scope canonico revalidado sob
BEGIN IMMEDIATE SQLite antes da claim, mantido ate efeito/receipt e liberado
antes do callback Memory. Recovery de claim historica exata continua possivel
apos pausa; modo derivado do kernel, nao UI. Provider obrigatorio/failclosed;
PostgreSQL sem scope nao recebe fallback. Sem dependencia central nova.

Console: desired-file descriptor/regular/single-link/bounded, staging atomico
inclusive primeiro save/no-overwrite e receipt cache exato. Corpus reproduziu
dez allows indevidos antes da guarda; agora nega drift de missao/workitem.
WP-QUALITY-01: tres produtos versionados/scorer independente/redaction.
Piloto Core real isolado: 5 finais/121 eventos, tres needs_decision; utilidade
e recall semantico ainda nao demonstrados. Nao alterar grader para esconder isso.

Validacao integrada inicial:203passed/29skipped, mais21fixtures de modo kernel
passaram separadamente. Piloto Core reexecutado pelo integrador confirmou
os cinco finais/121eventos e os tres needs_decision. Primeiro gate standard
falhou na race preexistente de leituras por id/request de decision attribution;
releitura restrita de counterpart ausente/exato corrige idempotencia sem aceitar
conflitos. Doze testes da area passaram, incluindo seis regressões
deterministicas reais SQLite. Gate standard global repetido passou (mojibake,
guardrails, ruff, suite completa). Gate release global Windows passou:
suite completa, axis artifacts, release signal, active cut, closure historico
e validation development (nova suite completa + smokes SQLite TEMP).
Runner physical Linux agora inclui suites MB219 e wiring/receipt proof;
19 testes locais do runner passaram, sem execucao Docker. 3014 testes foram
coletados no estado final; coleta nao equivale a 3014 passes, ha skips de
plataforma/permissoes/optional backend. Release e baseline development sao
evidencia local, nao prova fisica Linux nem promocao desta fronteira.
Runbook: docs/operations/parallel-wave-physical-boundary-and-task-evals.md.
MB218 in_progress/MB219 blocked, Linux/Docker deferred e API SFC-005 ausente.
Sem commit/push, contas, rede, arquivo humano ou mudanca em Web/voz.

## Atualizacao 2026-10-04 - redesign da experiencia Web

Pedido do operador: frontend ainda precisa melhorar bastante. HTML/CSS
reorganizados com esfera integrada/contorno mais legivel, conversa central,
campo de pedido prioritario, contexto secundario e laboratorio local recolhido.
Historico de exemplo nativo inicialmente recolhido; pedido simulado o abre e
compacta hero. Exemplos so preenchem/focam, sem envio; nav acompanha hash e
abre painel de voz. Aviso de demonstracao/sem Core e controles seguros mantidos.
Sem dependencia nova, Core/live integration, commit/push ou retomada Linux.
README operacional e bateria DOM sincronizados; verificacao desta rodada
registrada em apps/jarvis_web/tests/design-browser-verification.md.
52 JS/39 Python Web passaram; gate standard global Windows passou (mojibake,
guardrails documentais, ruff, pytest). Smoke IAB desktop1440/tablet900/mobile390
sem overflow; exemplos sem submit, conversa/reset, dialog/foco, voz simulada,
WAV sintetico level0.015/stop/remove e picker JSON offline confirmados.
Screenshots em Codex visualizations/redesign-20261004, fora Git/OneDrive;
viewport temporario restaurado. Previa propria65238 mantida para inspecao.
Aceite estetico do operador ainda nao aferido. MB218/219 preservados.

## Atualizacao 2026-10-04 - identidade visual com esfera reativa

Operador forneceu imagem e propôs esfera de partículas que vibra durante fala.
Implementada no cockpit Web: Canvas2D ciano/translucido, contorno fluido/core,
repouso sutil, envelope de amplitude, pause/reduced-motion/visibility e mobile.
Sem dependência central nova. Fala fixture continua simulada/rotulada; ensaio
separado WAV PCM16 escolhido explicitamente toca apenas ao clicar, RMS real,
sem mic/upload/URLs/persistência/arquivo do dublador. Não é Core->TTS live.

Smoke IAB real: WAV sintético local speaking_local/level0.011, interrupção idle/0;
picker TEMP inicial recusou por acesso, cópia de fixture acessível passou.
Mobile390x844 sem overflow; 52 JS e36 Python Web passaram. Gate standard global
Windows passou; README operacional apps/jarvis_web/README.md sincronizado.
Prévia usa servidor próprio loopback/porta efêmera, sem reiniciar8765; servidor
e tab de entrega podem ser encerrados sem alterar runtime. Sem commit/push,
capability promovida ou retomada Docker/Linux. MB218/219 preservados.

## Atualizacao 2026-10-03 - referencias C e composicao Core paralela

Operador pediu aproveitar melhor o material e continuar frentes multiagentes.
Selecao limitada/read-only por energia20ms implementada; tres referencias perto
de C com bordas quietas, sem afirmar frase completa/voz limpa. Small e Turbo
publicos pinned/hash verificado rodaram offline em cada janela exata; discordaram
nas tres, nenhum rascunho confirmado. Qwen Base0.6B/seed42 gerou tres ICL draft
(8.72/9.68/10s) e controle C2 x-vector-only10.4s, sequenciais CUDA/24kHz monoPCM16.
Original498.25s manteve hash; copias Codex visualizations conferidas fora Git/
OneDrive. Sem upload/playback automatico, nova escuta ou qualidade promovida.

Tres workers entregaram pilotos isolados Core real/SQLite TEMP: memoria entre
sessoes (4turnos/115eventos, tracking2 do mesmo sujeito/0 distinto, recall
semantico util NAO demonstrado); jobs com fencing/max_attempts1/sem replay
(30eventos, governance defer_for_validation/needs_decision persistido/reaberto);
MCP readonly proprio -> metadados nao confiaveis -> final canonico
(3eventosMCP/29Core, defer_for_validation). MCP ainda nao e chamada governada
pelo Core; bindings locais nao sao auth. Pausa/cancel nao desfazem memoria
ja persistida. Todos opt-in, nenhuma capability promovida ou efeito externo.

Bateria conjunta345 Python passed/1 skip Windows +42 JS passed; gate standard
global Windows passou apos estabilizacao dos workers. Runbook:
docs/operations/parallel-wave-refined-voice-and-core-pilots.md.
MB218 in_progress/MB219 blocked, Docker/Linux deferred; porta8765/bancos humanos
preservados. Sem commit/push. Proximo resultado de produto: inferencia/conversa
util subordinada ao Core e recall util, nao mais um piloto confundido com fechamento.

## Atualizacao 2026-10-02 - comparacao de referencias vocais

Operador pediu escolha de trechos e testes. Comparacao local concluida com
3 referencias de 10s (44–54, 220–230, 360–370), mesma frase/seed42 nos dois
motores, sequenciais CUDA. Selecao exploratoria baseada no rascunho, nao escuta
ou prova de fala limpa. Chatter conversational preserva watermark.
Perfil qwen_icl_draft explicitamente separado do ICL confirmado: ref_text ASR
nao revisado, transcript_confirmed=False, metadata review_required=True e
reference_transcript_reviewed=False. qwen_icl segue exigindo texto confirmado;
nenhuma capacidade promovida. Janela ICL exata/read-only, texto em stdin privado.
Seis inferencias reais concluiram em CUDA, mono PCM16/24kHz. Duracoes Chatter
A/B/C=13.16/9.76/10.44s; Qwen A/B/C=8.00/8.88/8.32s. Isso nao mede fidelidade
ou integridade da fala por escuta. Qualidade ainda depende do operador.
Artefatos originais no TEMP, copias de entrega no diretorio Codex visualizations
fora de Git/OneDrive, com hashes conferidos. Manifest privado preserva parametros.
149 testes focados passaram/1 skip Windows; gate standard global Windows passou.
Sem commit/push, upload ou retomada Linux.

## Atualizacao 2026-10-02 - qualidade vocal e transcricao local

Operador rejeitou primeiras amostras como roboticas e pediu transcricao do WAV
original. Perfis experimentais implementados: janela explicita/seed, Chatter
conversational e Qwen ICL com texto revisado/confirmacao obrigatoria. Nova amostra
Chatter real CUDA: 5.32s, PCM16 mono/24kHz, ainda sem aprovacao perceptual.
Nao tratar como problema resolvido. Qwen ICL ainda nao executado com referencia
confirmada; rascunho ASR nunca equivale a texto exato autorizado.

Whisper-small publico pinned/hash verificado em ambiente separado; transcritor
offline escreve TXT/JSON privado no TEMP, original somente leitura, sem upload
ou identificacao de falantes. Primeiro passe de 498.25s concluiu em 200.33s,
mas apresentou repeticoes artificiais/timestamps deficientes na conferencia.
Reexecucao em 25 janelas independentes de ate20s concluiu em 84.2s, cobrindo
0–498.25s; repetições longas do primeiro passe ausentes, mas palavras/frases
ainda incorretas. Rascunho nao apto a ICL sem revisao; marcas aproximadas de
janelas, nao alinhamento fonetico. Validacao focada: 140 passed/1 skip Windows;
gate standard global desta rodada passou no Windows. Rascunho entregue tambem
como arquivo de visualizacao fora do repositorio/OneDrive para acesso do operador.
Nenhuma promocao, commit/push ou retomada de Docker/Linux.

## Atualizacao 2026-10-02 - quarta onda local validada

Operador autorizou Chatterbox PT-BR e Qwen3-TTS local com seu WAV e continuidade
multiagente. Pesos publicos fixados/hash verificados, SDKs em ambientes separados
ignorados. Referencias/amostras privadas no TEMP fora do workspace OneDrive;
nenhum upload, hardware de audio aberto ou capability promovida. Chatter PT-BR gerou
5.12s e Qwen3-TTS 5.68s reais, sequenciais CUDA, mono PCM16/24kHz; hashes
relidos. Fidelidade ainda depende de escuta, nao atestada. Final padrao Core
excede limite600 do piloto; composicao recusa sem truncar, integracao fisica
de conversa/fala ainda aberta.

Web inclui consentimento/revisao exata/final/playback fixture. MCP stdio chama
servidor readonly proprio real, sem auth/grant/servidores pessoais. Runner empirico
executa baseline/candidato; piloto Core real fez 12/12 medicoes, mesma revisao,
6 turnos canonicos/155 eventos por braco, score exato 0/6, nenhum dispatch.
Isso prova pipeline, nao ganho de inteligencia. Runbook:
`docs/operations/parallel-wave-local-tts-and-empirical.md`.
Gate standard global final passou no Windows; 241 testes Python focados passaram
com 1 skip de symlink Windows, e 42 JS passaram. Primeira coleta concorrente
falhou no mock de stdout ainda em alteracao; gate repetido apos estabilizacao
passou integralmente. Piloto Core->TTS valida somente final canonico; fluxo
positivo dos testes usa sintese/worker explicitamente fixture e default real
recusa final3227, sem truncamento. MB218/219 abertos; Docker/Linux deferred.
Sem commit/push; servidor humano 8765 preservado.

## Atualizacao 2026-10-02 - terceira onda, Linux adiado pelo operador

Docker nao iniciou: socket userAnalyticsOtlpHttp.sock inacessivel (erro 1920).
Tentativas pontuais falharam sem remover socket/dados; sem reset/reboot/imagens.
Operador pediu adiar infraestrutura e continuar. Nao retomar Docker/WSL sem
nova solicitacao. MB218 continua in_progress e MB219 blocked; sem prova Linux.

Multiagentes implementaram voz fixture com consentimento/revisao/exato submit,
final/TTS simulado e leitura HTTP real de fixture loopback delimitada, sem
cliques/browser engine. Coordenador compoe voz revisada com Core real,
governanca, memoria temporaria/sintese final, assist_only e nenhum dispatch.
Sem hardware, autenticacao, provider real ou clonagem vocal. Porta 8765 e
bancos humanos preservados. Cancelamento nao desfaz request ja entregue ao Core.

Recovery de confirmacao agora reconcilia cache somente de receipt exato ja
persistido pela Governance; nao cria/renova autorizacao. Ancestors Linux do
runtime endurecidos; corrida central precheck/claim/pausa permanece MB219.
Runner Linux source-only preparado com testes locais, sem container executado;
README limita privacidade de arquivos visiveis e cleanup best-effort.

Runbook: `docs/operations/parallel-wave-voice-and-local-observation.md`.
Gate standard global passou no Windows. Bateria focada: 263 Python passed e
11 skipped (dez Linux, um symlink OS); 25 JS passaram. Piloto de voz/Core CLI
completou com sintese real e speech sintetico, sem dispatch. Sem release/
promocao ou commit/push. Proximos slices independentes:
revisao de voz na UI, MCP local readonly, evolucao empirica isolada. API/auth e
efeitos seguem fronteira governada; Linux deferred por decisao do operador.

## Atualizacao 2026-10-02 - segunda onda implementada, gate standard passou

Multiagentes entregaram console fisico MB218, Web com importacao readonly de
snapshot real e job-service duravel fixture. Coordenador integrou CLI/registry,
composicao opt-in com mesmas autoridades MB217, contrato compartilhado e
exportador readonly pelo Core. Referencia/completions CLI regeneradas; pytest
global passa a incluir testes do console.

Revisao cruzada corrigiu symlink/hardlink/reparse de ledgers e leitura WAL que
criava sidecars. Exportacao aceita somente DB quiescente DELETE-mode, sem
migracao da origem; arquivo offline nunca autentica/autoriza. Requests Linux
guardam input sensivel owned 0600, nao preflight/diff efemero. Windows CLI so
prepare, metadata runtime opt-in e request ephemeral; nenhuma execucao fisica.

MB218 esta in_progress; MB219 bloqueado. WSL docker-desktop sem Python e daemon
Docker parado impedem prova Linux nesta maquina sem nova preparacao externa.
Nao simular plataforma ou marcar done por skips. Ainda falta gate release para
fechar composicao fisica; nenhuma capability foi promovida. Sem OAuth/API,
agendamento real, memoria humana multiusuario duravel ou nova prova autoevolutiva.

Recovery sem journal revalida escopo atual no console antes de primeiro efeito;
recovery historico permanece permitido apos pausa. Revisao registrou em MB219
distincao central entre claim novo e reconciliacao, inclusive corrida pausa entre
precheck e claim: nao considerar esse risco resolvido no kernel pela guarda local.

Runbook: `docs/operations/parallel-wave-core-snapshots-and-jobs.md`. Testes locais
e E2E exportador -> controller passaram; gate standard global final passou.
Bateria focada: 154 Python passed, 8 skipped (sete dependem Linux e um symlink
requer privilegio OS); 25 JS passaram. Browser confirmou DOM inicial; file
chooser nao completou, portanto nao ha prova de importacao visual nesta rodada.
O servidor Web ja aberto precisa reinicio manual para carregar novo allowlist;
nao foi encerrado. Bases humanas antigas e claim experimental preservadas.
Sem commit/push. Historico abaixo descreve ondas e estados anteriores.

## Atualizacao 2026-10-02 - primeira onda implementada com multiagentes

Tres implementadores entregaram inferencia offline, cockpit Web fixture e code
AST restrito. Coordenador integrou contrato bounded e piloto proposta -> patch ->
testes -> metadados -> Core real (governanca, memoria, sintese), com runtime
temporario e assist_only. Nenhum dispatch ou patch fisico; sem novos deps.

Revisao cruzada corrigiu falhas de consistencia do parser e injeção de console
de producao no piloto. Memory/Observability agora fecham conexoes SQLite apos
commit/rollback, evitando handles presos na limpeza Windows. Schema local legado
nao foi migrado. Gate standard global passou no Windows; 240 testes Python da
nova onda e 13 JS passaram, mais browser desktop/mobile. Skips Windows nao
comprovam backend Linux; nao houve gate release ou promocao runtime.

Probe inicial pelo builder padrao falhou no schema legado e deixou uma claim
experimental na tabela runtime_request_claims (sessao isolated-code-pilot),
sem turno final. Consulta readonly confirmou o registro; nao foi removido.
Piloto final usa exclusivamente seu runtime temporario, com cleanup verificado.

Comandos, testes, limites e rollback:
`docs/operations/parallel-wave-local-pilot.md`. MB218/219 continuam abertos;
nenhuma capability promovida. OAuth/HTTP/API real, sandbox de SO, voz, demais
frentes e autoevolucao empirica ainda precisam implementacao. Sem commit/push.

Proximo recorte de produto: fronteira readonly cliente/Core autenticada e provider com
consentimento; preservar fixture ate existir evidencia real. Historico abaixo
descreve planejamento anterior, nao estado atual dos novos pacotes.

## Atualizacao 2026-10-02 - mapa executavel multiagente

O pedido seguinte do operador desdobrou as oito macrofrentes da auditoria em
13 frentes de produto e tres transversais, detalhadas em
`docs/implementation/parallel-implementation-map.md`. Cada frente tem primeiro
WP, inputs/outputs, ownership real/proposto, dependencias, testes, criterio de
aceite e proximo slice. O mapa cobre Web, voz, mobile, browser/computer, code,
integracoes e MCP, alem de Core/API/inferencia, memoria, pesquisa, jobs e evolucao.

Desenvolvimento isolado e integracao agora sao distinguidos no planejamento:
ate tres workers + coordenador por onda, WIP integrado 1 e fila micro unica.
Contratos reais estao em `shared/contracts/__init__.py`; composicao/servicos
centrais pertencem ao coordenador. Novos caminhos do mapa ainda nao existem.

Voz inclui entrada e saida; identidade Eduardo Borgerth e requisito desejado
para etapa futura autorizada/licenciada, com pipeline provisoria independente.
Nao houve login, contato, clonagem, deploy ou pacote runtime iniciado.
MB217 continua baseline; MB218 unico ready e MB219 dependente, ambos abertos.
Proxima execucao deve fatiar o lote inicial no backlog e despachar implementadores,
nao repetir a auditoria nem gerar outro mapa equivalente.

Fechamento documental: tres revisoes independentes aprovaram o mapa apos
correcao da leitura Linux/WSL; contagem local confirma 13 frentes, tres
transversais e 16 fichas iniciais. Gate standard completo passou via Python
da `.venv`, assim como diff check e guardrails. Skips Windows nao comprovam
backend Linux nesta rodada; nao houve gate release ou promocao runtime.

## Atualizacao 2026-10-02 - auditoria de produto e programa paralelo

Auditoria read-only por tres agentes e pesquisa primaria de Hermes/OpenAI
registradas em
`docs/implementation/2026-10-02-gap-map-and-parallel-program.md`.
O relatorio cobre todos os 37 estados limitados do mapa, lacunas adicionais
de inferencia/composicao/plataforma e oito frentes com ownership, dependencias,
testes e marcos de utilidade. Baseline implementado continua `MB-217`.

SIWC oficial via Responses e o caminho proposto de OAuth, condicionado a
registro/consentimento/elegibilidade; nao copiar client ID ou credenciais
Codex/Hermes. A preview rejeita `multi_agent` e `max_output_tokens`; a API
geral e o fluxo de plano nao sao intercambiaveis. Dots entra como referencia
para responsabilidades, delegacao e contexto, nao como cerebro instalado.

Autoevolucao atual possui registros, reflexao template, review, guidance e
lifecycle verificavel. Avaliacoes offline/preproduzidas nao demonstram ganho
real; o proximo consumer deve executar baseline/candidato em tarefas reais.
Documentacao do mapa e da referencia evolutiva foi sincronizada sem mudar
status de capabilities ou fila. `MB-218` continua unico `ready`; nao iniciado.
Nenhum runtime, login, permissao ou superficie deferred foi promovido nesta
rodada. A implementacao paralela permanece proposta, nao trabalho executado.

Validacao documental: `git diff --check`, mojibake/BOM e document guardrails
passaram. Gate standard completo passou via `.venv/Scripts/python.exe` no
Windows (o alias global `python` nao estava executavel). Os skips desta
plataforma nao constituem nova prova fisica Linux; nao houve gate release ou
inferencia autenticada nesta rodada de planejamento.

## Atualizacao 2026-08-30 - MB-217

`MB-217` fechou a consistencia entre efeito fisico e lifecycle canonico de
artefatos. Planos apply/rollback, checkpoints hash-chained, attestations,
versoes imutaveis, status, lineage CAS, commit receipts e outbox agora formam
estado normalizado em Memory; o JSON legado continua somente como projecao e
nao pode promover artefato `logical_only` ou `unverified_legacy`.

Orchestrator coordena reserva, dispatch, execucao/recovery `MB-216`, commit
canonico, publicacao idempotente e completion. Governance exige lookup integral
do mutation/rollback receipt persistido. Operational reabre journal e recurso
sob o mesmo resource lock, observa o estado atual e emite uma lease efemera,
one-shot e same-thread; Memory combina seu consumo com a prova de Governance.
Restart invalida a lease e exige uma observacao fresca, impedindo que uma
attestation self-sealed vire autoridade.

Falha fisica nunca cria versao nem outbox. Se o efeito apply ocorreu antes do
commit canonico, uma saga de `precanonical_compensation` com autoridade propria
restaura o head anterior ou a ausencia fisica, fecha o apply como `compensated`
e nao avanca a lineage. Rollback canonico existe somente depois de replace
concluido e restaura o predecessor superseded exato. Uma nova saga para o mesmo
recurso/lineage espera a anterior chegar a `completed`, incluindo a entrega do
outbox; `reconciliation_required` e terminal e exige nova operacao manualmente
governada.

SQLite cobre apply/restart, compensacao create/replace, replace mais rollback
canonico, CAS/concorrencia, tamper, overlay e ordering de outbox. A implementacao
PostgreSQL usa locks transacionais/advisory e possui matriz controlada
equivalente para register, compensacao, replace, rollback, reload, CAS e
triggers append-only; os dois testes focados passaram contra PostgreSQL 17
local. O E2E real Linux atravessa Governance, Operational, Memory, Orchestrator
e Observability; Windows preserva o fail-closed do backend `MB-216` antes de
journal ou efeito.

Pausa bloqueia novas reservas e dispatches, mas nao abandona recovery de uma
saga ja despachada. O runbook
`docs/operations/physical-canonical-artifact-sagas.md` registra recovery,
outbox, compensacao, rollback, intervencao manual, TCB e redaction.

Estado anterior: MB218 estava pronto e aguardava solicitacao. Na rodada atual,
esta `in_progress`, sem fechamento Linux. `MB-219`, `SFC-005` e demais superficies permanecem bloqueados ou
deferred.

## Atualizacao 2026-08-30 - MB-216

`MB-216` fechou a escrita e o rollback fisicos governados para texto local. O
preflight prepare-only agora pode originar um request de execucao atestado, mas
o efeito exige registry execution ativo, intent novo, confirmacao humana,
grant single-use, reservation duravel e joint claim atomico. Rollback possui
registry, request, intent, confirmacao, grant, claim e receipt distintos; nunca
reutiliza autoridade de apply.

Operational ganhou uma ponte estrutural para Governance que compara purpose,
operacao, recurso, sujeito, preflight, root, hashes, versoes, grant, intent,
confirmacao, reservation e mutation receipt antes de projetar autoridade para
o executor. Verificacao ativa acontece antes de lock ou state write, e o claim
e reverificado imediatamente antes do syscall de efeito. Callers nao controlam
o horario: Governance e transaction engine usam a mesma fonte confiavel,
timezone-aware, monotona e consultada novamente em cada transicao critica.

O backend Linux prende roots, parents, state directory e target por dir-fds,
nome, device e inode. Create usa `renameat2(RENAME_NOREPLACE)` e replace usa
rename atomico no mesmo device. Stage, backup, journal SQLite WAL hash-chained,
directory fsync e receipts content-free permitem recovery explicita depois de
claim, inclusive apos TTL/registry drift, sem criar nova autoridade. Windows
falha fechado no construtor antes de criar journal.

O corpus Linux passou para create/replace/rollback, retry, concorrencia,
colisao multi-root, path/identity races, disk-full, clock skew/regressao,
versao incompatível, journal/backup tamper e tres hard crashes reais em
subprocesso seguidos por engine nova. O E2E real atravessa Governance,
confirmacao, bridge, mutacao, mutation receipt persistido, autorizacao de
rollback e restauracao byte a byte. O corpus Windows confirma o fail-closed e
os gates standard/release fecham a rodada.

O runbook `docs/operations/local-text-transaction-execution.md` registra UID
dedicado, ownership, TCB, filesystems admitidos, ponto irrevogavel, recovery,
power-loss como limite de evidencia e pausa segura. Bind mounts no mesmo device
continuam parte do limite operacional e sao contidos adicionalmente por rewalk
e identidade do servico.

`ACT-005` passa a `implemented_baseline`. Naquele fechamento, a fila WIP 1
avancou para `MB-217`, que deveria ligar receipts fisicos ao lifecycle canonico
de artefatos por saga recuperavel. Esse estado historico foi sucedido pelo
fechamento acima.

## Atualizacao 2026-08-29 - MB-215

`MB-215` fechou o preflight local de `create_text` e `replace_text` sem qualquer
mutacao. Contratos frozen ligam grant, action, intent, descriptor, registry,
expiracao real da autorizacao, root CAS, policy/backend e hashes do estado
before/desired. O SHA-256 UTF-8 desejado e o root CAS precisam coincidir,
respectivamente, com `content_digest` e `precondition_digest` do intent
persistido. O diff deterministico e explicitamente sensivel e efemero; o
resultado, fingerprints content-free e plano de rollback nao concedem
execucao, dispatch, promocao ou mutacao.

Operational habilita roots somente por configuracao opt-in e injeta uma porta
read-only da Governanca. O adapter valida o envelope e o instante UTC e reabre
o grant real antes do primeiro I/O; unknown, forged, mismatch, expiry, claim,
remocao/drift ou erro bloqueiam sem consumir evidencia. Confirmacao pendente
permite apenas essa inspecao. Nenhum caminho cria `OperationDispatch`, claim,
diretorio, temp, backup, journal, artefato ou arquivo.

No Windows, roots, parents e target sao presos por handles, attributes, File ID,
link count e final-path containment antes de `ReadFile`; no POSIX, a caminhada
usa `dir_fd/openat`, `O_NOFOLLOW` e `O_NONBLOCK`. O corpus cobre absolute, UNC,
device, ADS, traversal, reserved names, reparse/symlink/junction/hardlink/FIFO,
swaps, limites e encoding. Testes integrados mantem o ledger e a arvore
inalterados; auditoria adversarial, Ruff, format, diff check, runbook e gate
padrao fecharam o slice.

`ACT-005` passa a `partial_runtime`. `MB-216` e agora o unico item tecnico
`ready`: ele deve criar uma nova autorizacao de execucao ligada ao preflight,
revalidar handles no instante do efeito e implementar journal, backup, replace
atomico e rollback fisico. `MB-217` a `MB-219`, `SFC-005` e demais superficies
deferred continuam bloqueados.

## Atualizacao 2026-08-29 - MB-214

`MB-214` fechou o baseline de permissoes por adapter. Contratos frozen agora
definem request tipado, descriptor prepare-only, snapshot de registry, grant
expiravel e claim single-use. O grant fica preso ao sujeito/operador,
recurso/alvo, `adapter://id`, versao do handler, operacao, scope, intent,
fingerprints de registry/descriptor e versao da policy. Texto, `tool_class`,
receipt ou confirmacao isolados nao inferem nem ampliam autoridade.

Governance persiste epochs, descriptors, intents, grants e claims no mesmo
`governance.db` append-only, com payload canonico/SHA-256, colunas revalidadas,
triggers, WAL e `BEGIN IMMEDIATE`. Emissao exige CAS do registry/descriptor e
retry exato deterministico; claim reabre o descriptor ativo, bloqueia
remocao/drift/expiry/replay e, quando a confirmacao e exigida, consome receipt e
grant na mesma transacao. Oito concorrentes produzem uma unica claim e uma
falha posterior ao receipt reverte os dois registros.

Planning somente seleciona a capability externa para
`AdapterActionRequestContract` tipado. Native e LangGraph usam o mesmo resolver,
recomputam autonomia e emitem intent/grant; modo explicitamente mais estrito
adiciona challenge sobre o mesmo intent. Nenhum caminho constroi
`OperationDispatch`, chama Operational ou cria diretorio/arquivo. O runbook
`docs/operations/adapter-registry-and-exact-grants.md` registra operacao e
rollback por novo snapshot sem descriptor, preservando o historico.

`GOV-005` passa a `implemented_baseline`. `MB-215` e agora o unico item tecnico
`ready`: preflight local com roots configurados, paths relativos canonicos,
limites, hashes, diff e plano de rollback, ainda sem escrita. `MB-216` a
`MB-219` seguem bloqueados; `SFC-005` e superficies deferred continuam fora.

## Atualizacao 2026-08-29 - MB-213

`MB-213` fechou autonomia fail-closed por acao. Um contrato compartilhado total
agora cruza nivel solicitado/maximo/efetivo, action kind, capability
selecionada/maxima, listas allowed/blocked, modo de confirmacao e erros de
validacao. Campo ausente, desconhecido, contraditorio ou capability abaixo da
acao produz `block` e zero efeito; `assist_only` nunca executa e receipt/claim
nunca amplia autoridade.

Governance aplica a decisao antes da preparacao, os caminhos nativo e LangGraph
usam o mesmo predicate, external sem adapter bloqueia antes de challenge/claim
e Operational exige `allow` mais `side_effect_allowed` imediatamente antes do
writer. O Planejamento deixou de confundir review automatico da Governanca com
evidencia humana, tornando `bounded_core_action` funcional sem reduzir a
confirmacao minima de `confirm_before_action`, `supervised_external_action` ou
de um pedido explicitamente mais estrito.

Matrizes unitarias e E2E, regressao direta do writer e auditoria adversarial
fecharam bypasses de capability insuficiente e modo ausente. O runbook
`docs/operations/fail-closed-autonomy-actions.md` registra a matriz e o rollback.
`MB-214` e agora o unico item tecnico `ready`: registry allowlisted e grants
exatos, expiraveis e single-use por adapter/versao/operacao/recurso/sujeito,
ainda sem nova mutacao fisica. `MB-215` a `MB-219` permanecem bloqueados; API e
superficies deferred continuam fora.

## Atualizacao 2026-08-29 - MB-212

`MB-212` fechou confirmacao verificavel de acoes que declaram exigencia humana.
Intent, dispatch preparado, challenge, receipt, claim e presentation formam uma
cadeia SQLite append-only, expiravel, rederivada por fingerprint e consumivel
uma unica vez. O orquestrador bloqueia antes do dispatch quando falta evidencia;
o executor reverifica a claim imediatamente antes do efeito. O writer legado
rejeita destino fornecido pelo caller e usa somente o root configurado.

A nova request e um envelope de apresentacao, nao uma segunda acao candidata:
receipt e `origin_request_id` original sao obrigatorios, o planejamento novo e
descartado e apenas o dispatch persistido pode ser reclamado. Sessao, missao,
operador, TTL, fingerprint, handler e versao de policy sao revalidados; isso
evita depender de replanejamento que pode variar por memoria/continuidade.

Testes de contratos, persistencia, concorrencia/restart, Operational, caminhos
nativo/LangGraph e console provam: zero efeito antes da confirmacao, uma unica
execucao do dispatch preparado exato, replay bloqueado e um unico artefato mesmo
entre reinicios. Ruff, diff check, guardrails documentais, readiness e gate
padrao fecham a rodada. A identidade do operador ainda e uma atestacao local,
nao autenticacao criptografica; preflight fisico, TOCTOU, escrita transacional e
rollback pertencem a `MB-215`/`MB-216`.

`MB-213` e agora o unico item tecnico `ready`: ele deve tornar action kind,
allowed/blocked actions, capability maxima e modos de confirmacao estritamente
fail-closed nos quatro niveis, garantindo que `assist_only` nunca execute.
`MB-214` a `MB-219` seguem bloqueados em WIP 1, e nenhuma API ou superficie
deferred foi aberta.

## Atualizacao 2026-08-29 - MB-211

`MB-211` repriorizou o pos-`MB-210` e abriu Governed Action Foundation em
`MB-212` a `MB-219`, sob WIP 1. A auditoria confirmou que a escada limitava
capability por rank, mas a confirmacao humana ainda era textual, nao existia
grant exato por adapter/operacao/recurso e o writer legado aceitava destino
fornecido pelo caller. O primeiro recorte foi `MB-212`; esse estado de abertura
foi sucedido pelo fechamento registrado na atualizacao acima.

Depois seguem autonomia fail-closed, grants por adapter, preflight sem efeito,
write/rollback transacional, reconciliacao com artifact lifecycle, console e
prova adversarial. `SFC-005`, voz/realtime, UI rica, browser/computer use,
scheduler e integracoes externas permanecem fora da fila.

## Atualizacao 2026-08-29

`MB-210` fechou a fila de aprendizado do Core e absorcao tecnologica com uma
matriz rastreavel de `MB-202` a `MB-209`, runbook operacional e teste sintetico
fail-closed. Document guardrails, testes focados, readiness dashboard e o gate
padrao passaram com `queue_exhausted`, `next_ready_item=null`, zero
drift/blockers e todas as autoridades de execucao, release, promocao, mutacao,
adapter e API falsas.

A decisao de fase sequencia Governed Action Foundation em `GOV-007` ->
`GOV-005` -> `ACT-005`, antes de `SFC-005`. Essa sequencia nao abre poder nem
item tecnico por inercia: a proxima fila WIP-1 exige repriorizacao separada.
Voz/realtime, UI rica, browser/computer use, scheduler, integracoes externas,
`SO-001`, `TA-004`, `TA-006`, `DV` e `RH` permanecem deferred.

O estado abaixo de `MB-209` permanece historico e foi sucedido por este
fechamento.

## Atualizacao 2026-08-12

`MB-209` implementou packs sandbox de experimento tecnologico. Cada pack nasce
somente de um intake `MB-208` exato, elegivel e licenciado, traduz um padrao
absorvivel para consumidor JARVIS soberano e liga controle offline
deterministico a observacoes baseline/candidate pareadas e preproduzidas.
Metricas, checks, deltas, blockers e readiness sao derivados; falha de outcome,
contrato, isolamento, evidencia, cronologia ou binding bloqueia o run inteiro.

Evolution persiste pack, claim atomico e run em cadeia append-only reverificada.
Manifestos locais exigem SHA-256 destacado e o console separa mutacoes
text-only de leituras text/JSON. O fluxo nao faz rede, instala dependencia,
importa/executa candidato, chama Core, cria proposal generica, ativa runtime,
promove ou muda prioridade. Auditorias adversariais e o gate padrao passaram;
somente `MB-210` esta `ready` para fechar evidencia/readiness e decidir a fase.

O estado abaixo de `MB-208` permanece historico e foi sucedido por este
fechamento.

`MB-208` implementou o intake governado do radar tecnologico. Um manifesto JSON
local estrito e versionado liga origem HTTPS canonica, ref imutavel, SHA-256,
licenca, data, claims, riscos, classe de absorcao, gaps, lineage e fingerprint
da revisao humana. O Knowledge faz assessment read-only e o Evolution persiste
uma cadeia SQLite append-only, deduplicada e reverificada sob restart/tamper.

O console registra e consulta somente referencias atestadas como externas e
nao confiaveis. Duplicate/colisao, segredo, fonte invalida, review divergente e
lineage incoerente falham antes de ganhar efeito. O slice nao faz rede, fetch,
ingestao, proposta evolutiva, instalacao, execucao, ativacao, promocao, mutacao
do Core ou prioridade. `KNW-006` passa a `implemented_baseline`; somente
`MB-209` esta `ready`, para traduzir referencias selecionadas em experimentos
sandbox isolados.

O estado abaixo de `MB-207` permanece historico e foi sucedido pelo fechamento
de `MB-208`.

`MB-207` fechou a ponte manual entre eval de variante e runtime. Evolution Lab
congela proposal/review, definitions baseline/candidate, eval, checklist, gate,
testes, rollback e autorizacao humana em um bundle append-only; Governance e
Memory exigem verificacao independente desse bundle antes de registrar cada
revisao por CAS. O console expoe leitura, ativacao e rollback humanos.

Runtime nativo e LangGraph usam somente a cadeia verificada: a definicao
promovida atravessa planning/synthesis/eventos, e rollback explicito restaura o
baseline sem editar registry ou candidate. Store indisponivel, tamper, scope ou
lineage invalidos fazem fallback versionado com motivo auditavel. `FlowAudit`
rebaixa proveniencia/authority divergente. Lifecycle nao autoriza execucao,
dispatch, registry write, promocao/rollback automaticos ou mutacao. `EVL-008`
agora e `implemented_baseline`; somente `MB-208` esta `ready`.

O estado abaixo de `MB-206` permanece historico e foi sucedido por este
fechamento.

`MB-206` implementou avaliacao controlada de variantes de workflow. Um case
pack versionado liga baseline e candidate a duas observacoes sandbox
preproduzidas sob o mesmo input fingerprint, fixed clock, seed e snapshots de
workflow policy, governanca e memoria. O evaluator deriva success, contract
adherence, rework, checkpoint coverage e memory causality; checks, deltas e
conclusao sao recomputados no `evolution-lab` e no consumidor de
observabilidade, sem aceitar metricas prontas do caller.

Pack, claim atomico e run ficam imutaveis e append-only no store SQLite, com
fingerprints canonicos, protecao contra colisao/tamper e leitura reverificada.
Drift de input/control, policy, memoria, definition, checkpoint, relogio ou
authority falha fechado. O runner nao executa Core nem tool dispatch, e
`offline_only`, `sandbox_only`, review humana obrigatoria e todas as flags de
release/promocao/mutacao permanecem seguras. `EVL-008` continua
`partial_runtime` naquele recorte; esse estado foi sucedido por `MB-207`.

`MB-205` implementou atribuicao auditavel entre decisao, memoria e outcome.
Antes de qualquer outro side effect, os caminhos nativo e LangGraph fazem claim
atomico append-only de `request_id -> session_id`; replay sequencial,
concorrente ou cross-session falha fechado. Depois do outcome, persistem um
`DecisionOutcomeAttributionRecordContract` imutavel que liga policy de
workflow, decisao governada de memoria e guidance participante a uma experience
canonica. O classificador distingue `correlation_only`, `declared_causality` e
`insufficient_evidence`; limitacao de classificacao elimina refs causais
declaradas, e nenhuma classe prova efeito contrafactual ou ganho.

SQLite/PostgreSQL usam identidade unica por record/request, payload canonico e
SHA-256. O append exige claim com a mesma session e experience ja persistida:
`experience_id`, `outcome_ref`, mission, workflow, route, status e timestamp
precisam coincidir. Outcome operacional `failed` permanece `failed`; falha ao
gravar a attribution produz `decision_outcome_attribution_failed` sem repetir a
operacao. Identidade e outcome da experience nao podem ser reescritos, embora
feedback via Core possa enriquecer `user_feedback`, evidence/signal refs e a
reflexao de forma bounded.

`decision_outcome_attribution_recorded` carrega `asdict(record)` integral e o
relatorio valida sua paridade campo a campo. `FlowAudit` apenas projeta o evento;
relatorio, tool, CLI e consumidor longitudinal exigem o record canonico e ligam
feedback por experience/mission exatos. Ausencia simples de feedback resulta em
`not_available`, nao em limitacao; evento malformado, orfao, divergente ou
conflitante permanece visivel como limitacao. O marcador
`gain-claim-status:not_established_without_comparator` nunca produz
`sustained_gain`, e execucao, dispatch, promocao e mutacao continuam falsas.

Traces antigos nao recebem backfill heuristico. `COG-007` passa a
`implemented_baseline`, e somente `MB-206` esta `ready` para comparar variantes
versionadas sob as mesmas policies sem autoridade de release.

`MB-204` implementou influencia governada de playbooks procedurais revisados.
Uma nova versao runtime exige review humana `approved` persistida e vinculada
a semver ASCII canonica sem aliases por zeros a esquerda, snapshot exato do
candidato/proposta, checklist
sandbox-to-release pronto e promotion gate satisfeito, ainda pendente de
decisao humana e sem autoridade de promocao. O `evolution-lab`
verifica essa cadeia e o timestamp de release de forma fail-closed. O revisor
precisa ter identidade bounded nao vazia. O `memory-service` exige o
mesmo verificador no store, revogacao e leitura, e o
runtime de console o religa ao banco de evolution apos restart. SQLite e
PostgreSQL inserem a identidade
imutavel `(playbook_id, version)` e revogam uma versao por transicao atomica;
route, workflow e domain sao filtrados antes do limite de recovery.

A policy ordena todos os sinais elegiveis antes de aplicar capacidade, rejeita
identidade duplicada e usa no maximo um playbook revisado. Planning traduz seus
passos apenas em guidance textual read-only. Mesmo quando a request e
executavel, os caminhos completos nativo e LangGraph aplicam o mesmo assessment
de memoria e mantem `operation_dispatch` e `operation_result` ausentes. Trilha
incompleta falha fechada no boundary e vira drift no `FlowAudit`. Synthesis,
`memory_influence_governed`,
`plan_built`, `response_synthesized` e `FlowAudit` preservam a mesma versao,
review, aplicacao/non-use e as flags de nenhuma execucao/nenhum tool dispatch.
A bateria unitaria e E2E cobre semver/re-review, checklist/gate, verificacao
persistida, stores, escopo antes do limite, revogacao, mismatch, ranking,
capacidade, telemetria e ausencia de dispatch. Esse estado foi sucedido pelo
fechamento de `MB-205`; nenhuma superficie, autonomia ou capability deferred
foi aberta.

## Atualizacao 2026-07-18

`MB-203` implementou causalidade de memoria semantica baseada em evidencia.
Estado canonico de missao agora gera candidatos read-only com anchor, evidence
refs, `observed_at`, freshness calculada, relevancia e escopo. A politica
soberana recalcula freshness, resolve conflito por prioridade/relevancia e
registra use/non-use; stale, ausencia de candidato, mismatch e claims de
escrita/promocao/mutacao falham fechados. Planning, synthesis e eventos
preservam a mesma decisao auditavel. Somente `MB-204` esta `ready`, para
consumir playbooks procedurais humanos, versionados e bounded sem execucao
autonoma. Esse estado foi sucedido pelo fechamento de `MB-204`.

`MB-202` implementou policy declarativa versionada para todos os workflows
ativos. `WorkflowPolicyDecisionContract` preserva ref, versao, fingerprint,
efeitos e non-use do planning ate synthesis/dispatch e eventos nativos ou
LangGraph. Mismatch rota/perfil nao aplica guidance; o default bounded e
explicito e nenhuma policy ganha autoridade de execucao, promocao ou mutacao.
Esse estado foi sucedido pelo fechamento de `MB-203`.
Adapters, API, voz, UI rica, scheduler, auto-trust e autopromocao continuam
fora.

`MB-201` repriorizou a fase pos-Daily Operator Loop e abriu a fila `MB-202` a
`MB-210`. Esse estado foi sucedido pelo fechamento de `MB-202`.

`MB-200` fechou o Daily Operator Loop. O novo runbook conecta preflight,
workspace, missao, retomada, work items, artefatos, feedback, experiencia,
reflexao, revisao humana, outcomes e readiness sem criar nova autoridade. O
closure registra fila `queue_exhausted`, limites conhecidos e decisao de
aprofundar politica de workflow e causalidade de memoria antes de adapters,
API ou superficies ricas. Esse estado foi sucedido pela repriorizacao de
`MB-201`.

`MB-199` implementou referencia e completion deterministicas derivadas do
registry e do parser validado. `command-reference` e `completion` sao
standalone; o gerador versiona Markdown e scripts PowerShell/Bash/Zsh, e testes
comparam os quatro artefatos byte a byte. Tokens de shell fora da gramatica
permitida falham fechados, `--format` antes/depois do comando e preservado e
goldens fixos protegem daily workspace, operator outcomes e envelope JSON sem
ids/timestamps instaveis. Nenhum comando gera autoridade ou constroi o Core.
Esse estado foi sucedido pelo fechamento de `MB-200`.

`MB-198` implementou outcomes diarios de utilidade do operador por periodo e
por missao. O novo `operator-outcomes` e standalone/read-only e correlaciona
work items, artefatos, resume, stale loops e feedback a partir de eventos e
snapshots canonicos. Completion, rework, feedback coverage e latencia entre
resume e proxima transicao observada ficam indisponiveis quando falta
denominador/timestamp/evidencia; nenhum valor e convertido em ganho ou tempo
economizado. O tool persistivel e o runbook registram fontes, formulas e
limites. Testes preservam os stores e cobrem text/JSON. Esse estado foi
sucedido pelo fechamento de `MB-199`.

`MB-197` implementou a retomada governada de open loops entre sessoes.
`open-loops` deriva registry read-only com refs deterministicas, freshness,
blockers, evidencia e work item executavel; `resume-loop` exige selecao
explicita e passa por Core, governance, planning, memoria canonica e sintese.
Estado concorrente, stale, conflito de identidade, dependencia bloqueada e
repeticao falham fechados. O resume apenas registra checkpoint e next action:
nao executa ferramenta/work item e nao cria scheduler. Testes unitarios e E2E
em tres sessoes cobrem persistencia, corrida, conflitos, eventos e ausencia de
dispatch. Esse estado foi sucedido pelo fechamento de `MB-198`.

`MB-196` tornou versoes de artefato estado canonico persistente. Cada versao
governada registra owner mission, objective, source work item, raiz de linhagem,
supersede/replacement, rollback e timestamps; `replace` cria a proxima versao
sequencial e `rollback` reativa a anterior sem tocar o arquivo externo. O
registry operacional e `artifacts` sao read-only, preservam refs legadas sem
promocao silenciosa e persistem em SQLite/PostgreSQL. Testes locais e E2E em
tres sessoes cobrem register, replace, rollback, imutabilidade e ausencia de
mutacao de arquivo. Esse estado foi sucedido pelo fechamento de `MB-197`.

`MB-195` tornou work items governados objetos canonicos estruturados. Prioridade
`p0..p3`, dependencias, blockers e blocking state persistem em
SQLite/PostgreSQL; governanca rejeita referencias invalidas, transicoes
incompativeis, dependencias desconhecidas e ciclos. `work-items` e
`daily-workspace` expoem ordem topologica, itens executaveis e bloqueados em
modo read-only, sempre com execucao e scheduler autonomos falsos. Testes locais
e E2E cobrem persistencia cross-session, ciclo, completion de dependencia e
compatibilidade dos refs legados. Esse estado foi sucedido pelo fechamento de
`MB-196`.

`MB-194` implementou `daily-workspace` como snapshot local multi-missao,
standalone e read-only. Novos contratos compartilhados representam cada missao
e o agregado; `memory-service` lista estados canonicos abertos por `updated_at`
em SQLite/PostgreSQL, e `operational-service` deriva freshness, contagens,
revisoes e proxima decisao sem novo storage. O comando text/JSON usa por padrao
o store do Core do console, exclui missoes completed/canceled e nao infere
prioridade, constroi Core, escreve, retoma ou agenda. Testes locais/E2E cobrem
duas sessoes reais e imutabilidade dos stores. Esse estado foi sucedido pelo
fechamento de `MB-195`.

`MB-193` implementou `jarvis-console doctor` como preflight local standalone e
read-only. O comando text/JSON verifica Python, imports, runtime dir, stores
SQLite via `mode=ro`, sincronizacao backlog/mapa/docs, governanca e descoberta
do engineering gate. Runtime ou stores ausentes sao warnings com status
`degraded` e exit `0`; estado presente invalido ou fronteira obrigatoria falha
resulta em `failed` e exit `1`. O doctor nao constroi Core, cria stores, executa
gate ou repara estado. Esse estado foi sucedido pelo fechamento de `MB-194`.

`MB-192` implementou o contrato runtime/output do CLI. `--format text|json`
funciona antes ou depois do subcomando; somente comandos read/report declarados
aceitam JSON `jarvis-console/v1`. Sucesso usa stdout, falha/parser usa stderr e
exit codes sao `0/1/2/3`. Segredos, bearer tokens, URL autenticada e caminhos
locais sao redigidos. JSON para comando mutavel falha antes de construir Core
ou chamar handler. Esse estado foi sucedido pelo fechamento de `MB-193`.

`MB-191` implementou o typed CLI command registry. Os 24 comandos daquele baseline
declaram id, help, handler, categoria, execution mode (`core`/`standalone`) e
output mode; parser e registry falham fechados em drift. `main()` nao possui
mais a cadeia de branches por comando e constroi o Core somente para comandos
que o exigem. Handlers, governanca, memoria canonica e outputs existentes foram
preservados. Esse estado foi sucedido pelo fechamento de `MB-192`.

`MB-190` repriorizou o pos-`MB-189` para o Daily Operator Loop com fundacao CLI
antes de novos comandos. A fila `MB-191` a `MB-200` comeca por registry tipado,
runtime/output e doctor; depois fecha workspace diario, dependencias de work
items, linhagem de artefatos, resume governado, metricas e readiness. A decisao
deriva do mapa mestre e de `cli-reference-analysis.md`; TUI, voz,
browser/computer use, scheduler e integracoes permanecem fora de escopo.
Esse estado foi sucedido pelo fechamento de `MB-191`.

`MB-189` fechou o slice governado de evolucao de skills/workflows aberto em
`MB-175`. O dashboard de readiness agora incorpora status, regressions,
evidence ref e safety do relatorio longitudinal: regressao valida permanece
warning auditavel, enquanto JSON invalido ou claim de promocao/Core mutation
bloqueia readiness. O documento
`docs/implementation/skill-workflow-evolution-readiness-closure-mb189.md`
consolida `MB-176` a `MB-189`. Esse estado foi sucedido pela repriorizacao de
`MB-190`.

`MB-188` foi concluido como baseline de metricas longitudinais de aprendizado.
Os contratos `LearningVersionTargetContract`,
`LearningOutcomeObservationContract`, `LongitudinalVersionMetricsContract` e
`LongitudinalLearningReportContract` separam alvo versionado, observacao e
comparacao. O `observability-service` mede sucesso, retrabalho, feedback,
regressao e rollback; `tools/longitudinal_learning_report.py` correlaciona
auditorias, reviewed guidance e propostas/evals, e o console expoe
`learning-report`. Eval offline nunca vale como runtime, versao inativa nao
pode alegar impacto e nenhuma metrica autoriza promocao ou mutacao. Esse estado
foi sucedido pelo fechamento de `MB-189`.

## Atualizacao 2026-07-16

`MB-187` foi concluido como fila humana governada de lifecycle de memoria. Os
contratos `MemoryLifecycle*` representam candidatos de `consolidate`, `archive`
e `expire`, assessment e decisao humana. O `memory-service` deriva candidatos
de telemetria canonica e reviewed guidance expirado, persiste somente a decisao
em SQLite/PostgreSQL e nunca executa manutencao; `governance-service` exige
evidencia e rollback para approve/rollback e bloqueia autoridade automatica. O
console expoe `memory-review-queue` e `memory-review`. E2E comprova o fluxo de
missao ate revisao e que corpus, guidance e missao permanecem intactos mesmo
apos approve/rollback. Esse estado foi sucedido pelo fechamento de `MB-188`.

`MB-186` foi concluido como hardening da politica causal de memoria. Os novos
contratos `MemoryInfluence*` normalizam sinais semanticos, procedurais,
reflection e reviewed learning por escopo, evidencia, lifecycle/review e grupo
de conflito. A ordem fixa e `reviewed_learning > procedural > semantic >
reflection`; conflito estruturado preserva o sinal superior e registra non-use
do inferior. Planning aplica somente refs selecionadas, synthesis mostra uso e
non-use, governance valida a trilha e o evento `memory_influence_governed` a
torna auditavel. Nao ha novo storage, escrita automatica ou promocao. Esse
estado foi sucedido pelo fechamento de `MB-187`.

`MB-185` foi concluido como evidencia bounded de adaptacao de routing. Os
contratos `RoutingAdaptation*` comparam rota, workflow e especialista esperados
e observados, outcome e causalidade de memoria a partir dos evals de dominio.
O `observability-service` exige recorrencia minima, rejeita rotas observadas,
outcomes, memoria ou especialistas conflitantes e nunca escreve no registry.
Somente evidencia coerente vira candidata `needs_review`; o `evolution-lab` a
persiste como proposta `routing_adaptation_candidate` sandbox-only na fila
humana, com testes e rollback. E2E comprova registry ativo imutavel e todas as
autoridades automaticas falsas. Esse estado foi sucedido pelo fechamento de
`MB-186`.

`MB-184` foi concluido como integracao da candidata de workflow ao promotion
gate e rollback manual. A versao candidata recebe proposta e review proprios,
separados da revisao do pattern. `WorkflowRollbackPlanContract` registra
baseline, candidata, triggers, procedimento, testes, evidencia e operador com
`execution_mode=manual_only`. O checklist exige identidade/versao coerentes,
eval MB-183 aprovado, rollback verificado, engineering gate e release gate. O
E2E comprova que a cadeia completa termina em
`release_gate_passed_pending_human_decision`; regressao ou rollback ausente
bloqueiam. Candidata permanece inativa, registry ativo inalterado e
`promotion_authorized=false`. Esse estado foi sucedido pelo fechamento de
`MB-185`.

`MB-183` foi concluido como eval offline equivalente de workflow baseline vs
candidata. Os contratos `WorkflowVariantEval*` registram casos, checks,
metricas, deltas, melhorias, regressoes e run agregada. O `evolution-lab`
valida as definicoes versionadas e as dimensoes `success_score`,
`contract_adherence`, `rework_rate`, `checkpoint_coverage` e
`memory_causality`; o `observability-service` agrega a conclusao e
`tools/workflow_variant_eval.py` exige candidata registrada e inativa no
side-registry atual. Qualquer regressao falha a run. Mesmo verde, o resultado e
`manual_gate_only`, com `promotion_authorized=false` e registry ativo
inalterado. Esse estado foi sucedido pelo fechamento de `MB-184`.

`MB-182` foi concluido como builder governado de candidata de workflow.
`WorkflowEvolutionRequestContract` declara delta explicito de passos,
checkpoints, decision points e criterios, alem de evidencia, testes, risco e
rollback; `WorkflowEvolutionBuildResultContract` retorna candidata somente
quando nao ha blockers. O `evolution-lab` persiste a proposta do pattern e
confere a decisao humana contra a ultima revisao gravada antes de construir a
variante. O E2E parte de experiencias/reflexoes reais na memoria, gera pattern,
revisa, constroi e registra somente candidata `candidate_inactive/needs_review`
no side-registry, mantendo o registry ativo inalterado. Review forjado, delta
invalido e claims de autoridade falham fechados. Esse estado foi sucedido pelo
fechamento de `MB-183`.

`MB-181` foi concluido como registry versionado de `workflow_profile` ao lado
do registry ativo soberano. `WorkflowProfileVersionContract` e
`WorkflowProfileVersionRegistryContract` registram semver, fingerprint,
passos, checkpoints, decision points, criterios, evidencias, testes e rollback.
`shared/domain_registry.py` gera baselines deterministicas para todas as rotas
ativas e aceita candidata somente em novo snapshot imutavel, com versao
posterior, definicao distinta, baseline/fingerprint coerentes, risco bounded e
sem claims de escrita ou ativacao. O `evolution-lab` apenas delega essas
operacoes. Testes comprovam idempotencia, colisao/drift contidos e payload do
registry ativo inalterado. Esse estado foi sucedido pelo fechamento de
`MB-182`.

`MB-180` foi concluido como superficie read-only da evolucao de skills. Os
novos `SkillEvolutionOperatorItemContract` e
`SkillEvolutionOperatorViewContract` correlacionam pattern evidence,
candidata inativa, proposta, review humano e sandbox no
`observability-service`; `jarvis-console skill-evolution` mostra origem,
recorrencia, escopo, risco, versao, tools, evidencias, testes, rollback,
blockers e proxima acao humana com filtros bounded e sanitizacao. O E2E
comprova a cadeia persistida e que a consulta nao altera candidata nem
propostas. Ativacao runtime, autorizacao de promocao, autopromocao e mutacao do
Core permanecem falsas. Esse estado foi sucedido pelo fechamento de `MB-181`.

`MB-179` foi concluido como cadeia governada de review e sandbox para skill
candidata. `create_proposal_from_skill_candidate` persiste identidade, versao,
escopo, risco, evidencias, testes e rollback sem ativar runtime; review humano
carrega skill/version; `SkillSandboxEvalContract` deriva pass/fail de checks e
mescla o resultado sobre a proposta mais recente sem perder o historico de
review. O checklist exige o gate intrinseco `skill_sandbox_eval` e bloqueia
ausencia, falha ou mismatch. Mesmo a cadeia totalmente verde termina em
`release_gate_passed_pending_human_decision`, com `promotion_authorized=false`
e candidata inativa. Esse estado foi sucedido pelo fechamento de `MB-180`.

`MB-178` foi concluido como Skill Miner bounded. Os novos
`SkillMiningRequestContract` e `SkillMiningResultContract` separam spec
explicita, eligibility e candidata. O `evolution-lab` exige pattern elegivel,
threshold de ocorrencias/outcomes, experiencias e reflexoes distintas,
confidence bounded, evidencia, ausencia de conflitos, interface completa,
tools explicitas e risco no maximo moderado. Qualquer insuficiencia retorna
`blocked` com `candidate=None`; sucesso produz somente candidata
`candidate_inactive/needs_review/inactive`, com identidade deterministica e
registro idempotente. Esse estado foi sucedido pelo fechamento de `MB-179`.

`MB-177` foi concluido como registry canonico de skills candidatas. O novo
`SkillCandidateContract` formaliza identidade logica, semver, workflow,
dominio, especialista subordinado, inputs, outputs, instrucoes bounded, tools,
risco, evidencias, pattern refs, failure modes, testes e rollback. O
`memory-service` persiste o registry em SQLite/PostgreSQL com unicidade
`(skill_id, version)`: retry identico e idempotente, mas mutacao ou colisao de
versao e rejeitada. Toda entrada permanece `candidate_inactive`,
`needs_review`, `inactive`, sandbox-required e sem ativacao, promocao ou Core
mutation automaticas. Esse estado foi sucedido pelo fechamento de `MB-178`.

`MB-176` foi concluido como baseline bounded de pattern evidence. Os novos
`RecurringPatternEvidenceContract` e `RecurringPatternReportContract` agregam
experiencias, reflexoes e feedbacks por workflow, rota e dominio, exigem duas
ocorrencias distintas e expoem outcomes, evidence refs, sinais recorrentes,
confidence, conflitos e blockers. Memoria e observabilidade usam o mesmo
agregador deterministico read-only; amostra insuficiente ou outcomes mistos nao
viram evidencia elegivel. Criacao de skill, promocao automatica e mutacao do
Core permanecem explicitamente falsas. Esse estado foi sucedido pelo
fechamento de `MB-177`.

`MB-175` foi concluido como repriorizacao explicita pos-`MB-174`. A fila
`MB-176` a `MB-189` cobre pattern evidence, skill registry e miner,
review/sandbox, workflow evolution, routing, politica de memoria e metricas
longitudinais. `MB-176` foi sucedido pelo baseline descrito acima; toda
skill/workflow continua nascendo inativa, revisavel e sem promocao automatica
ou mutacao do Core.

`MB-174` foi concluido: `CapabilityReadinessContract` e
`RegressionReadinessReportContract` agora consolidam maturidade por capacidade,
gate/testes, guardrails documentais, backlog e status drift em leitura
read-only. `tools/readiness_dashboard.py` pode atualizar o gate somente por
flag explicita e salva evidencia historica em `.jarvis_runtime/readiness/`; o
console expoe a mesma leitura por `readiness-dashboard`. Capacidades deferred
nao viram falsos blockers e nenhum status autoriza release autonomo. A fila
`MB-161` a `MB-174` esta fechada. Esse estado foi sucedido por `MB-175` e pelo
fechamento de `MB-176` a `MB-185`; `MB-186` e agora o unico item tecnico
`ready`.

`MB-173` foi concluido: `KnowledgeSourceEvidenceContract` e
`KnowledgeEvidenceGovernanceContract` agora carregam proveniencia, freshness,
conflito, incerteza e modo governado de uso desde o `knowledge-service` ate a
sintese e os eventos. O corpus v1 foi identificado como `curated_internal`, com
janela de revisao explicita; corpus sem metadata permanece `missing/unknown` e
exige revisao, sem alterar a permissao principal da request. A sintese mostra
uma clausula `Conhecimento:` e a trilha completa fica em
`knowledge_retrieved`/`response_synthesized`. Resolucao automatica de conflitos
e ingestao externa continuam fora do baseline. Naquele momento, `MB-174` era o
unico item tecnico `ready`. Esse estado foi sucedido pelo fechamento de
`MB-174`.

`MB-172` foi concluido: contratos compartilhados agora formalizam eval case,
pack versionado, resultado por caso e run agregado. O novo runner offline usa
o Core real e o `observability-service` para validar decisao, rota, dominios,
workflow, especialista, resposta, memoria causal, eventos e trace. O pack
baseline de `analysis` passa abertura e follow-up com `pass_rate=1.0`; o segundo
caso comprova `causal_guidance`. Mesmo verde, o resultado permanece
`candidate_ready_for_human_review`, `manual_review_only` e
`promotion_authorized=false`. Esse estado foi sucedido pelo fechamento de
`MB-173`.

`MB-171` foi concluido: `DomainKnowledgePackContract`,
`DomainOnboardingCandidateContract` e `DomainOnboardingAssessmentContract`
formalizam entrada de novos dominios como candidatura governada. O novo
`shared/domain_onboarding.py` valida dominio canonico, rota unica, knowledge
pack versionado, workflow, testes, eval, rollback e fronteira de especialista;
`knowledge-service` avalia o manifest baseline sem escrever nos registries.
Mesmo um candidato coerente termina apenas em `ready_for_human_review`, com
ativacao, promocao de especialista, autopromocao e mutacao do Core bloqueadas.
Esse estado foi sucedido pelo fechamento de `MB-172`.

`MB-170` foi concluido: `OperatorFeedbackContract`, schema e evento
`operator_feedback_recorded` agora formalizam feedback explicito do operador
apos uma missao. `governance-service` valida experiencia/reflexao, assessment,
rating, refs e limites; `memory-service` anexa o sinal ao par canonico;
`evolution-lab` cria proposta `operator_feedback_improvement` sandbox-only; e
`mission-feedback` expoe o fluxo no console. Toda proposta permanece
`needs_review`, com autopromocao e mutacao do Core bloqueadas. Esse estado foi
sucedido pelo fechamento de `MB-171`.

`MB-166` foi concluido: `SandboxToReleaseChecklistContract`, schema canonico e
`evolution-lab` agora produzem um checklist sandbox-to-release com escopo,
revisao humana, evidencias, testes, rollback, gates obrigatorios e blockers. O
checklist rejeita revisao ligada a outra proposta e preserva
`automatic_promotion_allowed=false` e `core_mutation_allowed=false`.

`ready_for_release_review` significa somente que o checklist esta completo;
promocao continua condicionada a decisao humana e release gate separado.

`MB-167` foi concluido: `PromotionGateDecisionContract`, schema e evento
`promotion_gate_evaluated` agora tornam o checklist verificavel por runtime e
release tooling. O evaluator valida gates intrinsecos pela evidencia real,
aceita apenas gates externos conhecidos, bloqueia qualquer ausencia e produz
status, decisao, blockers, evidencias e conclusao de release observaveis.
Mesmo quando o gate passa, a conclusao e
`release_gate_passed_pending_human_decision`, com
`promotion_authorized=false`.

`MB-168` foi concluido: `operator-dashboard` agora consolida objetivo, proxima
acao, work items, checkpoints, artefatos, experiencia/reflexao, revisoes,
memoria usada, autonomia e promotion gate. A fila read-only
`pending_decisions` ordena revisao evolutiva, blockers de release, confirmacao
de autonomia e checkpoints; `next_operator_decision` aponta a primeira decisao
humana sem executa-la.

`MB-169` foi concluido: `MissionProgressReportContract`, `synthesis-engine`,
orquestrador, observabilidade e o comando `progress-report` agora geram uma
leitura humana compacta de progresso, pendencias, riscos, artefatos, memoria
influente, experiencia/reflexao, estrategia e proxima acao. O relatorio deriva
do estado canonico, emite `mission_progress_report_generated` e preserva
`memory_write_mode=read_only` e `autonomous_execution_allowed=false`.
Esse estado foi sucedido pelos fechamentos de `MB-170` a `MB-174`; a fila
tecnica posterior esta esgotada e aguarda repriorizacao.

## Atualizacao 2026-07-04

`MB-163` foi concluido: `observability-service` agora consolida
`memory_influence_used_refs`, `memory_influence_ignored_refs`,
`memory_influence_reasons` e `memory_influence_evidence_refs` a partir dos
sinais semanticos/procedurais ja existentes. O console
`operator-dashboard` mostra esses campos em modo read-only para o operador
auditar o que influenciou a missao, o que foi ignorado e quais evidencias
sustentam a leitura. Nao houve escrita de memoria, promocao de playbook ou
alteracao de decisao final.

`MB-164` foi concluido: `AutonomyLadderContract`, schema e evento
`autonomy_ladder_declared` agora formalizam requested/max/effective autonomy
level, downgrade por limite, confirmacao humana, acoes permitidas/bloqueadas e
bloqueio explicito de autopromocao/core mutation. O contrato atravessa
`InputContract`, plano, governanca, dispatch e eventos do orquestrador, mas
ainda nao aplica enforcement amplo.

`MB-165` foi concluido: governanca agora bloqueia claims proibidos de autonomia
e defere capability acima de `max_autonomy_capability_mode`; `operational-service`
falha dispatch acima do limite sem gerar artefato; observabilidade e
`operator-dashboard` mostram nivel efetivo, status do ladder, limite aplicado,
confirmacao humana e acoes bloqueadas.

`MB-166`, `MB-167`, `MB-168`, `MB-169` e `MB-170` foram posteriormente
concluidos na atualizacao de `2026-07-16`; `MB-171` passou a ser o unico item
tecnico `ready`.

## Atualizacao 2026-05-17

O corte pos-`MB-131` foi repriorizado em `MB-132`: a proxima frente ativa e o
baseline do `Operator Learning Loop`. O objetivo e fechar o ciclo real
`usar -> registrar -> refletir -> propor -> revisar -> medir`, partindo de
missoes governadas do operador, sem abrir produto multicanal, voz, realtime,
browser/computer use amplo, scheduler autonomo, autopromocao ou self-modification.

`MB-133` foi concluido: o fluxo normal do `orchestrator-service` agora gera
automaticamente `experience_record` recuperavel em memoria evolutiva bounded,
com rota, workflow, mente primaria, dominio primario, especialista usado,
resumo de plano, resumo de execucao, outcome, sinais, checkpoints e evidencia.

`MB-134` tambem foi concluido: toda experiencia gerada pelo fluxo normal agora
gera `post_task_reflection` bounded, com evidencia, testes sugeridos, rollback,
revisao humana obrigatoria, `automatic_promotion_allowed=false` e
`core_mutation_allowed=false`.

`MB-135` foi concluido: reflexoes anteriores relevantes agora podem influenciar
planning/synthesis de forma filtrada por workflow, rota e dominio, com
`reflection_influence_status`, refs auditaveis e sintese final explicita. Isso
nao promove mudanca automaticamente.

`MB-136` foi concluido: `evolution-lab` agora expoe uma fila humana read-only
de revisao evolutiva derivada de propostas sandbox, com estados explicitos,
blockers, testes, rollback e promocao bloqueada sem gate humano. O console
possui `evolution-review-queue --evolution-db ... --limit ...`. `MB-137` e o
item seguinte do lote para eval/piloto baseline vs reflection-assisted.

`MB-137` foi concluido: observabilidade, piloto interno, relatorio e comparador
agora exibem `reflection_influence_status`, refs e
`reflection_assisted_eval_status`, permitindo comparar baseline sem reflexao
versus execucao reflection-assisted sem tratar ganho local como autopromocao.

`MB-138` foi concluido: o console agora possui `mission-cycle --mission-id ...`
em modo read-only para mostrar missao, objetivo, rota, workflow, plano,
checkpoints, memoria usada, especialista, experiencia, reflexao, proposta
evolutiva, status de revisao e proximo passo. `MB-139` e o proximo item
`ready` para demonstrar o workflow pratico ponta a ponta.

`MB-139` foi concluido: o console agora possui
`mission-workflow "..." --mission-id ...`, que executa uma missao governada,
registra experiencia/reflexao, cria proposta sandbox no `evolution-lab`, mostra
o ciclo completo e encerra como `closed_with_human_review_pending`.

`MB-140` foi concluido: `docs/operations/operator-learning-loop.md` documenta
como iniciar missao, ver ciclo, consultar reflexoes, revisar propostas e
interpretar o relatorio. O lote `MB-132` a `MB-140` esta fechado; nao ha novo
item tecnico `ready` sem repriorizacao explicita baseada em evidencias de uso
humano.

Repriorizacao fechada: `MB-141` a `MB-145` formam o lote `Human Evolution
Review Controls`. O objetivo e transformar propostas evolutivas pendentes em
decisoes humanas auditaveis (`approve`, `reject`, `sandbox`, `needs_review`,
`rollback`), com evidencia, testes, rollback e bloqueio de autopromocao.

`MB-142` a `MB-145` foram concluidos: existe contrato compartilhado de decisao
humana, o `evolution-lab` registra transicoes revisaveis com historico,
evidencia, testes e rollback, o console expoe `evolution-review`, e
observabilidade/relatorios/comparador propagam status, proposta, operador,
evidencias, rollback e limites (`automatic_promotion_blocked`,
`core_mutation_blocked`). O lote `Human Evolution Review Controls` esta fechado;
nao ha novo item tecnico `ready` apos `MB-145` sem nova repriorizacao explicita
baseada em uso humano real.

Nova repriorizacao aberta: `MB-146` a `MB-150` formam o lote `Reviewed Learning
Feedback Loop`. O objetivo e permitir que decisoes humanas revisadas virem
guidance bounded, filtrado por rota/workflow/dominio, influenciem
planning/synthesis de forma auditavel e sejam medidas contra baseline sem
autopromocao.

`MB-146` e `MB-147` foram concluidos: o backlog foi aberto e
`ReviewedLearningGuidanceContract` agora existe em contratos/schemas/eventos,
com derivacao no `evolution-lab` apenas para decisoes humanas `approved` ou
`sandboxed`. O guidance preserva `automatic_promotion_allowed=false` e
`core_mutation_allowed=false`.

`MB-148` foi concluido: `reviewed_learning_guidance` agora pode influenciar
planning/synthesis de forma filtrada por rota, workflow e dominio, com refs,
motivo, status de influencia e bloqueio de promocao automatica.

`MB-149` e `MB-150` foram concluidos: observabilidade, piloto interno,
relatorio e comparador agora medem baseline vs reviewed-learning-assisted com
status, refs, motivo, taxas e conclusao `no_promotion_without_release_gate`.
O console (`mission-cycle`/`mission-workflow`) e a documentacao operacional
mostram quando guidance revisado influenciou a missao, por que foi usado ou
bloqueado e qual limite de release permanece ativo. O lote `MB-146` a `MB-150`
esta fechado; nao ha novo item tecnico `ready` sem nova repriorizacao
explicita.

`MB-151` foi concluido como auditoria documental governada oficial. A auditoria
esta registrada em
`docs/documentation/documentation-canonicality-audit-mb151.md`, revisou 73
documentos e nao moveu, deletou, renomeou, mesclou ou removeu arquivos.
`MB-152` tambem foi concluido: o mapa de backlinks esta em
`docs/documentation/documentation-backlink-map-mb152.md` e apenas documentos
ativos defasados foram sincronizados. Nenhum documento foi movido, deletado,
renomeado ou mesclado. Nao ha novo item `ready`; qualquer move/archive deve
nascer de decisao humana explicita e plano separado. `SO-001`, `TA-004`,
`TA-006`, `TA-008`, `DV-001` e `RH-*` continuam fora da fila ate decisao
explicita de fase.

`MB-153` foi concluido como primeiro archive fisico conservador:
`docs/documentation/documentation-cleanup-mb153.md` registra seis moves de
historico de implementacao para `docs/archive/implementation/`, rewrite de
backlinks, ausencia de delecao e ausencia de merge destrutivo. Documentos
referenciados pelo Documento-Mestre, como `docs/operations/v1-operational-baseline.md`
e `docs/roadmap/v1-roadmap.md`, permaneceram no lugar.

`MB-154` foi concluido como mapa mestre de implementacao:
`docs/implementation/implementation-master-map.md` decompoe o caminho completo
do JARVIS em trilhas de capacidade, status, dependencias, fases e proximos
slices. Ele nao substitui o Documento-Mestre nem o `execution-backlog.md`; ele
passa a ser a fonte para escolher o proximo lote micro. Nao ha item `ready`
automatico. O proximo candidato recomendado e o lote `MB-155` a `MB-159`,
focado em utilidade operacional do operador.

`MB-155` foi concluido como baseline minimo de dashboard textual do operador.
O console agora possui `operator-dashboard`, que agrega missao, objetivo, work
items, checkpoints, artefatos, ultima experiencia/reflexao, fila evolutiva,
sinais de aprendizado revisado e proximo passo em modo read-only. O dashboard
nao escreve memoria, nao promove proposta e nao cria fonte paralela de estado.

`MB-156` tambem foi concluido: work items agora possuem ciclo operacional
minimo governado por `work-item` e consulta por `work-items`, passando por
governanca, memoria canonica e eventos auditaveis. Isso nao cria scheduler,
atribuicao automatica ou armazenamento paralelo de tarefas.

`MB-157` foi concluido: artefatos vivos agora possuem lifecycle minimo por
`artifact` e consulta por `artifacts`, com refs bounded, versao, owner mission,
objetivo, work item, substituicao e rollback metadata. A transicao atualiza
somente estado canonico e eventos auditaveis; nao le, move, deleta nem edita
arquivos reais.

`MB-158` foi concluido: `FlowAudit` agora calcula
`operator_usefulness_status`, `operator_usefulness_score` e
`operator_usefulness_signals`, e `operator-dashboard` mostra esses sinais ao
operador. As metricas combinam objetivo consultado, work items, artefatos,
proxima acao, memoria causal, experiencia/reflexao e aprendizado revisado, sem
promover release ou autonomia.

`MB-159` foi concluido: `LongHorizonGoalStrategyContract`,
`MemoryService.build_long_horizon_goal_strategy()`,
`OrchestratorService.inspect_long_horizon_goal_strategy()`, evento
`long_horizon_goal_strategy_declared`, sintese final e comando `goal-strategy`
agora mostram estrategia minima de horizonte longo em modo read-only, derivada
de estado de missao, work items, artefatos, checkpoints, anchors de memoria e
proxima acao auditavel. Isso nao cria scheduler autonomo, nao executa passos
entre sessoes e nao promove memoria/proposta automaticamente.

O lote `MB-155` a `MB-159` esta fechado. A repriorizacao seguinte deve partir
de `docs/implementation/implementation-master-map.md`.

`MB-160` foi concluido como essa repriorizacao explicita: o
`execution-backlog.md` agora carrega uma fila maior `MB-161` a `MB-174`,
derivada do mapa mestre. A tese da fila e aprofundar utilidade operacional do
nucleo antes de abrir superficies ou automacoes fora de fase: memoria causal,
autonomia runtime, promocao sandbox-to-release, cockpit do operador, feedback,
dominios/evals, proveniencia de conhecimento e readiness/regressao.

`MB-161` foi concluido: a influencia de memoria semantica agora carrega
`semantic_memory_anchor_refs`, `semantic_memory_evidence_refs`,
`semantic_memory_use_reason` e `semantic_memory_non_use_reason` no plano,
sintese, eventos, observabilidade e console/dashboard. Esse fechamento abriu
`MB-162` naquele momento como proximo item tecnico.

`MB-162` foi concluido: `ProceduralPlaybookCandidateContract` agora formaliza
candidatos bounded de playbook procedural com passos limitados, evidencias,
refs de artefato/reflexao, testes, rollback, revisao humana obrigatoria,
`automatic_promotion_allowed=false`, `core_mutation_allowed=false` e
`memory_write_mode=through_core_only`. `memory-service` persiste/lista esses
candidatos, `evolution-lab` cria proposta sandbox-only a partir deles e o
console possui `procedural-playbooks` read-only. `MB-163` a `MB-174` tambem
foram concluidos; a fila tecnica posterior esta esgotada e aguarda
repriorizacao pelo mapa mestre.

O corte pos-`MB-125` foi repriorizado em `MB-126`: a proxima frente ativa e
experiencia operacional + reflexao pos-tarefa governada. O objetivo e fazer o
JARVIS registrar missoes reais, outcomes, falhas, decisoes, evidencias e
aprendizados candidatos como materia-prima auditavel de autoevolucao.

`MB-127` a `MB-131` foram concluidos: contratos compartilhados, memoria
evolutiva bounded, proposta `sandbox-only` no `evolution-lab`, observabilidade,
relatorio e console read-only agora tratam experiencia/reflexao pos-tarefa como
materia-prima governada de autoevolucao.

Nao ha novo item `ready` depois de `MB-131`; a proxima implementacao deve nascer
de nova repriorizacao explicita.

Limites preservados: isso nao abre self-modification, autopromocao, alteracao de
pesos, scheduler autonomo, voz, web, API publica, browser/computer use amplo,
`TA-004` ou `TA-006`. Toda melhoria derivada de reflexao continua exigindo
evidencia, testes, rollback e revisao humana.

O corte pos-`MB-119` foi repriorizado em `MB-120`: a proxima frente ativa e
estrutura evolutiva + absorcao tecnologica governada. Isso nao abre scheduler
autonomo, voz, web, API publica, browser/computer use amplo ou autopromocao.

`MB-121` foi concluido: `shared/contracts`, `shared/schemas` e
`shared/technology_absorption.py` agora definem o contrato minimo de candidato
tecnologico e sua gramatica de readiness. Tecnologia externa so entra como
referencia, experimento, complemento controlado ou traducao promovivel; tentativa
de assumir papel de nucleo e bloqueada; revisao manual exige evidencia, testes e
rollback.

`MB-122` tambem foi concluido: o `evolution-lab` agora registra candidatos
tecnologicos como propostas `sandbox-only`, com readiness, blockers, matriz de
avaliacao e politica explicita contra promocao automatica.

`MB-123` a `MB-125` tambem foram concluidos: observabilidade, piloto interno,
relatorio, comparador e console agora expoem sinais e candidatos de absorcao
tecnologica governada. O console possui `technology-candidates --evolution-db
... --limit ...` em modo read-only.

Esse lote foi fechado por `MB-125`; a repriorizacao seguinte ja foi registrada
em `MB-126`, e foi fechada ate `MB-131`. Autoedicao,
autopromocao, alteracao de pesos, voz, web, API publica, browser/computer use
amplo e scheduler autonomo continuam fora de fase.

O lote `MB-115` a `MB-119` foi aberto para transformar a fundacao de
projetos/objetivos em utilidade operacional para o operador humano.
`MB-115` foi concluido: o console agora possui `objectives --mission-id ...`
para consultar o estado persistido de projeto/objetivo, status, work items,
checkpoints, artefatos e proxima acao.

`MB-116` tambem foi concluido: o console agora possui comando operacional
bounded para retomar, pausar, bloquear, concluir e redefinir a proxima acao de
um objetivo, sempre por governanca, memoria canonica e evento auditavel.

`MB-117` tambem foi concluido: a sintese final agora expoe estado operacional
bounded do objetivo ativo quando esse contexto existe, incluindo status,
proxima acao, decisao pendente e artefato relevante, sem vazar detalhes internos
de especialistas nem promover autoexecucao.

`MB-118` tambem foi concluido: observabilidade, piloto interno, relatorio e
comparador agora expoem sinais de utilidade operacional de objetivos, incluindo
consulta, retomada, pausa, bloqueio, conclusao, redefinicao de proxima acao,
ausencia de proxima acao e ausencia de artefato.

`MB-119` foi concluido como fechamento documental do lote. Nao ha novo item
`ready` depois desta rodada; a proxima implementacao deve nascer de nova
repriorizacao explicita. Voz, web, API publica, browser/computer use amplo,
scheduler autonomo e memoria temporal rica continuam fora de fase.

## Atualizacao 2026-05-13

A rodada `MB-110` a `MB-114` foi implementada. O baseline agora possui
continuidade minima de projetos/objetivos: contratos compartilhados, runtime,
memoria, replay, eventos, observabilidade e relatorios carregam `project_ref`,
`objective_ref`, work items, checkpoints, artefatos, `objective_status` e
`next_action_ref`.

Limite arquitetural preservado: isso nao abre scheduler autonomo, execucao
longa, produto multicanal, browser/computer use ou memoria temporal ampla.
Essas frentes seguem dependendo de nova repriorizacao explicita.

## Metadata

- Atualizado em: 2026-05-17
- Branch: `main`
- Commit de referência: `02ccc53`
- Artefato canônico do projeto: `documento_mestre_jarvis.md`
- Estado do projeto: `v1` encerrado e congelado para uso controlado; primeiro ciclo do `pós-v1` encerrado; primeiro ciclo do `v1.5` encerrado; primeiro corte do `v2` encerrado; `v2-alignment-cycle` encerrado; próximo corte do `v2` aberto
- Fila micro ativa: `docs/implementation/execution-backlog.md`
- Backlog macro unificado: `docs/implementation/unified-gap-and-absorption-backlog.md`

## Atualização do próximo corte do v2

A primeira implementação do próximo corte do `v2` já foi aberta.

Leitura operacional correta desta rodada:

- as rotas `software_development`, `analysis`, `governance`, `operational_readiness`, `strategy` e `decision_risk` já operam em modo `guided`, ainda subordinadas ao núcleo;
- `specialist-engine` agora aceita rotas canônicas de especialista acima de `shadow`, desde que continuem `through_core_only` e `advisory_only`, e passou a validar se o vínculo domínio->especialista realmente bate com o registry soberano;
- `memory-service` já gera `domain_guided_memory_packet` de forma genérica para rotas promovidas do registry;
- `cognitive-engine` e `specialist-engine` agora consomem `domain_specialist_routes` explicitamente antes de qualquer fallback local, preservando o contrato de rota resolvido pelo runtime;
- `orchestrator-service` passou a emitir `domain_specialist_completed`, além dos sinais legados de `shadow` quando eles existirem;
- `observability-service` passou a auditar alinhamento de domínio por convocação canônica de especialista, não apenas por `shadow mode`.
- `knowledge-service` agora da precedencia explicita a mencoes de rotas runtime e dominios canonicos declarados no registry, com matching normalizado sem dependencia de acento.
- `orchestrator-service`, `planning-engine` e `operation dispatch` agora carregam `canonical_domains` e `primary_canonical_domain` diretamente do `domain_registry`, sem recomputar refs canonicas por heuristica local.
- `cognitive-engine` passou a delegar ranking, suporte, supressao e tensao dominante ao `mind_registry`, e `specialist_hints` agora so nascem de rotas canonicas ativas do registry.
- `memory-service` passou a materializar `semantic` e `procedural` como memoria `runtime_partial` apenas em packets guiados por dominio com evidencia persistida e compatibilidade canonica.
- `domain_registry` agora tambem expõe o slice soberano de `promoted_route_registry`, e o `orchestrator-service` passou a reutilizar esse payload nos eventos de selecao e conclusao de especialistas, reduzindo inferência residual na malha dominio->especialista.
- `memory-service` agora resolve a rota promovida elegivel diretamente pelo registry soberano, e o `specialist-engine` compara `consumer_profile`, `consumer_objective`, `expected_deliverables` e `telemetry_focus` do packet guiado contra o contrato canonico da rota.
- `planning-engine` passou a carregar o contrato da rota primaria promovida (`consumer_profile`, `consumer_objective`, `expected_deliverables`, `telemetry_focus`, `workflow_profile`) dentro do plano deliberativo.
- `planning-engine` agora tambem usa esse contrato para moldar passos, restricoes e criterio de saida do plano sem reintroduzir heuristica local.
- `synthesis-engine` passou a refletir esse contrato da rota ativa na leitura final, usando objetivo, entrega esperada, foco de leitura e workflow ativo como apoio guiado da resposta.
- `domain_registry` agora governa tambem o contrato soberano da rota primaria ponta a ponta, incluindo `consumer_objective`, `expected_deliverables`, `telemetry_focus`, `workflow_steps`, `workflow_checkpoints` e `workflow_decision_points`.
- `cognitive-engine` passou a gerar `specialist_hints` apenas por rotas ativas elegiveis do registry, preservando a ordem das rotas ativas e sem reintroduzir heuristica por `intent` puro.
- `memory_registry` passou a centralizar a politica declarativa que libera `semantic` e `procedural` em packets guiados para `planning`, `synthesis` e especialistas elegiveis.
- `orchestrator-service` agora emite `primary_route`, `primary_canonical_domain`, `primary_route_matches` e `primary_canonical_matches` nos eventos de selecao e conclusao de especialistas, e a `observability-service` usa esses sinais como gate direto de alinhamento.
- `planning-engine` agora usa `workflow_steps`, `workflow_checkpoints` e `workflow_decision_points` da rota promovida para moldar passos, restricoes, criterios de sucesso e rationale sem recompor esse contrato fora do registry.
- `synthesis-engine` passou a tornar esse workflow mais explicito na resposta final, expondo checkpoint ativo e gate governado da rota promovida.
- `operation_dispatch`, `workflow_composed`, `workflow_governance_declared`, `operation_completed` e `workflow_completed` agora carregam o mesmo slice soberano de `workflow_objective`, `workflow_expected_deliverables`, `workflow_telemetry_focus`, `workflow_success_focus` e `workflow_response_focus`.
- `observability-service` passou a tratar drift nesse contrato de workflow como `attention_required`, exigindo coerencia entre composicao, despacho, execucao e fechamento do workflow.
- `planning-engine` agora prioriza passos guiados de memoria semantica e procedural quando a rota ativa traz evidencia compativel, e `smallest_safe_next_action` passou a preservar explicitamente o fio procedural nas rotas elegiveis.
- `synthesis-engine` agora trata memoria semantica como ancora do framing final e memoria procedural como fio causal que a proxima acao precisa preservar.
- `planning-engine`, `orchestrator-service` e `observability-service` agora propagam `primary_mind`, `primary_domain_driver` e `arbitration_source` ate plano, resposta e auditoria.
- `cognitive-engine` e `specialist-engine` agora priorizam rotas explicitas que batem com `primary_domain_driver` quando esse vinculo ja foi resolvido pelo runtime, sem alterar o baseline de fallback quando a rota ainda nao existe.
- `orchestrator-service` e `observability-service` agora registram e auditam `primary_domain_driver_matches` na malha `mente -> dominio -> especialista`, cobrando que pelo menos um especialista selecionado/completado permaneça coerente com o dominio dominante quando esse sinal existir.
- `orchestrator-service` agora deriva hints de memoria guiada tambem do recovery soberano quando a rota ativa autoriza `semantic`/`procedural`, sem depender apenas de handoff especializado.
- `domain_registry` agora expõe guidance soberano por `workflow_profile`, e `planning-engine`/`synthesis-engine` passaram a usar esse guidance para leitura final, foco de sucesso e papel explícito de memória semântica/procedural por rota promovida.
- `memory_registry` e `memory-service` agora distinguem visibilidade de `semantic`/`procedural` entre reasoning final e packet de especialista: workflows analíticos/estratégicos/governados mantém `procedural` no runtime final, mas não o propagam automaticamente ao especialista subordinado.
- `memory_registry` passou a separar a visibilidade de memoria guiada para `planning/synthesis` da visibilidade para especialistas, mantendo o mesmo contrato soberano.
- `planning-engine` agora materializa `metacognitive_guidance` no plano deliberativo, distinguindo quando `primary_mind`, `primary_domain_driver` e `dominant_tension` alteraram criterio de saida, proxima acao segura e contencao.
- `synthesis-engine`, `response_synthesized` e `observability-service` agora propagam e auditam esse slice causal de metacognicao, em vez de deixar a ancora cognitiva apenas como leitura descritiva de rationale.
- `memory_registry`, `memory-service`, `planning-engine`, `synthesis-engine` e `observability-service` agora distinguem fonte, efeitos, lifecycle e revisao de `semantic`/`procedural` por `workflow_profile` e por fonte de continuidade, separando reasoning final, packet de especialista e recovery de missao.
- `orchestrator-service`, `observability-service`, `internal_pilot_report` e `compare_orchestrator_paths` agora carregam `mind_domain_specialist_chain_*`, `primary_mind` e `primary_route` como evidencia primaria do runtime, em vez de depender de parse posterior de `rationale`.
- `evolution_from_pilot`, `evolution-lab`, `compare_orchestrator_paths`, `internal_pilot_report` e `verify_release_signal_baseline.py` agora tratam metacognicao causal, lifecycle de memoria e coerencia `mente -> dominio -> especialista` como sinais formais de evolucao governada e readiness de release.
- `compare_orchestrator_paths`, `evolution-lab` e `evolution_from_pilot` agora publicam `refinement_vectors` por workflow, permitindo que o loop evolutivo sugira prioridade de refinamento do nucleo com base no runtime real.
- `planning`, `synthesis`, `orchestrator`, `memory`, `observability` e o piloto agora tambem carregam `mind_disagreement_status`, `mind_validation_checkpoint_status`, `memory_corpus_status` e `memory_retention_pressure` como sinais auditaveis do baseline.
- `observability-service` agora distingue `workflow_trace_status` de `workflow_profile_status`: o primeiro continua cobrando baseline saudavel, e o segundo passou a marcar `maturation_recommended` quando o workflow esta correto, mas ainda sem sinais ricos suficientes no runtime final.
- `internal_pilot_report` e `compare_orchestrator_paths` agora carregam `workflow_profile_status` ate os artefatos comparativos, deixando esse sinal visivel fora da auditoria local.
- `internal_pilot_report` e `compare_orchestrator_paths` agora tambem classificam esse sinal como `baseline_saudavel`, `maturation_recommended` ou `attention_required` por workflow, sem tratar maturacao recomendada como falha estrutural do baseline.
- `observability-service`, `internal_pilot_report` e `compare_orchestrator_paths` agora distinguem memoria causal (`causal_guidance`) de memoria apenas anexada (`attached_only`), expondo tambem foco semantico, hint procedural e especialistas ligados a esse efeito.
- os artefatos comparativos agora mostram `dominant_tension`, `primary_domain_driver` e `mind_domain_specialist_status`, deixando a malha `mente -> dominio -> especialista` menos implicita na leitura do baseline.
- `cognitive-engine` agora aplica recomposicao observavel em impasses reais de rota especializada, `orchestrator-service` publica `cognitive_recomposition_applied` e `observability-service` audita a coerencia desse sinal ao longo do fluxo.
- `evolution_from_pilot` e `evolution-lab` agora tratam `workflow_profile_status`, `memory_causality_status`, `mind_domain_specialist_status` e recomposicao cognitiva como sinais comparativos de refinamento, em vez de ignorar traces ainda saudaveis mas so parcialmente maduros.
- os fechadores regeneraveis `close_alignment_cycle` e `close_sovereign_alignment_cut` agora carregam decisoes e taxas desses sinais novos, aproximando comparacao sandbox, snapshot e closure docs da mesma gramatica de maturacao.
- `engineering_gate --mode release` agora roda `tools/verify_release_signal_baseline.py` e trata `workflow_profile_status`, `memory_causality_status`, `mind_domain_specialist_status` e recomposicao cognitiva como gramatica formal de release.
- `internal_pilot_support` agora inclui cenarios deliberados para memoria causal (`guided_memory_followup`) e recomposicao cognitiva por `specialist_route_impasse` (`recomposition_impasse`), com cobertura em relatorio e comparacao.
- `compare_orchestrator_paths` passou a marcar drift explicito de `workflow_profile_status`, `memory_causality_status`, `dominant_tension`, `primary_domain_driver`, `mind_domain_specialist_status` e recomposicao cognitiva entre baseline e candidata.
- `planning-engine`, `synthesis-engine` e `response_synthesized` agora tornam `dominant_tension`, `primary_domain_driver`, `workflow_response_focus` e recomposicao cognitiva mais declarativos no comportamento final do runtime.
- `verify_active_cut_baseline.py` agora combina contratos promovidos com um piloto focado que cobre as seis rotas promovidas, seus `workflow_profiles` e os sinais deliberados de memoria causal, discordancia entre mentes, corpus de memoria e recomposicao cognitiva.
- `internal_pilot_support` agora declara `expected_route`, `expected_workflow_profile` e `coverage_tags` nos cenarios canonicos do piloto, tornando a cobertura por rota/workflow parte explicita do baseline.
- o baseline ativo agora tambem exige cenarios deliberados para `dominant_tension` e alinhamento `mente -> dominio -> especialista`, promovendo esses sinais a readiness formal de robustez do `v2`.
- `close_domain_consumers_and_workflows_cut` agora carrega coverage de piloto, match de workflow e readiness dos sinais deliberados como parte da evidencia regeneravel do corte.
- `master-summary` e `docs/archive/implementation/v2-domain-consumers-and-workflows-cut-closure.md` agora refletem que o baseline do corte combina contratos promovidos com cobertura deliberada do piloto, em vez de tratar isso como detalhe tecnico implícito.
- o lote anterior do `execution-backlog` foi integralmente executado, incluindo `MB-020` a `MB-022`; esse fechamento permanece valido e a fila micro atual tambem voltou a ficar sem item `ready`.
- o caminho padrao do `orchestrator-service` agora tambem fecha a continuidade como subfluxo explicito via `continuity_subflow_completed`, alinhado ao mesmo payload soberano usado pelo caminho opcional de `LangGraph`.
- o lote `pre-v3 hardening` foi concluido em `docs/implementation/execution-backlog.md`, com `MB-023` a `MB-026` fechados; esse baseline permanece encerrado e nao deve ser reaberto por inercia.
- o `orchestrator-service` agora fecha o lifecycle de especialistas como subfluxo explicito (`specialist_subflow_completed`) e tambem declara `mission_runtime_state` para requests com missao ativa, related mission e readiness de retomada.
- `observability-service`, `internal_pilot_report`, `compare_orchestrator_paths`, `verify_active_cut_baseline.py` e o fechamento regeneravel do corte agora tratam `specialist_subflow` e `mission_runtime_state` como sinais agregados de hardening arquitetural pre-`v3`.
- a frente `pre-v3 protective intelligence foundation` foi mapeada e preservada em `docs/implementation/pre-v3-protective-intelligence-foundation-cut.md`, mas deixou de ser a proxima frente ativa do programa.
- o lote micro `MB-027` a `MB-031` foi reclassificado para `deferred` em `docs/implementation/execution-backlog.md`; nenhuma implementacao desse eixo deve ser puxada sem repriorizacao macro explicita do operador.
- `CHANGELOG.md` foi restaurado como changelog cronologico e o `engineering_gate` agora protege a identidade minima de `CHANGELOG.md`, `HANDOFF.md`, `documento_mestre_jarvis.md`, `docs/roadmap/programa-ate-v3.md` e `docs/implementation/v2-adherence-snapshot.md` antes da liberacao.

## Meta atual

Leitura atualizada desta rodada:

- o baseline fechado do `v2` agora precisa virar repriorizacao explicita, e nao
  continuacao inercial de lotes ja concluidos;
- `docs/implementation/unified-gap-and-absorption-backlog.md` passa a ser o
  mapa macro do que ainda falta no sistema;
- a fila micro atual nasceu dali, sem abrir vertical nova por impulso.
- esse recorte continua subordinado ao objetivo maior de construir um JARVIS
  soberano, amplo e autoevolutivo, capaz de absorver o estado da arte sem
  terceirizar identidade, memoria ou governanca.
- toda implementacao nova relevante deve agora carregar bateria de testes para
  validar o slice local e o fluxo ponta a ponta afetado, como politica oficial
  de robustez e resiliencia do repositorio.

Consolidar o fechamento operacional do `v2` sobre um runtime já alinhado aos eixos do Documento-Mestre, preservando `EV-002` + `EV-004` como baseline comparativo controlado e evitando reabrir esse lote por inercia local.

A fila micro ja fechou `MB-097` a `MB-106`: `SG-002` + `TA-002` entraram
como estado operacional bounded, auditavel e regeneravel do ecossistema, e
`SG-003` + `SO-002` agora tem contrato minimo de identidade por superficie
propagado pelo runtime atual, persistido em continuidade bounded e auditavel
em observabilidade, piloto, comparadores, baseline ativo, `evolution-lab` e
release, com fechamento documental sincronizado.
A fila micro tambem fechou `MB-107` a `MB-109`, derivada de `EV-001`, e
registrou `SO-003` como proxima frente tecnica apenas em recorte minimo.
O lote `MB-110` a `MB-114` foi fechado como fundacao soberana de projetos,
objetivos persistentes, work items, checkpoints e artefatos vivos.

### Foco operacional atual

Atualizacao desta rodada:

- preservar `MB-037` a `MB-066` como baseline fechado e nao reabrir Onda 1,
  maturacao causal, maturacao adaptativa ou politica soberana por workflow por
  inercia local;
- usar `docs/implementation/unified-gap-and-absorption-backlog.md` como backlog
  macro do que ainda falta, separando gaps do nucleo, traducao tecnologica,
  superficies, evolucao, verticais `deferred` e pesquisa;
- o lote `MB-067` a `MB-071` foi concluido e fechou a decisao soberana de
  capacidades, ferramentas e handoffs bounded como baseline auditavel do
  runtime;
- o lote `MB-072` a `MB-076` foi concluido e fechou manutencao ativa de memoria
  viva, compaction e recall cross-session 2.0 como baseline auditavel do
  runtime;
- o lote `MB-077` a `MB-081` foi concluido e fechou a arbitragem declarativa
  `mente -> dominio -> especialista` como baseline auditavel do runtime;
- `MB-079` agora tambem foi concluido: `observability-service`, piloto e
  comparadores passaram a expor `mind_domain_specialist_effectiveness` e
  `mind_domain_specialist_mismatch_flags` como evidencia formal da arbitragem
  final;
- `MB-080` e `MB-081` agora tambem foram concluidos: `evolution-lab`,
  `evolution_from_pilot`, comparadores e verificadores de release passaram a
  tratar efetividade e mismatch da arbitragem declarativa como insumo formal
  de `refinement_vectors`, `evaluation_matrix` e leitura de release;
- `MB-082` a `MB-086` agora tambem foram concluidos e fecharam o lote do
  nucleo para identidade, missao e politica como checklist executiva por
  request, derivado de `SG-006`;
- `planning`, `governance`, `orchestrator`, `observability`, piloto,
  comparadores, `evolution-lab` e verificadores de release agora tratam
  `request_identity_policy` como contrato soberano, auditavel e refinavel do
  runtime;
- `MB-087` a `MB-091` agora tambem foram concluidos e fecharam o lote de
  `EV-002` + `EV-004` como baseline comparativo controlado;
- `observability`, piloto, comparadores, `evolution-lab`, verificadores de
  release e fechadores regeneraveis agora tratam `expanded_eval_*`,
  `surface_axis_*`, `ecosystem_state_*`, `experiment_lane_*`,
  `experiment_exit_*` e `promotion_readiness` como gramatica soberana de
  eval expandida e lane controlada da Onda 2;
- `MB-092` a `MB-096` agora tambem foram concluidos e fecharam `EV-003` como
  baseline evolutivo governado;
- `shared/optimization_state.py`, `evolution-lab`, comparadores, relatorios,
  verificadores de baseline/release e fechadores regeneraveis agora tratam
  `optimization_target_kind`, `optimization_candidate_status`,
  `optimization_safety_status`, `optimization_readiness`,
  `optimization_release_status` e `optimization_blockers` como gramatica
  soberana de compile/optimize loops para prompts, planos e workflows;
- `MB-097` agora foi concluido: `OperationDispatchContract`,
  `OperationResultContract`, `orchestrator-service`, `operational-service` e
  eventos internos passaram a carregar estado operacional minimo do
  ecossistema;
- `MB-098` agora tambem foi concluido: `memory-service`,
  `shared/memory_registry.py`, `orchestrator-service` e a malha de
  continuidade passaram a persistir e retomar `ecosystem_state_*` como estado
  bounded de missao, checkpoint e replay;
- `MB-099` a `MB-101` agora tambem foram concluidos: `observability`,
  piloto, comparadores, baseline ativo, `evolution-lab`, verificadores de
  release e fechadores regeneraveis passaram a expor readiness do estado
  operacional do ecossistema sem abrir multissuperficie ampla ou substrate
  operacional fora de fase;
- `MB-102` foi concluido: `SurfaceIdentityContract`, `InputContract`,
  `OperationDispatchContract`, `OperationResultContract`, schemas, eventos e
  `apps/jarvis_console` agora carregam `surface_*`, operador e usuario
  canonico como contrato minimo de identidade por superficie;
- `MB-103` tambem foi concluido: console, eventos centrais do orquestrador,
  fluxo opcional de `LangGraph`, contexto de `planning` e entrada de `synthesis`
  carregam o mesmo slice, preservando `through_core_only`;
- `MB-104` tambem foi concluido: `memory-service`, `session_continuity`,
  `continuity_checkpoint`, `continuity_replay`, `mission_state` e
  `mission_runtime_state` persistem e recuperam superficies vinculadas,
  superficie ativa, ultima superficie conhecida e flags de conflito;
- `MB-105` e `MB-106` foram concluidos: continuidade de superficie agora e
  auditavel em observabilidade, piloto, comparadores e release, e o lote minimo
  multissuperficie esta fechado nos docs vivos;
- `MB-107` a `MB-109` foram concluidos como repriorizacao explicita de
  `EV-001`, escolhendo `SO-003` em recorte minimo;
- `MB-110` a `MB-114` foram concluidos como lote de continuidade minima de
  projetos/objetivos persistentes, sem abrir voz/realtime, web rica, API
  publica, memoria temporal rica, autoexecucao longa ou substrate operacional
  amplo;
- o proximo lote tecnico deve permanecer pequeno e subordinado ao nucleo; nao
  abrir voz/realtime, web rica, API publica, memoria temporal rica ou substrate
  operacional amplo sem decisao de fase;
- tratar a Onda 2 apenas como experimento controlado guiado pela matriz de
  readiness ja existente, sem promocao automatica de referencia externa;
- manter `protective intelligence`, `voice/realtime`, memoria temporal forte,
  `OpenClaw`, `Manus` e auto-modificacao fora da fila micro ate mudanca
  explicita de fase.
- o conservadorismo do corte atual e contencao de fase: o radar de tecnologia
  continua vivo, e a ambicao final do sistema nao foi reduzida.

- primeiro: preservar o `domain_registry` como autoridade única do contrato de rota promovida ao longo de `planning`, `memory`, `specialist`, `orchestrator` e observabilidade;
- depois: aprofundar critérios de saída e leitura final por `workflow_profile` sem reintroduzir heurística espalhada;
- depois disso: tornar memoria `semantic` e `procedural` mais causal por `workflow_profile`, sem quebrar a soberania do runtime atual;
- depois disso: separar com mais precisao o que ja e baseline saudavel e o que ainda e `maturation_recommended` por `workflow_profile`;
- depois disso: endurecer a cadeia `mente -> dominio -> especialista` com sinais cada vez menos implicitos e mais auditaveis;
- depois disso: usar o hardening pre-`v3` fechado como baseline para recentrar a fila micro em metacognicao mais causal, memoria mais viva e relacao `mente -> dominio -> especialista` menos implicita;
- `MB-032` a `MB-036` foram concluidos nesse eixo; o lote atual fechou metacognicao causal, memoria causal/lifecycle e evidencia primaria da cadeia `mente -> dominio -> especialista`;
- `MB-037` a `MB-040` foram concluidos; o baseline agora ja carrega vetores priorizados de refinamento por workflow, composicao de mentes mais profunda, telemetria viva de memoria e matriz formal de evals por eixo/workflow;
- a ordem oficial de absorcao tecnologica agora esta formalizada em `docs/architecture/technology-absorption-order.md`, com leitura por ondas e por camada do sistema;
- `MB-041` a `MB-046` foram concluidos como lote de absorcao disciplinada da Onda 1, sem adocao cega de stack externa;
- `MB-041` foi concluido: o runtime agora tem validacao canonica de `DeliberativePlanContract`, repair soberano pequeno no `planning`, validacao/recomposicao minima de output na `synthesis` e observabilidade explicita para `contract_validation_status` e `output_validation_status`;
- `MB-042` foi concluido: `memory_registry`, `memory-service`, `orchestrator`, `planning` e `synthesis` agora tratam contexto vivo compactado e recall cross-session como politica soberana do baseline, sem inflar a janela nem reabrir historico bruto;
- `MB-043` foi concluido: `memory_registry`, `memory-service`, `repository`, `planning`, `orchestrator` e `observability` agora distinguem memoria guiada operacional, fixada e arquivavel, com sinais explicitos de consolidacao, fixacao e arquivamento no runtime e no corpus;
- `MB-044` foi concluido: `orchestrator`, `langgraph_flow`, `operational-service` e `observability` agora carregam `workflow_checkpoint_state`, `workflow_resume_status`, `workflow_resume_point` e `workflow_pending_checkpoints` como sinais soberanos de durable execution e retomada governada;
- `MB-045` foi concluido: `memory-service`, `repository`, `planning`, `synthesis` e `orchestrator` agora tratam artefatos procedurais versionados, reutilizaveis e sempre `through_core_only` como parte explicita do baseline;
- `MB-046` foi concluido: `evolution-lab`, comparadores e verificadores de release agora persistem `candidate_refs`, `refinement_vectors`, `evaluation_matrix`, `selection_criteria` e `metric_deltas` como traducao governada de compile/eval loops;
- `MB-047` a `MB-051` foram concluidos e fecharam o lote de maturacao causal final do nucleo;
- `synthesis`, `response_synthesized` e `observability` agora distinguem output coerente, parcial e desalinhado por `workflow_profile`, e esse sinal atravessa piloto, comparadores, `evolution-lab` e verificadores de release como leitura formal de `baseline_saudavel`, `maturation_recommended` ou `attention_required`;
- `memory_registry`, `planning` e `synthesis` agora tornam `semantic` e `procedural` mais causais por workflow e por fonte de continuidade, fazendo essas memorias pesarem em prioridade, profundidade e recomendacao final do runtime;
- `orchestrator`, `synthesis`, comparadores e laboratorio agora tratam a cadeia `mente -> dominio -> especialista` como evidencia primaria mais rica, incluindo planned hints, alinhamento parcial e coerencia do encadeamento no runtime final;
- `MB-052` a `MB-056` foram concluidos e fecharam o lote atual de maturacao adaptativa do nucleo;
- `MB-052` foi concluido: `planning-engine`, `synthesis-engine`, `orchestrator-service` e `observability-service` agora tornam mudanca de estrategia cognitiva mid-flow observavel quando a revisao especializada mantem um impasse governado;
- `MB-053` foi concluido: `memory_registry`, `memory-service`, `repository` e `observability-service` agora fazem lifecycle de memoria alterar recovery, packet guiado, reuso recorrente e drift de memoria arquivavel no especialista;
- `MB-054` foi concluido: memoria relevante agora influencia rota prioritaria, hints especializados, ranking de continuidade e a leitura causal do caminho do runtime;
- `MB-055` foi concluido: composicao de mentes, discordancia e checkpoint de validacao agora pesam mais explicitamente em planejamento, sintese, comparadores e readiness de release;
- `MB-056` foi concluido: `evolution-lab`, comparadores e `technology-absorption-order.md` agora publicam matriz de readiness da Onda 2 subordinada aos sinais causais do nucleo;
- `MB-057` a `MB-061` foram concluidos e fecharam o lote de intervencao adaptativa governada do nucleo antes da sintese final;
- `MB-057` e `MB-058` agora formalizam e aplicam `adaptive_intervention_*` em `planning`, `orchestrator`, dispatch, revisao especializada e fluxo opcional de `LangGraph`, sem bypassar governanca nem substituir a linha principal do plano;
- `MB-059` e `MB-060` agora tornam a efetividade dessas intervencoes parte do baseline auditavel em `observability`, piloto, comparadores, `evolution-lab`, `evolution_from_pilot` e verificadores de release;
- `MB-067` a `MB-071` foram concluidos e fecharam o lote do nucleo para decisao soberana de capacidades, ferramentas e handoffs bounded, derivado de `SG-001`, `TA-001` e `TA-005`;
- `planning`, `orchestrator`, `governance`, `observability`, piloto, comparadores e `evolution-lab` agora tratam `capability_decision_*`, `capability_effectiveness` e `handoff_adapter_status` como slice baseline do runtime;
- `MB-072` a `MB-076` agora tambem foram concluidos e fecharam o lote do nucleo para manutencao ativa de memoria viva, derivado de `SG-004` e `TA-003`;
- `memory-service`, `planning`, `orchestrator`, `observability`, piloto, comparadores, `evolution-lab` e verificadores de release agora tratam `memory_maintenance_*`, compaction e recall cross-session como slice baseline, auditavel e refinavel do runtime;
- `MB-077` a `MB-081` foram concluidos e fecharam o lote do nucleo para arbitragem mais declarativa de `mente -> dominio -> especialista`, derivado de `SG-005`;
- `MB-077` agora foi concluido: `mind_domain_specialist_contract_*` passou a existir em `cognitive`, `specialist`, `planning`, `synthesis` e `orchestrator`, distinguindo cadeia autoritativa, override bounded e fallback governado como contrato soberano do runtime;
- `MB-078` e `MB-079` agora foram concluidos: consumo final, fallback governado e evidencia auditavel da arbitragem `mind_domain_specialist` ja fazem parte do baseline do runtime;
- `MB-080` e `MB-081` agora tambem foram concluidos: `evolution-lab`, `evolution_from_pilot`, comparadores e verificadores de release passaram a tratar efetividade e mismatch da arbitragem declarativa como insumo formal de `refinement_vectors`, `evaluation_matrix` e leitura de release;
- `MB-082` a `MB-086` agora tambem foram concluidos e fecharam o lote do
  nucleo para identidade, missao e politica por request, derivado de `SG-006`;
- `planning`, `governance`, `orchestrator`, `observability`, piloto,
  comparadores, `evolution-lab` e verificadores de release agora tratam
  `request_identity_policy` como contrato soberano, auditavel e refinavel do
  runtime;
- `MB-087` a `MB-091` agora tambem foram concluidos e fecharam `EV-002` +
  `EV-004` como baseline comparativo controlado;
- `MB-097` a `MB-101` agora foram concluidos e fecharam o lote bounded de
  estado operacional do ecossistema em runtime, memoria, observabilidade,
  evolucao, release e documentacao;
- `MB-102` a `MB-106` foram concluidos e fecharam contrato, propagacao runtime,
  continuidade bounded, auditoria/readiness e documentacao da identidade minima
  por superficie;
- tratar a Onda 2 apenas como experimento controlado guiado pela matriz de
  readiness ja existente, sem promocao automatica de referencia externa;
- so depois desse lote: reavaliar qual vertical derivada deve abrir a proxima frente macro; `protective intelligence` permanece mapeado, mas em `deferred` ate nova decisao explicita;
- so entao: decidir se o `v3` deve abrir por essa frente, por outra vertical derivada ou por mais maturacao transversal.

Regra operacional desta fase:

- `HANDOFF.md` permanece macro e tatico;
- a fila micro executavel agora vive exclusivamente em `docs/implementation/execution-backlog.md`;
- a proxima frente tecnica deve nascer de repriorizacao explicita no backlog macro, nao ser reconstruida localmente a partir deste handoff.

Sistema oficial de planejamento desta fase:

- `HANDOFF.md` como retomada tático-operacional;
- `docs/implementation/execution-backlog.md` como fila micro soberana do corte ativo;
- `docs/implementation/unified-gap-and-absorption-backlog.md` como mapa macro do que ainda falta e base para a proxima repriorizacao;
- `docs/operations/chat-transition-template.md` como template operacional para abrir novo chat sem perder foco entre lotes;
- `docs/roadmap/programa-ate-v3.md` como direção do programa até `v3`;
- `docs/archive/implementation/v2-cycle-closure.md` como fechamento formal do primeiro corte do `v2`;
- `docs/archive/implementation/v2-alignment-cycle.md` como histórico fechado do ciclo anterior;
- `docs/archive/implementation/v2-native-memory-scope-hardening-cut.md` como ultimo recorte funcional executado do baseline nativo atual;
- `docs/archive/implementation/v2-native-memory-scope-hardening-cut-closure.md` como fechamento formal regeneravel do ultimo recorte funcional;
- `docs/archive/implementation/v2-repository-hygiene-and-tools-review-cut.md` como ultimo recorte estrutural executado;
- `docs/archive/implementation/v2-repository-hygiene-inventory.md` como inventario regeneravel da revisao estrutural ativa;
- `docs/archive/implementation/v2-repository-hygiene-doc-decisions.md` como decisao regeneravel de classificacao dos docs ativos;
- `docs/archive/implementation/v2-repository-hygiene-tool-decisions.md` como decisao regeneravel de classificacao dos entrypoints de `tools/`;
- `docs/archive/implementation/v2-repository-hygiene-and-tools-review-cut-closure.md` como fechamento formal regeneravel da revisao estrutural mais recente;
- `docs/archive/implementation/v2-sovereign-alignment-cut.md` como histórico de transição do corte anterior;
- `docs/archive/implementation/v2-domain-consumers-and-workflows-cut-closure.md` como fechamento formal regenerável do corte anterior imediato;
- `docs/documentation/matriz-de-aderencia-mestre.md` como ponte entre visão canônica e backlog real.
- `docs/documentation/repository-map-and-consistency-audit.md` como mapa vivo de papeis, inconsistencias e candidatos a reclassificacao do repositorio.
- `docs/roadmap/programa-de-excelencia.md` como mapa completo de gaps, capacidades ausentes e direcao de maturacao para excelencia.
- `docs/architecture/technology-capability-extraction-map.md` como mapa do melhor valor extraivel de cada tecnologia externa.
- `docs/architecture/technology-absorption-order.md` como ordem oficial de traducao disciplinada dessas referencias para o JARVIS.

Leitura prioritária de aderência neste momento:

- eixo concluído na Sprint 1: `domínios`, com registry soberano sobre roteamento, maturity gate, shadow specialist sem heurística residual e fallback derivado;
- eixo concluído na Sprint 2: `memórias`, com políticas operacionais por classe para recovery, compartilhamento mediado e auditoria por classe;
- eixo concluído na Sprint 3: `mentes`, com arbitragem soberana por registry, mente primária, apoios, supressões e tensão dominante observáveis;
- eixo concluído na Sprint 4: `identidade`, com assinatura do núcleo, guardrails de governança e resposta auditável ao longo do fluxo.

Estado do ciclo rolante:

- primeiro ciclo do `pós-v1` concluído;
- primeiro ciclo do `v1.5` concluído;
- Sprint 1 do `v2` concluída;
- Sprint 2 do `v2` concluída;
- Sprint 3 do `v2` concluída;
- Sprint 4 do `v2` concluída;
- Sprint 5 do `v2` concluída;
- Sprint 6 do `v2` concluída;
- o primeiro corte do `v2` está formalmente encerrado;
- Sprint 1 do `v2-alignment-cycle` concluída;
- Sprint 2 do `v2-alignment-cycle` concluída;
- Sprint 3 do `v2-alignment-cycle` concluída;
- Sprint 4 do `v2-alignment-cycle` concluída;
- Sprint 5 do `v2-alignment-cycle` concluída;
- Sprint 6 do `v2-alignment-cycle` concluída;
- o próximo corte do `v2` está formalmente aberto;

## Decisões fechadas

Não rediscutir sem evidência forte ou mudança explícita de direção:

- o JARVIS é um sistema unificado, não um chatbot simples;
- o núcleo continua próprio e soberano na relação com o usuário;
- especialistas são subordinados ao núcleo, não competidores de identidade;
- `Python` continua como linguagem principal;
- `PostgreSQL` é o backend operacional oficial de memória;
- `sqlite` continua apenas como fallback local;
- `LangSmith` continua complementar; a trilha local persistida segue como fonte primária de auditoria;
- `LangGraph` continua como direção arquitetural forte; o subfluxo stateful de continuidade já foi absorvido parcialmente, sem transformar o runtime inteiro no runtime principal do sistema;
- referências externas passam a ser avaliadas em dois eixos: posicionamento na stack e função arquitetural por camada;
- o Documento-Mestre continua sendo o único artefato canônico de visão de produto.

Regra curta de nomenclatura técnica:

- a regra de nomes do sistema deve privilegiar nomes profissionais, limpos, robustos e duráveis;
- artefatos permanentes do sistema não devem carregar `v1`, `v2`, `poc`, `draft`, `temp` ou rótulos equivalentes no nome técnico principal;
- fase, maturidade e modo de execução devem ficar em metadata, docs vivos ou no conteúdo do artefato;
- quando um artefato transitório virar parte estável do sistema, ele deve ser renomeado para forma neutra na próxima intervenção útil.

Regra curta de promoção tecnológica nesta fase:

- nenhuma tecnologia externa atravessa direto para o núcleo;
- primeiro ela precisa responder a uma lacuna concreta do ciclo ativo;
- depois precisa ser classificada como `absorver depois`, `usar como referência` ou `rejeitar`;
- só então pode virar fluxo experimental, complemento controlado ou candidata a baseline de fase futura.

Responsabilidade prática nesta fase:

- o agente ativo conduz a análise técnica e produz a recomendação;
- a promoção só vale quando houver evidência e alinhamento com os artefatos oficiais do ciclo;
- nenhuma promoção tecnológica reabre o baseline do `v1` por conveniência.

Autonomia operacional nesta fase:

- o agente ativo pode executar sozinho sincronização de docs vivos, refactors de nomenclatura, endurecimento de contratos, testes, observabilidade, gates e coerência entre registries e runtime;
- o agente ativo pode abrir e fechar sprints dentro do corte ativo quando isso não mudar a direção macro já fechada;
- o agente ativo pode puxar sozinho o próximo item `ready` de `docs/implementation/execution-backlog.md` quando `depende_do_operador = nao`;
- o operador deve ser acionado apenas para decisões de direção, como mudança de ontologia, promoção de tecnologia externa a baseline central, abertura de nova superfície principal ou alteração da prioridade macro do programa;
- a regra prática é simples: implementação dentro da direção fechada é autonomia do Codex; mudança de direção continua reservada ao operador.

## Estado atual do repositório

Hoje o repositório contém:

- baseline integrado entre orquestração, memória, governança, conhecimento, observabilidade e operação;
- `jarvis-console` como interface textual mínima do baseline;
- `memory-service` com histórico episódico, resumo contextual, estado mínimo de missão e continuidade relacionada inicial;
- `shared/memory_registry.py` como registry formal das 11 classes de memória, já conectado ao recovery default e ao compartilhamento com especialistas;
- `shared/mind_registry.py` como registry formal das 24 mentes canônicas, com suporte preferencial inicial no `cognitive-engine`;
- `observability-service` com trilha persistida, auditoria de fluxo e espelhamento agentic complementar;
- `evolution-lab` persistindo proposals e decisões `sandbox-only`;
- `tools/validate_baseline.py`, `tools/go_live_internal_checklist.py`, `tools/run_internal_pilot.py`, `tools/compare_orchestrator_paths.py`, `tools/evolution_from_pilot.py`, `tools/archive/close_stateful_runtime_cycle.py` e `tools/archive/close_alignment_cycle.py` operacionais;
- estudo tecnológico consolidado em `docs/architecture/technology-study.md`;
- sistema documental em duas camadas ativas para programa e sprint cycle;
- auditoria documental oficial `MB-151` em
  `docs/documentation/documentation-canonicality-audit-mb151.md`;
- mapa de backlinks e sincronizacao segura `MB-152` em
  `docs/documentation/documentation-backlink-map-mb152.md`, sem limpeza fisica
  de documentos.
- archive fisico conservador `MB-153` em
  `docs/documentation/documentation-cleanup-mb153.md`, limitado a historico de
  implementacao ja mapeado.
- mapa mestre de implementacao `MB-154` em
  `docs/implementation/implementation-master-map.md`, usado para derivar
  proximos lotes sem repriorizacao cega.

### Baseline materializado

Capacidades concretas já presentes no repositório:

- `orchestrator-service` coordenando o fluxo ponta a ponta do núcleo;
- `memory-service` com persistência útil, recuperação contextual e continuidade relacionada inicial;
- `knowledge/curated/domain_registry.json` com mapa canônico de domínios separado das rotas runtime ativas do ciclo;
- `governance-service` com decisões `allow`, `allow_with_conditions`, `block` e `defer_for_validation`;
- `knowledge-service` com corpus curado local e retrieval determinístico;
- `observability-service` com trilha persistida, auditoria de requests e espelhamento agentic complementar;
- `operational-service` com produção de artefatos textuais de baixo risco;
- `evolution-lab` comparando baseline e candidata em regime `sandbox-only`;
- `jarvis-console` como primeira superfície textual real do sistema.

## O que foi feito até aqui

Principais entregas já consolidadas:

- fechamento disciplinado do `v1` com baseline operacional e console mínimo;
- validação local e `controlled` com `PostgreSQL`;
- `internal pilot` executado e convertido em evidência operacional;
- fluxo opcional de `LangGraph` aberto no orquestrador;
- Sprint 1 do `pós-v1` concluída, com modelo mínimo de continuidade entre missões relacionadas;
- Sprint 2 concluída, com ranking determinístico entre missão ativa, loops abertos e missão relacionada;
- Sprint 3 concluída, com decisão explícita entre continuar, encerrar, reformular ou retomar continuidade relacionada;
- Sprint 4 concluída, com snapshot persistente de continuidade da sessão e síntese orientada a continuidade acima da missão atual;
- Sprint 5 concluída, com auditoria explícita da continuidade, sinais comparáveis no piloto e integração desses sinais ao laboratório sandbox;
- Sprint 6 concluída, com fechamento formal do primeiro ciclo do `pós-v1` e decisão explícita de promoção para `v1.5`;
- Sprint 1 do `v1.5` concluída, com checkpoint explícito de continuidade e estado recuperável por sessão;
- Sprint 2 do `v1.5` concluída, com replay explícito, retomada governada e ponto de recuperação rastreável por sessão;
- Sprint 3 do `v1.5` concluída, com pausa `HITL` persistente, resolução manual rastreável e retomada segura acima do checkpoint governado;
- Sprint 4 do `v1.5` concluída, com subfluxo stateful de continuidade absorvido parcialmente em `LangGraph` e sinal explícito de runtime no fluxo comparativo;
- Sprint 5 do `v1.5` concluída, com evals do runtime de continuidade, cenários de conflito e retomada manual no piloto e decisão `candidate_ready_for_eval_gate` para o recorte absorvido;
- Sprint 6 do `v1.5` concluída, com fechamento formal do ciclo, classificação do backlog e decisão explícita de promoção para `v2`;
- Sprint 1 do `v2` concluída, com contratos mínimos de convocação de especialistas, fronteiras explícitas de runtime e integração mínima no núcleo;
- Sprint 2 do `v2` concluída, com seleção governada de especialistas, handoff interno observável e contenção explícita quando a convocação viola fronteiras;
- Sprint 3 do `v2` concluída, com memória relacional compartilhada mediada pelo núcleo, contexto persistido por especialista e handoff enriquecido sem escrita direta fora do núcleo;
- Sprint 4 do `v2` concluída, com registry inicial de domínios do ciclo, rota canônica `software_development -> software_change_specialist` e execução explícita em `shadow mode`;
- Sprint 5 do `v2-alignment-cycle` concluída, com gates explícitos de aderência por eixo em `internal_pilot_report`, `compare_orchestrator_paths` e `evolution_from_pilot`.
- Documento-Mestre ampliado com referências arquiteturais oficiais por função.

## O que ainda falta

Pendências principais desta fase:

- manter os docs vivos refletindo o baseline soberano já absorvido no `v2`;
- tratar o lote `pre-v3 hardening` em `docs/implementation/execution-backlog.md` como concluido, sem reabrir `MB-024` a `MB-026` como fila pendente;
- manter `docs/implementation/pre-v3-protective-intelligence-foundation-cut.md` como estudo macro preservado, mas em estado `deferred`, sem tratar esse eixo como fila ativa;
- tratar `MB-032` a `MB-036` como baseline ja fechado, sem reabrir o mesmo lote por inercia local;
- tratar `MB-037` a `MB-040` como lote fechado, sem reabrir o mesmo trabalho por inercia local;
- continuar refinando criterios de saida por `workflow_profile`, uso soberano de memoria e profundidade da cadeia `mente -> dominio -> especialista` apenas quando isso justificar um novo lote real;
- repriorizar explicitamente a proxima frente antes de abrir novo item micro `ready`.

Regra de estudo externo no `v2`:

- entra apenas o estudo que ajude diretamente contratos de especialistas, handoffs internos, memória relacional, arbitragem soberana ou gates de aderência do ciclo;
- `OpenHands` e `PydanticAI` seguem como referências mais diretamente ligadas ao corte imediato;
- `Hermes Agent`, `Graphiti`, `Zep`, `LangGraph` e `OpenAI Agents SDK` entram apenas como apoio dirigido ao problema do ciclo;
- `computer use` amplo, voz oficial, memória profunda com `pgvector` como base canônica e assistente operacional amplo continuam fora do foco imediato.

## Próximos passos imediatos

Ordem recomendada:
1. preservar `MB-102` a `MB-125` como baseline fechado de superficies minimas, objetivos persistentes, utilidade operacional e absorcao tecnologica governada;
2. preservar `MB-126` a `MB-131` como baseline fechado de experiencia/reflexao pos-tarefa governada;
3. manter voz/realtime, web rica, API publica, gateway externo, memoria temporal rica, autoexecucao longa e substrate operacional amplo fora de fase;
4. preservar `MB-023` a `MB-026` como baseline fechado e `MB-027` a `MB-031` como `deferred`, sem reabrir `protective intelligence` por impulso;
5. manter historico regeneravel em `docs/archive/implementation/` e `tools/archive/` sem reexpandir a raiz do repositorio.

Atualização desta rodada:

- `MB-052` a `MB-056` permanecem fechados como lote anterior de maturacao adaptativa do nucleo;
- `MB-057` a `MB-061` foram concluidos e fecharam o lote de intervencao adaptativa governada do nucleo;
- `adaptive_intervention_*` agora existe como contrato soberano do runtime, evidenciado em `planning`, `orchestrator`, `observability`, piloto, comparadores, `evolution-lab` e verificadores de release;
- `MB-062` ja foi concluido e abriu o novo lote de prioridade soberana por workflow, fazendo `structured_analysis`, `strategy`, `software_change`, `governance`, `decision_risk` e `operational_readiness` deixarem de compartilhar a mesma precedencia fixa entre revisao de memoria e reavaliacao especializada;
- `MB-063` agora tambem foi concluido: `observability-service`, `internal_pilot_report`, `compare_orchestrator_paths.py` e `verify_release_signal_baseline.py` passaram a publicar `adaptive_intervention_policy_status`, distinguindo `policy_aligned`, `mandatory_override` e `attention_required`;
- `MB-064` a `MB-066` agora tambem foram concluidos: `synthesis` e `response_synthesized` passaram a expor a prioridade do workflow com checkpoint/gate preservado, enquanto `evolution-lab`, `evolution_from_pilot.py` e comparadores promovem a politica de intervencao a criterio formal de refinamento;
- `MB-067` a `MB-071` tambem foram concluidos e fecharam o lote de decisao soberana de capacidades, ferramentas e handoffs bounded;
- `MB-072` a `MB-076` agora tambem foram concluidos: `memory-service`, `planning`, `orchestrator`, `observability`, piloto, comparadores, `evolution-lab` e verificadores de release passaram a tratar `memory_maintenance_*`, compaction e recall cross-session como baseline auditavel e refinavel do runtime;
- `MB-077` a `MB-081` agora tambem foram concluidos e fecharam o lote do nucleo para arbitragem mais declarativa de `mente -> dominio -> especialista`, derivado de `SG-005`;
- `MB-077` agora foi concluido: `mind_domain_specialist_contract_*` passou a existir na ultima milha de `cognitive`, `specialist`, `planning`, `synthesis` e `orchestrator`, distinguindo cadeia autoritativa, override bounded e fallback governado no runtime principal;
- `MB-078` e `MB-079` agora tambem foram concluidos: consumo final, fallback governado e evidencia auditavel da arbitragem `mind_domain_specialist` ja fazem parte do baseline;
- `MB-080` e `MB-081` agora tambem foram concluidos: `evolution-lab`, `evolution_from_pilot`, comparadores e verificadores de release passaram a tratar efetividade e mismatch da arbitragem declarativa como insumo formal de `refinement_vectors`, `evaluation_matrix` e leitura de release;
- `MB-082` a `MB-086` agora foram concluidos e fecharam o lote do nucleo para
  identidade, missao e politica por request, derivado de `SG-006`;
- `request_identity_policy` agora ja existe como contrato soberano do runtime,
  com evidencia auditavel, uso evolutivo e leitura de release integrados ao
  baseline;
- `MB-087` a `MB-091` agora tambem foram concluidos e fecharam o lote de evals
  expandidas e lane controlada da Onda 2, derivado de `EV-002` + `EV-004`;
- `observability`, piloto, comparadores, `evolution-lab`, verificadores de
  release e fechadores regeneraveis agora tratam `expanded_eval_*`,
  `surface_axis_*`, `ecosystem_state_*`, `experiment_lane_*`,
  `experiment_exit_*` e `promotion_readiness` como baseline comparativo
  controlado do nucleo;
- a rodada seguinte recuperou o gate global: `planning-engine` deixou de promover `specialist_reevaluation` a validacao humana no plano refinado, `shared/domain_registry.py` voltou a preservar `workflow_steps`, `workflow_checkpoints` e `workflow_decision_points` em rotas promovidas, e `python tools/engineering_gate.py --mode standard` agora fecha sem falhas;
- `documento_mestre_jarvis.md`, `docs/roadmap/programa-ate-v3.md` e `docs/implementation/v2-adherence-snapshot.md` agora deixam mais explicito que LLMs e runtimes agentic entram como substrato subordinado ao nucleo, que multiplas superficies expõem a mesma entidade e que o horizonte do `v3` inclui estado operacional mais rico do ecossistema;
- `protective intelligence` segue preservada em `deferred`, e a matriz de readiness da Onda 2 continua apenas como insumo controlado do proximo refinamento do nucleo.

## Riscos e bloqueios

- o `pós-v1` não deve reabrir o baseline do `v1` sem necessidade real;
- `pgvector`, memória semântica profunda, web, voz e especialistas amplos continuam fora do caminho crítico do ciclo atual;
- o fluxo opcional de `LangGraph` continua dependente do extra `.[langgraph]`, mesmo após a absorção parcial do subfluxo stateful;
- o maior risco atual não é estabilidade local; é abrir especialistas cedo demais sem contratos, memória relacional e governança suficientes.

## Arquivos relevantes

- `documento_mestre_jarvis.md`
- `README.md`
- `HANDOFF.md`
- `CHANGELOG.md`
- `docs/implementation/unified-gap-and-absorption-backlog.md`
- `docs/roadmap/programa-ate-v3.md`
- `docs/archive/implementation/v2-domain-consumers-and-workflows-cut.md`
- `docs/archive/implementation/v2-memory-gap-evidence-cut.md`
- `docs/archive/implementation/v2-memory-gap-evidence-protocol.md`
- `docs/archive/implementation/v2-memory-gap-baseline-evidence.md`
- `docs/archive/implementation/v2-memory-gap-decision.md`
- `docs/archive/implementation/v2-memory-gap-evidence-cut-closure.md`
- `docs/archive/implementation/v2-native-memory-scope-hardening-cut.md`
- `docs/documentation/matriz-de-aderencia-mestre.md`
- `docs/architecture/technology-study.md`
- `docs/architecture/turboquant-review.md`
- `docs/archive/implementation/`
- `docs/operations/v1-operational-baseline.md`
- `services/orchestrator-service/src/orchestrator_service/service.py`
- `services/memory-service/src/memory_service/service.py`
- `services/memory-service/src/memory_service/repository.py`
- `services/observability-service/src/observability_service/service.py`
- `engines/planning-engine/src/planning_engine/engine.py`
- `tools/run_internal_pilot.py`
- `tools/compare_orchestrator_paths.py`
- `tools/evolution_from_pilot.py`

## Como retomar

Leitura mínima para qualquer novo agente:

1. `HANDOFF.md`
2. `documento_mestre_jarvis.md`
3. `docs/roadmap/programa-ate-v3.md`
4. `docs/implementation/unified-gap-and-absorption-backlog.md`
5. `docs/archive/implementation/v1-5-cycle-closure.md`
6. `docs/archive/implementation/v2-cycle-closure.md`
7. `docs/archive/implementation/v2-alignment-cycle.md`
8. `docs/archive/implementation/v2-sovereign-alignment-cut.md`
9. `docs/architecture/technology-study.md`
10. `docs/architecture/turboquant-review.md`


## Visão de absorção tecnológica

Leitura de longo prazo desta fase e das próximas:

- o JARVIS deve evoluir como sistema cognitivo soberano capaz de absorver o melhor do ecossistema sem virar uma colagem de frameworks;
- a absorção tecnológica deve continuar subordinada ao núcleo, à memória canônica, à governança e à síntese própria do sistema;
- o objetivo não é terceirizar o cérebro do JARVIS, e sim incorporar valor arquitetural por função clara.

Fluxo longo de absorção tecnológica governada:

1. radar contínuo do ecossistema;
2. classificação arquitetural por eixo do sistema;
3. registro em memória evolutiva;
4. sandbox, benchmark ou fluxo experimental;
5. promoção governada por evidência.

Leitura correta por famílias de referência:

- `LangGraph`: fluxo stateful, checkpoints, replay e handoffs coordenados;
- `Hermes Agent`: runtime persistente, memória viva, continuidade operacional e skills;
- `Graphiti` e `Zep`: memória relacional, temporal e contextual;
- `DSPy / MIPROv2`, `TextGrad`, `AFlow`, `EvoAgentX`, `SEAL` e `Darwin Gödel Machine`: autoaperfeiçoamento, otimização e evolução governada.

Regra de disciplina:

- estudo externo não bloqueia a implementação principal;
- nenhuma tecnologia externa vira dependência central sem decisão arquitetural formal;
- toda absorção deve ser reversível, traduzida para os contratos do JARVIS e compatível com a soberania do núcleo.

## Política oficial de engenharia

A partir desta rodada, a referência oficial de boas práticas do repositório passa a ser:

- `docs/documentation/engineering-constitution.md`
- `AGENTS.md`
- `tools/engineering_gate.py`

Leitura correta:

- robustez, segurança, reversibilidade e auditabilidade deixam de ser só intenção e passam a ser política explícita;
- toda mudança relevante deve passar por contrato, teste, observabilidade e documentação;
- qualquer agente implementador deve seguir `AGENTS.md` e rodar o gate adequado antes de tratar a rodada como fechada.

Gate mínimo oficial:

```powershell
python tools/engineering_gate.py --mode standard
```

## Regra de linguagem

- documentação, visão e texto voltado a operador podem permanecer em português;
- contratos técnicos, eventos, payloads, status e novos ids de runtime devem convergir para inglês;
- ontologias canônicas derivadas do Documento-Mestre podem permanecer em português enquanto camada semântica;
- ids legados em português não devem ser expandidos por conveniência local.

## Atualizacao 2026-03-31

- specialist types do runtime seguem usando ids canonicos em ingles, com compatibilidade curta para labels legados em portugues;
- o corte de prova de lacuna de memoria multicamada foi formalmente encerrado;
- Sprint 2 permanece concluida com workflows compostos auditaveis no runtime;
- Sprint 3 foi concluida com benchmark governado por familia e matriz regeneravel em `docs/archive/implementation/v2-governed-benchmark-matrix.md`;
- `AutoGPT Platform`, `Mastra` e `Mem0` foram formalizadas como candidatas de `benchmark_now`;
- `LangGraph`, `OpenAI Agents SDK`, `CrewAI`, `Microsoft Agent Framework`, `OpenClaw`, `Hermes Agent`, `Manus`, `Letta / MemGPT`, `Zep` e `Graphiti` passaram a compor o `reference_envelope` do recorte;
- a Sprint 4 foi concluida com `tools/verify_active_cut_baseline.py` como verificador regeneravel do baseline do corte ativo;
- `tools/archive/close_domain_consumers_and_workflows_cut.py` passou a fechar o corte em `.jarvis_runtime/v2_domain_consumers_and_workflows_cut/`;
- a Sprint 1 do novo corte foi concluida com `docs/archive/implementation/v2-memory-gap-evidence-protocol.md` como protocolo regeneravel das hipoteses de lacuna do baseline atual;
- a Sprint 2 do novo corte foi concluida com `docs/archive/implementation/v2-memory-gap-baseline-evidence.md` como leitura local por escopo do baseline atual;
- a Sprint 3 do novo corte foi concluida com `docs/archive/implementation/v2-memory-gap-decision.md` como decisao formal de `manter_fechado`, preservando `Mem0` em `absorver_depois`;
- a Sprint 4 do recorte foi concluida com `docs/archive/implementation/v2-memory-gap-evidence-cut-closure.md` como fechamento formal do corte e recomendacao explicita do proximo recorte nativo;
- o baseline agora esta lido assim: conversa, sessao e missao permanecem suficientes; usuario e shared specialist memory sustentam lacuna parcial; organization scope continua apenas forma futura;
- o novo corte ativo passa a ser `v2-native-memory-scope-hardening-cut`, focado em endurecimento nativo de user scope e contexto recorrente de especialistas.
- a Sprint 1 do `v2-native-memory-scope-hardening-cut` foi concluida com snapshot nativo de `user scope`, recovery default desse escopo quando houver `user_id` e sinais minimos em observabilidade.
- a Sprint 2 do `v2-native-memory-scope-hardening-cut` foi concluida com contexto recorrente nativo por especialista promovido, ainda `through_core_only`, com telemetria de recorrencia no handoff e na observabilidade.
- a Sprint 3 do `v2-native-memory-scope-hardening-cut` foi concluida com no-go explicito de `organization scope`, publicado no runtime de memoria e resumido na observabilidade.
- a Sprint 2 foi concluida com `docs/archive/implementation/v2-governed-benchmark-scenario-specs.md` como artefato regeneravel de scenario specs e fronteiras sandbox;
- a Sprint 3 foi concluida com `docs/archive/implementation/v2-governed-benchmark-decisions.md` como decisao formal por tecnologia e racional curto contra o baseline do JARVIS;
- a Sprint 4 do corte anterior foi concluida com `docs/archive/implementation/v2-governed-benchmark-execution-cut-closure.md` como fechamento humano do recorte e `tools/archive/close_governed_benchmark_execution_cut.py` como fechador regeneravel;
- a Sprint 4 do `v2-native-memory-scope-hardening-cut` foi concluida com fechamento formal regeneravel em `docs/archive/implementation/v2-native-memory-scope-hardening-cut-closure.md`;
- o recorte estrutural `v2-repository-hygiene-and-tools-review-cut` foi concluido com limpeza segura da superficie ativa de `docs/` e `tools/`;
- a Sprint 1 desse corte foi concluida com inventario regeneravel em `docs/archive/implementation/v2-repository-hygiene-inventory.md`;
- a Sprint 2 desse corte foi concluida com decisao regeneravel de classificacao dos docs ativos em `docs/archive/implementation/v2-repository-hygiene-doc-decisions.md`;
- a Sprint 3 desse corte foi concluida com decisao regeneravel de classificacao dos entrypoints da raiz de `tools/` em `docs/archive/implementation/v2-repository-hygiene-tool-decisions.md`;
- a Sprint 4 desse corte foi concluida com migracao dos `archive candidates` e fechamento formal em `docs/archive/implementation/v2-repository-hygiene-and-tools-review-cut-closure.md`;
- a proxima frente imediata passa a ser a selecao disciplinada do proximo recorte funcional, sem reabrir ruido estrutural.
- a camada de revisao profunda de repositorio para tecnologias externas foi formalizada em `docs/architecture/technology-repository-review-framework.md`, com primeira aplicacao em `docs/architecture/mem0-repository-review.md`; ela apoia decisao arquitetural, mas nao altera a prioridade funcional do backlog.
