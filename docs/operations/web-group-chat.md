# Chat coletivo, menções e repasses explícitos

Estado em 2026-11-16: primeiro recorte controlado implementado e verificado localmente.
Reusa perfis/grupos, mensagens e SQLite do MemoryService, a conta/perfil de modelo
do host e o mesmo Core. Novos registros de execução/parentesco são metadados de
entrega, não outro transcript, motor, fila autônoma ou autoridade de memória.

## Uso

Requer --conversation-workspace e --agent-profiles no servidor local. Para obter
respostas, também requer perfil autorizado de diálogo/dialogue_tools, orçamento
próprio disponível e consentimento em cada envio. Abrir um grupo apenas consulta
metadados/histórico; não inicia modelos, login, renovação manual ou inferência.
Campanhas reais anteriores permanecem encerradas; não reutilizar cotas antigas.

1. Em Meus agentes, criar participantes e um grupo; usar Abrir chat.
2. Selecionar um destinatário ou escrever @Pesquisador. Para nomes com espaços,
   usar @"Revisor técnico". Os botões de participantes preenchem menções sem enviar.
3. Autorizar o envio e clicar Enviar ao grupo. Só os destinatários explícitos
   respondem; não há broadcast implícito. Até3 participantes por envio.
4. Cada resposta mostra autor, texto natural e Fontes e registro integral
   recolhidos. O registro é a final canônica, não uma resposta fabricada pela UI.
5. Para um agente revisar/continuar outro, clicar Delegar em sua resposta,
   escolher outro participante, escrever a instrução e autorizar separadamente
   o repasse. O agente recebe aquela resposta como contexto de par sem autoridade.
   Em uma final canônica legível, **Preparar revisão** monta um rascunho editável
   com origem e destino visíveis. Seleciona automaticamente apenas o único
   colega ativo elegível, se houver. Editar, mudar destinatário ou perder a
   vinculação com a origem invalida a confirmação anterior. Preparar não envia;
   envio e repasse conservam os dois consentimentos existentes.
6. Após reiniciar o servidor, parear novamente e abrir o mesmo grupo. Consulta e
   reload usam GET, sem reexecutar mensagens ou reproduzir áudio.

O Core mantém memória USER compartilhada dentro do mesmo grupo, com identidade
estável e separada dos chats privados e de outros grupos. Respostas de agentes
não se tornam declarações USER nem evidência atual de ferramentas. A pergunta
original, incluindo as menções, permanece intacta no histórico e nas inferências.

Nomes ambíguos exigem @agent-ID ou seleção explícita. Nomes que coincidam com
palavras operacionais/de risco continuam sujeitos às verificações brutas do Core;
usar a seleção explícita ou @agent-ID evita a ambiguidade sem relaxar a governança.

## Controle e recuperação

- O chat individual e a voz individual ficam ocultos/bloqueados enquanto o grupo
  estiver aberto, evitando envio ao contexto errado. Voz de grupo não foi entregue.
- Os destinatários executam em sequência no mesmo Core, não em paralelo. Limite
  agregado de12 chamadas de aplicação por envio, além do limite global do perfil;
  todas as inferências/continuações são contadas antes de chamar a porta.
- Prazo do lote até110s. Requisições internas do Codex continuam desconhecidas e
  podem exceder as chamadas de aplicação; não prometer teto upstream igual a12.
- Repasses têm origem no autor canônico da resposta, destino no mesmo grupo,
  consentimento único, até3 níveis, sem autorrepasse/ciclo. Nenhum grant global
  é criado. Texto do modelo, menções geradas e papel não autorizam novas ações.
  A revisão preparada é iniciada pela pessoa na UI, não proposta pelo modelo
  nem enviada autonomamente. Não abre nova rota nem altera a política do Core.
- Modelos, endpoints, relatórios e ferramentas continuam definidos pelo host.
  Este recorte usa somente o alias default; o navegador não escolhe credenciais,
  caminhos, executáveis ou ferramentas. Assist_only e escopo operacional vazio.
- Revogar/desconectar a sessão e cancelar o trabalho cercam a publicação tardia,
  não desfazem um commit canônico ou efeito já realizado. Pausa/troca de perfil
  durante trabalho é recusada. Revisões são verificadas antes/depois das respostas.
- Respostas já publicadas permanecem se outro destinatário falhar. Não rotular o
  lote como completo sem recibos de todos os destinatários.
- POST sem confirmação não é repetido. Atualizar grupo reconcilia pela execução
  existente, usando somente GET. Após interrupção/reinício, execução sem conclusão
  comprovada aparece incerta e nunca é retomada/reexecutada automaticamente.
- Histórico:20 mensagens por página e janela visual de60; páginas reduzem apenas
  quadros completos para respeitar bytes escapados, nunca cortam texto canônico.
  Respostas projetadas viajam uma vez em projection.result.response_text;
  content:null evita duplicar a mesma final. Mensagens humanas continuam literais.
- Não há localStorage/sessionStorage, migração de runtimes antigos ou remoção.
  Pareamento é posse do workspace local, não identidade humana/multiusuário remoto.

## API local

- GET /api/groups/group-ID/chat, opcional /before/CURSOR.
- POST /api/groups/group-ID/messages: content, recipient_ids, consent,
  parent_message_id, delegation_consent; resposta202 com execução emitida.
- GET /api/group-runs/group-run-ID; POST no mesmo caminho + /cancel com objeto vazio.
- IDs reais usam prefixo e32 hexadecimais. Envelopes jarvis-group-chat-v1 e
  jarvis-group-run-v1. Status running/completed/failed/cancelled/unknown.
- Mesmo Origin/Host/cliente/cookie/CSRF e verificação de autenticação na resposta.
  Nenhum speaker, owner, provider ou grant é aceito do corpo do navegador.

## Referências de interface — 2026-11-16

Direção visual implementada e verificada na UI03; gate completo e piloto real desta
rodada aprovados. O conceito
privado `exec-4a8084ab-d015-4da8-be62-c965072f2e9b.png` (1672x942), visto pelo
responsável pela UI, é a referência de composição, não um ativo de runtime.

Tokens implementados: fundo `#040c14`, superfície `#071925`, acento `#51d8ef`, texto
branco suave; rail desktop de 230 px, texto de 16 px, chrome de 13–14 px e raios
de 8–12 px.
Sem baixar fontes ou bibliotecas. Cinco critérios de fidelidade conferidos por
screenshots e fluxo integrado da UI03:

1. Cabeçalho, rail, log rolável e compositor no primeiro viewport; no mobile,
   participantes em faixa horizontal e sem overflow.
2. Tipografia compacta e horários `HH:mm`; data ISO integral apenas em
   `title`/`datetime`, sem substituir o registro canônico.
3. Navy/ciano, bordas leves e conversa contínua, sem pilha de caixas ornamentais.
4. Autoria com avatar de iniciais e nome; repasse contextual com origem/destino,
   sem trocar o autor real nem transformar texto de agente em autorização USER.
5. Compositor compacto, consentimentos separados e contexto de mensagem-pai
   somente durante o repasse, preservando associação acessível dos rótulos.

Desvios funcionais intencionais: reusar o masthead existente, sem redesenhar a home;
esfera grande somente na home; Configurações/Desconectar continuam alcançáveis
abaixo do workspace. Explicações de consentimento ficam associadas aos controles,
inclusive por `title`, sem diluir sua semântica. Sem controles fictícios.

Padrões externos selecionados, sem código de terceiros copiado:

- **CopilotKit OpenBot**, snapshot local
  `46642d6c91daa663bccff673595f4e12a419a496`, MIT: adaptar a coluna única de
  transcript/compositor, resposta atribuída e navegação compacta de
  [GroupChat](https://github.com/CopilotKit/OpenBot/blob/46642d6c91daa663bccff673595f4e12a419a496/app/src/components/channels/group-chat.tsx)
  e [item de canal](https://github.com/CopilotKit/OpenBot/blob/46642d6c91daa663bccff673595f4e12a419a496/app/src/components/app-sidebar/channel-item-content.tsx).
  Não copiar broadcast padrão, scroll incondicional, AG-UI ou a stack React.
- **OpenMausBot**, snapshot local
  `0d8eacc65cd3b783a0d28d019d39e6367780b911`, Apache-2.0 fora de `enterprise/`:
  adaptar participantes sob demanda e compositor de altura limitada, tomando
  [GroupView](https://github.com/milind-soni/OpenMausBot/blob/0d8eacc65cd3b783a0d28d019d39e6367780b911/src/components/GroupView.tsx)
  e [MentionTextarea](https://github.com/milind-soni/OpenMausBot/blob/0d8eacc65cd3b783a0d28d019d39e6367780b911/src/components/MentionTextarea.tsx)
  como referências. Não copiar código enterprise, marca ou respondedor automático;
  respeitar a [delimitação de licenças](https://github.com/milind-soni/OpenMausBot/blob/0d8eacc65cd3b783a0d28d019d39e6367780b911/LICENSING.md).
- **Nightly OpenBot**, `main` consultado em 2026-11-16, sem novo pin local:
  inspiração para explicitar proprietário da tarefa, origem/destino e estado do
  [repasse](https://github.com/nightly-labs/openbot/blob/main/docs/architecture/channels-and-messaging.md).
  [PolyForm Noncommercial 1.0.0](https://github.com/nightly-labs/openbot/blob/main/LICENSE):
  não presumir autorização de reuso comercial nem importar código. Não absorver
  roteamento automático ou permissões amplas do provedor por semelhança visual.
- **LibreChat**, documentação `Latest (dev)` consultada em 2026-11-16:
  inspiração para [paleta pesquisável e chips no compositor](https://www.librechat.ai/docs/features/composer).
  O repositório declara [MIT](https://github.com/danny-avila/LibreChat/blob/main/LICENSE),
  mas não houve pin/auditoria de componente para extração; não copiar código nem
  oferecer ferramentas, modos de envio ou conexões ausentes no JARVIS.

Os snapshots locais ficam em `JARVIS-Lab/repositories/openbot` (CopilotKit) e
`JARVIS-Lab/repositories/OpenMausBot`. Decisão: adaptação dos padrões nos módulos
nativos; nenhum runtime/frontend/store externo, nova autoridade ou inferência
extra para decorar a UI. Eventual cópia futura exige pin, licença, dependências
e verificação próprios antes de promoção.

Não entregues nesta revisão visual: autocomplete avançado/seletor `@` pesquisável,
streaming de tokens, filas de mensagens e indicadores de não lidos. Menções e
seleção explícita existentes não equivalem a esses recursos. Não prometer
retomada automática de inferência ou delegação autônoma;
histórico, consentimentos, estados reais e recuperação somente por GET permanecem.
Rolagem acompanha o fim quando já próximo dele ou após envio explícito, preserva
leitura anterior e compensa prepend; não é streaming nem indicador de não lidos.

## Verificação e limites

Rodada atual: UI03 passou desktop1672x942/mobile390x844, com compositor no viewport
e masthead real72px/64px. Telas836x471/844x390 usam rolagem documentada para manter
controles alcançáveis. Root comparou conceito e telas no tamanho nativo, tipografia,
paleta, autoria, repasse e controles; ledger privado group-chat-ui-fidelity-20261116.
Seleção antes de limpar options, SVG explícito e altura do cabeçalho mobile foram
corrigidos sem afrouxar testes. Node completo1.725/1.725 e painel/estrutura79/79
passaram. BrowserUI fez8 inferências simuladas/zero reais, incluindo memória,
reinício de serviço, controle e recuperação de POST apenas por GET.

O mesmo navegador do piloto real passou em ensaio injected boundary05:7 chamadas
simuladas, dois PIDs distintos, novo pareamento, três registros originais intactos/
cinco finais e recibos canônicos por autor/run. Pergunta de memória idêntica no
grupo retomado e no controle, sem fato nas fontes ou no novo pedido. Um bloqueio
no inventário de fontes do próprio piloto foi corrigido retirando-o do worker;
hashes são conferidos nas fronteiras do coordenador, sem alterar governança do
Core. Smoke05 cobre essa separação, prazos e cleanup. A CLI0.169.0-alpha.11.1 foi revisada localmente
com479schemas+admissão efêmera em perfil vazio e196 testes offline, zero conta/turnos;
o hash novo é explícito, com guardas de vínculo entre threads e moderação.

Gate atual group-chat-live-standard-20261116-01 passou14.355 aprovados/124 pulados,
14.479 coletados, zero falhas/erros,2.945,375s;1.105 fontes/33 inputs privados
congelados sem drift. Somente três documentos de resultado após o gate, com
auditoria de fonte e quick/diff na conclusão; código/testes permanecem os aprovados.

Campanha REAL group-chat-real-20261116-native-01 aprovada: gpt-6.1-sol na mesma
conta,7 turnos nativos de aplicação/0 simulados. @Pesquisador obteve13 itens e
latência p95 de170ms por duas leituras governadas/continuação; Revisor técnico
recebeu a resposta e distinguiu informação do colega de evidência atual. Após
reinício real PID34868→48040/novo pareamento, lembrou a preferência sintética
chá de hibisco com atribuição à declaração original. A pergunta idêntica em outro
grupo não recebeu o fato/histórico e respondeu que não sabia.3 linhas canônicas
originais intactas/5 finais; autoria/request/run/sha das5 respostas revalidados.
O JSON efetivo do modelo foi avaliado, não apenas uma citação adicionada pelo Core.
Todos os7 snapshots nativos fecharam com cleanup confirmado e sem retry observado.
Requisições internas upstream continuam desconhecidas;7 turnos não garantem7
inferências upstream. Sem API paga, login manual ou retry do JARVIS. Campanha
encerrada e2 sobras fechadas/não reutilizáveis; browser/servidores encerrados.
Uma prova de cinco interações sintéticas, uma conta e um modelo não comprova
generalização, superioridade estatística ou todas as capacidades das referências.

Regressão integrada355 casos passou; execuções de workers se sobrepõem e não devem
ser somadas. Cobertura inclui Core/SQLite reais com transporte simulado, leitura
de relatórios, memória entre agentes, reinício, controle privado/outro grupo,
autoria, revogação, cancelamento, limites, ciclos, paginação e negativos HTTP.
Revisão independente reproduziu lacuna de revoke em sessão somente de grupo;
vínculo de transporte foi registrado antes do worker e teste RED/GREEN preservado.
131.072 caracteres Unicode suplementares cabem em um quadro sem duplicar/cortar a
final; órfão sem worker não afirma estar rodando. Reconhecimento social com menções
mantém inspeções brutas de risco e a consulta original.

Browser06 passou com Chrome157/Playwright instalado, desktop1672x942/mobile390x844,
sem overflow/pageerror/overlay/egress/voz. Oito inferências simuladas, zero reais;
três registros originais intactos/seis finais, repasse consentido, memória após
restart, controle de outro grupo e recuperação de POST perdido somente por GET.
Serviços/browser próprios encerrados. Browser plugin indisponível; sem downloads.
Provas anteriores preservadas: largura100% herdada dos checkboxes causava overflow,
corrigida por tamanho explícito; uma prova paralela excedeu prazo de confirmação,
e medições isoladas registraram admissões de mensagens abaixo de0,5s.
Web completa 1.705/1.705 Node passou. Primeira rodada do gate identificou associação
explícita ausente nos rótulos de consentimento; HTML corrigido e 70 contratos Web
passaram, além do browser06 repetindo o fluxo na fonte corrigida. Nenhum teste foi
afrouxado. Standard02 completo aprovado: 14.340 aprovados/124 pulados, 14.464
coletados, zero falhas/erros, 1.920,625s. São 1.105 fontes/11 inputs privados
congelados sem drift; recibo group-chat-standard-20261116-02. Somente três documentos
de resultado são atualizados após o gate; auditoria pós-gate e quick/diff aprovados,
sem alterar código/testes.
Fixtures próprias recriáveis foram removidas pelo gate, com JUnit/recibo preservados.
Detalhes no HANDOFF; esta prova não mede qualidade de pesos reais.

Pendentes: iniciativa/delegação autônoma do modelo, execução paralela de agentes,
scheduler/rotinas, vários motores por agente, voz de grupo e multiusuário remoto.

## Rollback

Encerrar o servidor normalmente e iniciar sem --agent-profiles. Mensagens,
execuções e memória permanecem preservadas; não apagar tabelas/bancos. Não iniciar
outro host no mesmo workspace enquanto houver worker retendo seu lock.
