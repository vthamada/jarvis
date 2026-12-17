# Operação local de agentes persistentes e grupos

Plano: [recorte2026-10-24](../implementation/persistent-agents-and-groups-plan-2026-10-24.md).
Fundação, bindings, opções de geração e projeção conversacional verificadas:
standard qwen-options-standard-20261025-02,12263passed/124skipped/zero falhas.
Qualidade real segue reprovada; aprovação estrutural não prova memória útil com Qwen.

## Extensão de modelo, papel e comunicação

Opt-in do host: collaboration_for aceita model_bindings (alias →
ModelToolLoopConfig) e include_agent_memory. Sem registry, a composição anterior
permanece inerte. Com registry, alias desconhecido recusa antes de claim; não há
fallback para outro modelo ou resposta estática publicada como agente aplicado.
Configuração por chamada fica em contexto isolado, sem alterar o provider global.
Metadata pública, mensagens ou papel não escolhem endpoint, ferramentas ou grants.

Papel, restrições e resultado esperado orientam o modelo como dados delimitados
e sem autoridade; não são novas instruções de sistema nem enforcement de conteúdo.
O Core continua autorizando cada leitura e publicando apenas sua síntese canônica.
profile_role_applied/model_ref_resolved comprovam projeção/configuração do loop,
não obediência do modelo, pesos locais verificados ou qualidade da resposta.

### Perfil explícito de geração local — 2026-10-25

Provider e CLI de colaboração aceitam temperature, top_p e max_tokens opcionais
do host. None/default omite o campo, sem inventar defaults nem alterar o wire
legado. Limites locais: números finitos0..2/0..1 e inteiro1..4096; bool, NaN,
campos arbitrários e drift de tipo/configuração recusam. Perfil ou texto recebido
não escolhem esses parâmetros. O transporte continua loopback, sem autenticação.

Acrescentar aos argumentos da execução configurada, antes do comando run:

```powershell
--temperature 0.7 --top-p 0.8 --max-tokens 512
```

São opções por invocação da CLI, comuns aos aliases dessa execução; Python pode
compor ports independentes por agente. Não são flags de login, autorização ou
garantia de suporte pelo modelo. max_tokens solicita limite de geração ao backend;
o servidor pode ignorá-lo. O provider não atesta cumprimento pelo backend nem
pesos. Esse hint não substitui max_output_chars nem aumenta120s do Core. finish_reason=length continua
falhando fechado, com texto vazio; não reparar JSON, aceitar parcial ou retentar.

No perfil estruturado, sugestão nativa finalize após cobertura completa seleciona
somente o schema final. Catálogo, observações e contadores devem ser coerentes;
query/relatório não selecionam fase. Isso estreita um hint de geração, não muda
allowed_response_kinds/grants do Core: servidor pode ignorá-lo e ainda será
validado pelas regras nativas. Não embutir marcador esperado no schema.

Motivação observada: os payloads anteriores omitiam opções. O adaptador
[Ollama v0.40.10](https://github.com/ollama/ollama/blob/v0.40.10/openai/openai.go#L702)
aplica1.0/1.0 quando ausentes, diferentes dos0.7/0.8 publicados para
[este Qwen](https://ollama.com/library/qwen3:4b-instruct/blobs/0914c7781e00).
Isso comprova diferença de configuração, não a causa da omissão de formato ou
timeout. Perfil explícito e final-only são tratamento composto; ganho causal
isolado não foi demonstrado. Não alterar os resultados/grader dos ensaios anteriores.

Verificação integrada root das mudanças:291passed/0failed/0errors/0skipped,
152,694s JUnit; cobre CLI/TCP/Core/SQLite, memória, controle, truncamento e mutação.
Nova campanha semântica privada PT-BR iniciada após esses testes, sem executar
gate pesado ao mesmo tempo. Novo teto12, prazo120s por tarefa, nenhuma chamada
de aquecimento/retry/conta/API paga, revisão Root por fase. Gate global desta
versão final aprovado conforme registro abaixo. Resultado dessa campanha
semantic-memory-options-qwen-20261025-01: seed passou em80,856611s, mas segunda
interação expirou em120,026029s;6tentativas/5concluídas, sem controle/handoff.
Ela recebeu a query histórica correta, porém a resposta histórica era2701chars
de boilerplate/aviso, sem a análise anterior.33artefatos e11digests antes/depois
foram confirmados por auditoria read-only; não há recall comprovado.

Correção posterior separa projeção conversacional de planejamento: o mesmo
registro real3543chars gera577chars de análise+label, em vez da antiga projeção
2701chars. Canon/grupo/export permanecem exatos, sem reescrever o histórico.
57testes Core/55,958s e bateria integrada root315testes/106,023s passaram,
zero falhas/erros/skips. Revisão independente não encontrou bypass; dados
históricos não satisfazem citações atuais. Nova campanha completa a partir do
zero parou por timeout no seed,3tentativas/2concluídas, sem testar a segunda
interação: não atribuir melhora de prazo à projeção ainda não exercitada ali.

Teste estrito separado strict-seed-options-qwen-20261025-01: mesma pergunta,
fontes/preparação/corpus9024e8fb e grader originais, teto novo4, sem fases extras.
3tentativas concluídas,2025/167tokens, duas fontes e final canônica exata;
layout/label continuam reprovados. Fatos12/180 corretos, sem label na resposta
bruta; o check numérico depende do parser de layout. Nenhum repair/retry/rescore.
Não considerar formato resolvido por opções ou pelo hint final-only.

Próxima prova local preparada: aproveitar somente o seed REAL já aceito da
primeira campanha, em duas cópias quiescentes, com NOVOS task IDs. A pergunta
seguinte e o controle são idênticos; apenas a memória opt-in difere. Nenhuma
tarefa running é retomada, nenhuma semente é fabricada e o original é somente
lido. Teto novo8/4por tarefa, mesmo120s, revisão Root por fase.

Resultado semantic-memory-seeded-followup-qwen-20261025-01:3inferências completas,
duas fontes atuais e término do loop em90,175974s; helper90,969s. Marcador somente
na query histórica e análise anterior577chars chegaram intactos. A resposta citou
o próprio marcador dentro de uma negação de sua presença e afirmou que a lacuna
persistia, enquanto ambas as fontes atuais diziam fixed. Root REJECT conforme
critérios fixados, sem controle nem outro ensaio. Token presente não prova recall.
Auditoria confirmou2820/256tokens declarados, sete hashes originais e13de fontes,
canon/clones exatos, três chamadas NOVAS (não somar três eventos copiados do seed).
Tempo dentro do prazo neste caso não demonstra latência estável ou conversa fluída.

Prova híbrida OAuth posterior autorizada: modelo atual gpt-6.1-sol, mesmo agente
e seed Qwen, binding do host explicitamente trocado, nenhum fallback. Um refresh
da sessão expirada preservou o perfil; catálogo/seleção passaram. Primeira
tentativa/POST200 sem Content-Type foi recusada antes SSE;0inferências aceitas,
zero leitura/dispatch, taskrunning/semreply e fallback canônico. Parada no primeiro
erro, nenhum controle, retry, API paga ou uso do saldo5. Não é falha de recall do
GPT: sua resposta não chegou ao estágio de análise. [Aceite OAuth](real-oauth-acceptance.md).

Gate qwen-options-standard-20261025-01 registrou uma expectativa antiga de schema
UNION no teste de memória TCP após cobertura completa. Reproduzida isoladamente;
run interrompido, log retido, sem aprovação global. Somente a expectativa do hint
passou a FINAL-only; allowed_response_kinds do Core continua UNION e todos os
demais asserts foram preservados.29testes passaram. Novo standard integral25-02
aprovado:12387casos/12263passed/124skipped/0failed/0errors,1468,292s JUnit,exit0.
Freeze04/35arquivos e conjunto conferidos após execução sem drift. Nenhuma mudança
de runtime durante o gate; atualizações seguintes são apenas documentos humanos.
Skips deste Windows não validam plataformas/perfis não exercitados. Nenhuma
capability de conversa útil foi promovida pelas contagens.

handoff recebe apenas pai concluído, destinatário e nova tarefa: infere grupo e
remetente do pai. Seu recibo nativo e mensagem são revalidados. Ao executar o
destinatário configurado, a final canônica exata do pai entra como peer_context
não confiável; não substitui leituras/citações atuais. Mais de4000caracteres ou
conteúdo reconhecidamente sensível recusa antes do claim, sem truncar.

Memória opt-in: até3pares/4000caracteres de tarefas concluídas do mesmo
owner/grupo/destinatário, revalidados na memória canônica. Não se mistura
histórico de outro agente/grupo, resumos derivados ou mensagens humanas arbitrárias.
Projeção histórica mantém a query e leva apenas a análise anterior do renderer
nativo de tool-loop, com rótulo explícito de dado conversacional não confiável.
Recibos, anexo literal e contador nativo são revalidados; delimitadores ambíguos
ou cauda incompatível recusam antes do claim. Não há boilerplate, citações ou
recursos antigos como observações atuais. Planejamento continua usando sua
projeção conservadora, sem análise gerada. Pares sensíveis/oversize ficam de fora,
não são truncados. Turno legado sem análise usa placeholder descritivo, não uma
resposta inventada. A memória canônica completa permanece intacta.
Sessão por tarefa continua estável; replay concluído não requer registry/modelo.
Histórico segue a ordem de criação das tarefas concluídas, não a ordem de término.
Sem registry, solicitar include_agent_memory recusa em vez de ignorar a opção.
Ancestrais precisam estar concluídos e íntegros antes do claim e novamente antes
da publicação, inclusive no modo sem modelo; criar um filho não o torna elegível.

Exemplo de composição local explícita, com modelos já instalados e relatórios
selecionados pelo operador (substitua os caminhos privados). Execute primeiro
o [fluxo mínimo](#fluxo-mínimo) para criar os três perfis e o grupo.
Grupos antigos de dois membros não recebem um terceiro membro nesta versão;
para essa jornada, crie outro grupo com três membros desde o início.

```powershell
$jarvisModelArgs = @('--model-binding', 'default=qwen3:4b-instruct', '--endpoint', 'http://127.0.0.1:11434/v1/chat/completions', '--report', 'documentation=C:\private\documentation.txt', '--report', 'observability=C:\private\observability.txt', '--acknowledge-upstream-egress', '--include-agent-memory')
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs delegate --task-id review-model-1 --group-id project --from-agent-id research --to-agent-id review --task 'Compare documentation and observability pilot reports.'
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs @jarvisModelArgs --include-content run --task-id review-model-1 --allow-core-turn
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs grant --from-agent-id review --to-agent-id writer
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs handoff --task-id write-model-1 --parent-task-id review-model-1 --to-agent-id writer --task 'Compare documentation and observability pilot reports and review the received findings.'
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs @jarvisModelArgs --include-content run --task-id write-model-1 --allow-core-turn
```

O perfil destinatário deve ter model_ref=default. Para handoff, writer precisa estar
no grupo e review→writer autorizado; grant/ciclos/limites anteriores continuam.
Uma tarefa já concluída só faz replay; bindings novos não a executam novamente
nem transformam uma resposta nativa anterior em resposta de modelo. Por isso o
exemplo cria review-model-1 com ID novo, separado de review-1 da fundação.
Até8aliases e3relatórios por invocação; --binding-endpoint REF=URL permite destino
numérico loopback por alias, com --endpoint como fallback. Matriz completa permite
omitir o fallback. Registry Python também aceita configs independentes por alias.
Loopback pode encaminhar prompts para nuvem:
acknowledge-upstream-egress é obrigatório, não atesta pesos privados. Não há
login, download, aquecimento, retry, fallback pago ou descoberta automática.
Cada tarefa tem limite de até4inferências/3leituras e120s; não é um orçamento
global de grupo. O ensaio local tem teto próprio compartilhado.

Isto é encaminhamento executado explicitamente pelo host, não conversação
autônoma, scheduler, agentes disparando agentes ou execução paralela de grupo.
Não há novos grupos Web ou autenticação multiusuário nesta extensão.

### Protocolo por alias local — 2026-10-29

--binding-protocol REF=MODE é repetível e aceito apenas no run configurado.
REF é alias de --model-binding, não ID do agente. MODE é exatamente
structured_json, native_tools ou hermes_replay. Omitir preserva modo global
legado (--native-tool-calls, --hermes-context ou JSON estruturado).
Exemplo de configuração, não prova com modelos reais:

~~~powershell
--model-binding structured=MODEL_A --model-binding native=MODEL_B --model-binding replay=MODEL_C --binding-protocol native=native_tools --binding-protocol replay=hermes_replay
~~~

Destinos, relatórios, consentimento e --allow-core-turn continuam necessários.
Alias desconhecido/duplicado, protocolo inválido ou incompatibilidade recusa toda
a matriz antes de Core/rede/SQLite. Native com --grounded-recall ou
--bound-tool-progress é proibido, mesmo se o alias não for executado.
Overrides não resgatam conflitos globais. Relatórios/opções de geração/recall/
progresso são comuns à invocação, não suporte por alias para tudo.
Sem descoberta, tradução automática de falha, repair, retry ou fallback.
Metadata marca binding_protocols_requested/binding_protocol_override_count,
sem anunciar protocolo global único numa matriz explicitamente mista.
175testes focados+88regressões passaram, incluindo três peers HTTP, modelos
distintos por alias, citações exatas, SQLite e replay sem novas chamadas.
A primeira asserção da fixture confundia literal escapado e texto bruto: corrigida
com decodificação existente, sem relaxar produção. Peers não são modelos reais ou
prova semântica. Gate amplo terminou pytest sem falhas, mas inválido por5fontes
alteradas. Gate standard final finish-standard-20261029-01 depois aprovado:
12989passed/124skipped,zero falhas/erros,998fontes sem drift. Nova prova OAuth
parou no primeiro POST200 sem Content-Type: não homologou conversa/memória.

Limitação de conversa observada sem modelo: a pergunta de handoff contendo
“explain what changed” aciona risk_marker=change, produz allow_with_conditions e
o preflight generativo exige allow, recusando scope_denied antes de inferir.
O plano permaneceu analysis/core_guidance_only sem validação humana requerida;
não é seleção incorreta do modelo nem falha de transporte. Guardas não foram
relaxadas. O ensaio usa a comparação original aceita, com revisão indicada no
papel e peer_context; não comprova conversa natural ampla ou entendimento de
todas as formulações equivalentes. A recusa original permanece como contraexemplo.

## Prova local da extensão

Runner: evals/operator_tasks/collaboration_local_experiment.py. O preflight
lexical não consulta arquivos/servidor, não cria runtime nem infere:

```powershell
python -m evals.operator_tasks.collaboration_local_experiment --runtime-dir C:\private\new-collaboration-proof
```

Para executar, são exigidos --execute --authorized-local
--acknowledge-upstream-egress e um diretório novo fora do repositório/OneDrive.
Modelo já instalado: qwen3:4b-instruct; nenhum download/start/login automático.
Teto global16tentativas contando falhas pré-transporte, zero aquecimento/retry;
parada na primeira falha de execução ou aceite. Slots não usados não são retry.

Seed12itens/180ms/preferência, segunda interação13itens/170ms após reinício e
controle idêntico sem histórico usam o corpus/grader Hermes existente intacto.
Somente após as três fases aprovadas há handoff ao terceiro agente: final exata
do seed como dado não confiável, duas fontes atuais,13/170na análise, export/final
exatos e zero dispatch. Esse quarto aceite prova entrega e leitura atual, não
causalidade semântica do raciocínio sobre o colega ou superioridade sobre Hermes.
Memória/control/handoff partem de clones quiescentes idênticos dos bancos seed.

Auditoria privada guarda SHA256 e conteúdo sintético de payload, corpo HTTP
decodificado e message.content sem alterar resposta. Guarda presença do label,
pares históricos e hash do peer por chamada. Wrapper é injected_transport;
actual_http_attempts conta tentativas reais do transporte. Nem esse metadado
nem localhost atestam pesos locais/ausência de upstream. Replay nativo auditado
anexa eventos; apenas export_conversation é leitura sem mutação.

Verificação root do runner:24testes verdes, incluindo fluxo TCP/Core/SQLite com
12inferências roteirizadas e parada por layout inválido, em20,866s JUnit. Contraexemplo
da frase “what changed” permanece teste negativo com zero inferência/publicação.
Bateria root das demais frentes:443passed/0falhas/0erros/0skips,421,206s no JUnit
collaboration-model-integrated-02.xml; runner em collaboration-model-lab-root-01.xml.
Inclui CLI pública com dois modelos distintos no wire, papel exato, reinício,
memória e controle sem histórico. Revisão cruzada reproduziu e corrigiu publicação
legada antes de recusar pai pendente; ancestrais agora são verificados antes claim,
publicação e replay. Casos com avô corrompido e alteração do pai durante o Core
cobrem ambos os modos. Suíte Core final35testes verdes; store79testes verdes.

24arquivos de código/configuração congelados em collaboration-model-freeze-20261024-01.json;
conjunto/hashes revalidados antes do primeiro gate. Primeiro standard, log
collaboration-model-standard-20261024-01.log, interrompido pelo executor perto
de53%, sem JUnit final ou falha de teste registrada; não é aprovação. Sem Python
remanescente e com os24hashes iguais, foi iniciada execução nova via supervisor
nativo one-shot, com log collaboration-model-standard-20261025-01.log e código
de saída em .result.json, sem depender da sessão descartável do terminal.
Esse segundo standard concluiu com12126passed/1failed/124skipped/0errors,
3610,775s JUnit. Falha: teste de framing com milhares de escritas de um byte
excedeu seu orçamento2s (result.status=timed_out). Não houve defeito de decoder
comprovado. Seis sondagens privadas sem conexão são inconclusivas e não explicam
essa falha. O caso isolado passou, sem reclassificar a execução global.

Correção restrita à fixture positiva: orçamento explícito8s, sem alterar
transporte, provider ou deadline de produção. Novos casos enviam o mesmo frame
válido lentamente: orçamento2s exige timeout sem texto;8s exige texto UTF-8 exato.
Arquivo completo18passed/0failed/0errors/0skipped,15,479s JUnit. Revisão cruzada
confirmou a preservação dos fences/deadlines. Freeze25-01 contém25arquivos e
nova execução integral standard25-02 terminou exit0:12253casos,12129passed/
124skipped/0failed/0errors,2603,976s JUnit. Os25hashes/conjunto conferidos depois
da execução são idênticos. Mudanças posteriores exigem novo gate.

### Prova estrita com perfil/modelo — encerrada em 2026-10-25

Campanha collaboration-model-qwen-20261025-01:3inferências/3tentativas HTTP,
sem aquecimento/retry/OAuth/API paga. Seed concluiu em91,031s,2025/156tokens de
entrada/saída; custo não informado. Duas leituras governadas, zero dispatch,
um turno canônico e uma resposta do agente research, exatos após restart/export.
Binding/papel chegaram ao wire; isso não prova obediência. Qwen retornou12itens,
p95180ms e duas citações corretas, mas omitiu label/formato/preferência solicitados
já em message.content original do Ollama. Resultado estrito reprovado mantido;
o check numérico depende do parser de layout. Memória, controle e handoff não
executaram. Auditoria independente confirmou21artefatos sem alteração.

O processo que escuta11434 é ollama.exe; servidor declarou versão0.40.10 e modelo
qwen3:4b-instruct com digest0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0.
Esses metadados não autenticam pesos nem comprovam ausência de upstream.

Uma prova semântica PT-BR separada foi preparada e iniciada, com novo teto12
inferências, quatro fases e revisão Root entre elas. Ela avalia fatos úteis,
recordação afirmativa na segunda interação e desconhecimento no controle;
aceita números por extenso, mas não corrige resposta nem altera o grader estrito.
Handoff prova entrega canônica do peer e leitura atual, não benefício causal.
Ensaio semantic-memory-qwen-20261025-01 encerrado Partial no seed:3tentativas
HTTP,2inferências concluídas, terceira timed_out dentro do orçamento nativo de
120s por tarefa. Core recusou publicar o resultado; nenhuma fase chegou à revisão
Root. Memória/controle/handoff não executaram. Sem retry ou uso do saldo restante.
Auditoria independente read-only confirmou16artefatos estáveis, duas observações
com hashes corretos e deadline_exceeded após120,044s. A tarefa permanece running
(incerta), sem reply/request/response de colaboração e sem mensagem no grupo.
Existe um turno canônico de fallback, sem análise gerada; não confundir com final
útil publicada pelo agente nem apagar esse registro para possibilitar retry.
Nenhuma prova nova de recordação útil com Qwen real; modelo/papel e comunicação
estão implementados, mas qualidade conversacional continua lacuna prioritária.
Somadas as duas campanhas independentes desta extensão:6tentativas HTTP, sem
aquecer, trocar modelo, renovar conta ou usar API paga. Não confundir com o piloto
histórico da fundação descrito ao final deste documento.

## O que esta versão faz

Perfis, grupos privados do operador, mensagens humanas, grants entre agentes e
tarefas são mantidos no SQLite canônico do MemoryService. A CLI permite inspecionar
e executar uma delegação explicitamente pelo Core e publicar sua resposta final
com autoria do agente destinatário. Nenhum bot é um novo processo permanente.

Na composição sem registry, role/model_ref não são aplicados como prompt ou
seleção de modelo; constraints/expecting são contexto inerte, não mecanismos de
enforcement adicionais. run envia a task exata ao Core em assist_only, sem escopo
operacional. Nesta composição CLI não há provider/modelo configurado. Uma resposta
nativa determinística não comprova agente LLM especializado ou tarefa real útil.

Não há ainda chats individuais de agente, grupos Web, múltiplas pessoas,
roteamento por menções, scheduler ou execução paralela automática. Cada tarefa
tem sessão própria; memória entre tarefas depende da extensão opt-in descrita acima.

## Caminho e autorização

Use um diretório privado absoluto fora do repositório. A CLI fixa o principal em
user://local_operator; não aceita owner ou speaker arbitrários. authorized-local
é consentimento local, não autenticação de pessoa, sessão OAuth ou autorização
para ações externas. Não exponha esse módulo como serviço multiusuário.

```powershell
$jarvisCollaborationRuntime = Join-Path $env:LOCALAPPDATA 'JarvisPrivate\collaboration'
$jarvisCollaborationArgs = @('--runtime-dir', $jarvisCollaborationRuntime, '--authorized-local')
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs --help
```

Sem authorized-local, sem allow-core-turn em run ou com runtime dentro do checkout,
a CLI recusa antes de construir o Core. Erros não repetem argumentos privados.
Conteúdo é omitido por padrão; include-content é opt-in. Claim tokens nunca são
retornados pela superfície CLI. Metadados como nomes/títulos continuam visíveis.

## Fluxo mínimo

```powershell
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs create-agent --agent-id research --name Pesquisador --role 'Preparar fontes selecionadas'
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs create-agent --agent-id review --name Revisor --role 'Revisar evidencias'
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs create-agent --agent-id writer --name Redator --role 'Revisar os achados recebidos e produzir uma sintese'
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs create-group --group-id project --title Projeto --agents research review writer
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs post --group-id project --message-id kickoff --content 'Revisar os relatorios do piloto'
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs grant --from-agent-id research --to-agent-id review
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs delegate --task-id review-1 --group-id project --from-agent-id research --to-agent-id review --task 'Compare documentation and observability pilot reports.'
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs --include-content run --task-id review-1 --allow-core-turn
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs --include-content messages --group-id project
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs tasks --group-id project
python -m apps.jarvis_console.collaboration_cli @jarvisCollaborationArgs events --group-id project
```

Repetir o mesmo ID com valores exatos não duplica a criação; mudar seu corpo
recusa. Repetir run de tarefa concluída confere os registros canônicos, sem nova
execução. Mensagens de grupo não concedem grants nem disparam execução por si só.

## Estado, cancelamento e observabilidade

- queued → running → completed; queued/running pode virar cancelled.
- Claim único e transacional. Queda com running não autoriza retry automático.
- cancel revoga a publicação e cancela descendentes ainda abertos. Não interrompe
  um handle_input já em curso, desfaz efeitos passados ou apaga sua memória.
- Uma tarefa completed não é cancelável. Se já concluiu e possui descendentes
  abertos, cancele esses descendentes; stop global do grupo ainda não existe.
- pause-agent/revoke são revalidados antes de publicação. Testes precisam cobrir
  também pausa→retomada e revogação→reconcessão durante uma execução.
- Leitura posterior de histórico já concluído não é uma nova publicação.
- Grupo tem membros agentes imutáveis nesta versão; sem convites ou mudança de dono.
- self-delegation/ciclos recusados; profundidade3, até3filhos e12tarefas por raiz.
- Mutação e evento de colaboração sem corpo textual ficam na mesma transação.
  Eventos nativos Core vinculam governança, request, final e memória.
- Nenhuma operação externa pode ser deduzida de mensagem, perfil ou sucesso do
  transporte. Final pública é a síntese nativa exata, não texto arbitrário de callback.

Backend inicial: SQLite. PostgreSQL recusa essa extensão explicitamente; não
cria banco alternativo. Schema é lazy/aditivo, não migração destrutiva. Rollback
é não usar CLI/fachada; não apagar memória para desativar o recorte.

## Evidência

REDs precederam os módulos e a orientação de intenção. Revisão independente
reproduziu colisão de ID humano/reply e publicação após pausa→retomada ou
revogação→reconcessão; corrigidas por namespace reservado e revisões monotônicas
vinculadas ao claim. Replay também recusa tarefa/final/request/autoria adulterados.

Verificações focadas: store62testes, Core20, orientação de intenção13novos e
260regressões vizinhas. Integração root:312passed/0failed/0errors/0skipped,
209,005s no JUnit collaboration-integrated-20261024-01.xml. Inclui CLI pública
em processos novos, SQLite real, final exata após reinício e replay sem novo turno.
Ruff global e diffcheck passaram. Isso não é prova de agentes LLM autônomos.

13arquivos Python/JSON congelados em collaboration-code-freeze-20261024-01.json.
Standard completo aprovado:12129casos,12005passed/124skipped/0failed/0errors,
1911,149s no JUnit, log collaboration-standard-20261024-01.log. JUnit preservado
em C:/Users/vtham/AppData/Local/Temp/jarvis-engineering-gate-39e80efa66a9485a85382a16a5cb7f11/pytest-results.xml.
Conjunto e hashes dos13arquivos conferidos após o gate, sem drift.
Nenhum commit, push ou promoção de capacidade está implícito.

## Piloto de conversa independente — encerrado

Após o gate, executor existente comparou jarvis_structured e hermes_context
com Qwen3:4b-instruct, autorização local aberta e dados sintéticos. Campanha
conversation-intent-qwen-20261024-01 fora do repositório; teto24tentativas,
sem aquecimento/retry/OAuth/API paga e parada na primeira falha por braço.
Este ensaio não testa personalização dos perfis nem grupos por LLM.

| Braço | Tentativas concluídas | Leituras | Tempo do seed | Tokens entrada/saída |
| --- | --- | --- | --- | --- |
| jarvis_structured | 3 | 2 | 75,203s | 1719/157 |
| hermes_context | 3 | 2 | 41,141s | 1870/148 |

As seis tentativas concluíram transporte e os dois loops Core finalizaram,
com um turno canônico por braço e final idêntica após exportação/reabertura.
Ambos falharam compact_analysis_layout, fresh_numeric_facts e
remembered_preference. A análise é idêntica nos dois:12itens revisados, p95
180ms e lacuna de rastreabilidade; números e duas citações corretos, mas sem
Response label nem preferência amber-birch-462 solicitada na query atual.
A reprovação numérica depende do parser de layout; não indica números errados.
Não se relaxou o grader nem se reclassificou o resultado.

Memória, segunda interação e controle não executaram: history_pairs=0 em todas
as chamadas e nenhum snapshot. Preferência no seed não seria prova de recall.
Auditoria independente confirmou contagem, autoria, finais/citações e integridade
dos17artefatos. Não há ganho útil demonstrado nem prova nova de memória.
Tempos não sustentam ganho causal: ordem fixa, cache/residência, amostragem e
janela de contexto não controlados. Custo não informado não significa custo zero.

GET /api/tags e /api/ps antes do ensaio confirmaram modelo instalado e nenhuma
residência naquele instante; digest declarado
0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0.
POST /api/show posterior consultou apenas metadados, sem inferência: Qwen3/4B/
Q4_K_M, system vazio, template4040chars, temperature0.7/top_k20/top_p0.8/
repeat_penalty1. Busca limitada de strings do fixture em system/template não
encontrou correspondência; isso não comprova pesos nem explica causalidade.
Servidor/configuração/fontes/grader não foram alterados. Campanha encerrada,
sem retry com o orçamento restante. Próximo aceite continua sendo seed útil,
seguido de memória/restart/controle em campanha separada.
