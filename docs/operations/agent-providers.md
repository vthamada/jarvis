# Motores por agente — configuração isolada

### Prisma — verificação do destino (candidata local)

Após o pareamento ou a troca de destino, a Web UI consulta GET /api/capabilities com sessão e CSRF. Os indicadores de configuração distinguem diálogo, análise de relatórios e complemento. Não comprovam login, saldo nem disponibilidade remota. O Core revalida o efeito no envio. Em caso de falha, atualize a sessão para verificar os modos; a consulta não faz inferência, não reserva chamadas e não substitui uma opção por outro modelo. O Core local continua acessível no contexto pessoal.

Em grupos, aceite uma sugestão com Enter ou Tab e confira o destino. Alterar o texto ou destino exige nova autorização. O relógio indica proximidade da expiração; não estende a sessão. O comando doctor --compact resume os mesmos diagnósticos. O inventário tools/clean_local_temp.py não remove arquivos. Para desfazer a experiência, iniciar a candidata anterior em vez desta; não é necessária migração.

### Interface Neon + Pulse (candidata local, 2026-12-14)

O compositor mostra o modo e o motor selecionado. A identificação visual não autoriza o envio: confira o escopo antes de cada pedido. Em sala, confirme a etapa antes de chamar o agente seguinte. O relógio indica tempo de espera local, não progresso do modelo. O ditado é editável antes do envio. A validação visual usa dados sintéticos e não comprova disponibilidade de contas nem captura física.

Na interface experimental Pulse, selecionar o destinatário de uma sala ou editar uma transcrição
não autoriza um motor. Revise o destino e conceda a autorização da mensagem antes de enviar.
O atalho Ctrl/Command + Enter no grupo usa as mesmas condições do botão. Os estados de espera
não informam geração de tokens nem comprovam execução do provedor.

### Leitura e troca de contexto · jarvis-lumen

O destaque na lateral identifica o agente da conversa selecionada, não uma
execução ativa. Autorizar vale só para a mensagem atual. Um rascunho bloqueia
a navegação para outro histórico, grupo ou agente. O texto fica somente no
campo da aba: não há salvamento de rascunho após recarregar ou desconectar.
O histórico usa data e hora locais com código curto; o UTC continua disponível
no foco e no filtro. Blocos delimitados de código em respostas completas são
texto inerte, sem execução nem HTML. Copiar conserva os delimitadores originais.
O destaque da lembrança não cria uma nova memória. Parar de aguardar não é
oferecido apenas porque a lateral está atualizando. Para reverter, voltar
à cópia jarvis-orbit, sem migrar dados ou mudar o perfil.

### Conversa e agentes · jarvis-orbit

Na lateral, abra o nome para inspecionar o perfil ou o balão para
conversar. O perfil mostra papel, estado e motor; abrir os detalhes não
manda mensagem. O grupo usa a mesma separação. A busca filtra os itens já
carregados. Na conversa individual, o campo cresce em navegadores compatíveis.
As permissões valem por pergunta. O resumo permanece visível, as explicações
de cada modo aparecem na seleção e em Uso dos dados. Verifique a origem
da resposta antes de copiar. Copiar exige clique explícito, considera
somente prosa elegível e a lembrança exibida, não o registro recolhido.
O atalho para a última mensagem aparece após três pares na visualização.
Para voltar, use a cópia anterior jarvis-personal; nenhuma migração.

### Conversa e Painel (laboratório)

O modo Conversa abre primeiro. Painel dá espaço à esfera e aos módulos;
alternar não recria conversa, não envia rascunhos e não inicia captação.
Ctrl/Cmd+K filtra os itens carregados na lateral (não o texto completo dos
chats). Esc limpa a busca e, no celular, fecha o menu quando a busca está vazia.
A disponibilidade continua condicionada ao host. Use Agente e motor para
abrir uma conversa nova sem rascunho, Fontes e opções para exigir cobertura
e Voz para preparar o microfone. Os indicadores de opções marcadas não
substituem autorização. Ticket e recuperação fica recolhido após resposta;
em caso de interrupção, use Consultar resultado, sem reenviar.

Sondagem separada no laboratório: `--check-session NOME --allow NOME --subscription`
em provider_lab, só com autorização específica (claude ou antigravity).
Não combina com execução ou exportação. Não confirma saldo nem inferência;
criar uma sessão ACP não prova assinatura. Não ativa provedor na Web.

### Seletor no chat

Na sessão pareada com perfis, atualize os agentes. Quando o servidor
anunciar um agente ativo com destino configurado e saldo de propostas,
escolha **Agente e motor → Nova conversa**. O seletor usa a mesma criação
de conversa do cartão do agente; não envia pergunta, papel, URL ou chave.
Não transporta o histórico da conversa atual. Guarde ou retire o rascunho
antes de trocar. Se a lista perder validade, atualize os agentes.
O saldo é do orçamento do JARVIS, não da conta externa.

As provas de 13/12 usaram Claude Code com claude-sonnet-5 e agy 1.5.30
com gemini-4-neon. Só o adaptador agy aceita o identificador legado composto
quando modelo, nível e ID completo coincidem nos três menus. A opção de
sondagem ACP abre sessão sem enviar prompt. Não conceder login pelo
navegador do JARVIS nem usar assinaturas de terceiros como gateway.
Esta evidência individual não adiciona esses dois produtos à lista Web.

### Laboratório de motores pessoais — Windows

Na raiz da cópia, com o ambiente Python do projeto, execute
`python -B -m apps.jarvis_console.provider_lab`. Só inventário: não abre
sessão, não procura tokens, não inicia Ollama. Registra presença da CLI
local, não do modelo; para as três remotas exige o hash revisado.
As instalações do piloto são Codex 0.177.4 (novo hash só no App Server
nativo), agy 1.5.30 e Claude Code npm 2.1.332. Uma atualização pode exigir
nova revisão. Nenhum plugin, daemon, proxy de conta ou serviço adicional.

- Seleção sem inferência: `--allow qwen --allow codex --subscription`.
  O custo é por classe (local antes de assinatura, nunca API paga),
  não previsão de preço ou saldo. O operador limita a lista. Ordem fixa:
  Qwen, Codex, Antigravity, Claude. `--capability acp` exige Antigravity;
  `native` exige Codex. `dialogue` e `reports` são filtros, não mudam
  os casos. Nunca redirecionar após falha. Sem assinatura só há loopback.
- Prova: exige `--confirm NOME` idêntico ao selecionado e
  `--output CAMINHO_ABSOLUTO_NOVO` em pasta privada local fora da cópia
  e do OneDrive. Os quatro casos são fixos, com relatórios sintéticos
  escritos pelo runner, memória própria e controle separado. Máximo de seis
  turnos, 85 s configurados no perfil, até duas leituras do Core por pedido.
  Interrompe no primeiro controle falho. `--conventional` usa a rota
  convencional, sem desligar as verificações. Uma nova pasta por prova.
  Não é um chat livre nem uma permissão para executar pedidos do navegador.
- Para qualquer destino remoto, `--subscription` significa autorização
  de saída e requisições internas sob login pessoal no próprio produto,
  sem outro login, gateway, chave, configuração gerenciada, compra ou
  créditos excedentes. Confirme antes no produto; se houver dúvida não use.
  O CLI controla sua sessão, eventuais renovações e o consumo interno.
  JARVIS não verifica saldo. A autorização de uma conta não cobre as outras.
- Codex: informe `--profile CAMINHO` de configuração nativa v3 já aprovada,
  com histórico, prazo >= 85 s e limite >= 6. Reutiliza o vínculo, não
  o conteúdo dos relatórios nem a memória privada. A prova registrada em
  13/12 usou o vínculo confirmado anteriormente e catálogo restrito via
  runner isolado, não configurou um perfil diário pelo novo comando.
- Antigravity ou Claude: informe `--model ID_CANÔNICO`. Apenas delegação
  textual experimental ao CLI, sem login automático nem ferramentas do
  provedor autorizadas. ACP v1: inicializar, sessão nova sem MCP, verificar
  modelo, enviar texto, aceitar somente fim de turno. Negar ações observadas
  e cancelar em caso de interrupção. O perfil temporário pode não encontrar
  o login. Claude Code: modo seguro, ferramentas desabilitadas, checagem de
  assinatura, origem e expiração; dados ausentes podem bloquear. Essas
  barreiras não são uma VM nem provam o comportamento interno do fornecedor.
  Nunca exportar OAuth ou redistribuir a assinatura.
- Comparação offline: `--panel painel.html --result A/summary.jsonl --result B/summary.jsonl`.
  Não sobrescreve. Sem texto das respostas no HTML. Registros locais não
  assinados: conferir também os artefatos de cada caso. O painel soma tempo
  do Core, não inicialização externa, e não prova qualidade semântica.
  Desativar: não chamar o módulo. Não há alteração de seleção da Web UI.

Referências: [App Server](https://learn.chatgpt.com/docs/app-server),
[ACP](https://agentclientprotocol.com/protocol/overview),
[Antigravity](https://antigravity.google/docs/cli/reference/),
[Claude Code](https://code.claude.com/docs/en/legal-and-compliance).

### Ouvir a equipe por etapas

Em uma sala com `--adaptive-groups`, marque **Por etapas** e escolha
dois ou três agentes na ordem desejada. O envio inicial com chave
(`staged: true`) autoriza **só o primeiro**. A mensagem é a mesma para
todos. Não é uma cadeia de revisões: a etapa seguinte não herda a
resposta anterior como instrução. Para encaminhar uma resposta use o
repasse explícito em outro pedido. Não misture etapas com a exigência
de todas as fontes nem altere a ordem por menções.

Leia a resposta e selecione **Pedidos interrompidos → Consultar retomada**.
Se fechou o serviço, reabra o mesmo workspace e faça o pareamento.
Confira o destinatário e marque a autorização antes de **Executar próxima
etapa**. A lista do plano traz todos os pendentes, mas o POST só pode
conter o primeiro deles. A consulta vale por até 110 segundos; se vencer,
consulte de novo. A execução de cada etapa também tem teto de 110
segundos e o pedido inteiro vence em 24 horas desde a criação, sem
renovar os limites de chamadas. A sala não dispara nada em segundo plano.

Cada entrega intermediária registra a resposta, o consumo e a pausa
na mesma transação. O estado público `paused` descreve a pausa registrada,
não garante que ainda seja possível retomar. Outro pedido na mesma
sala impede retomar o anterior. Prossiga ou encerre antes de mudar de
assunto. Em caso de dúvida, atualize o recibo, sem repetir o envio.
**Encerrar etapas** conserva as entregas. O caminho normal abaixo não
ganha prazo adicional. Desmarque a opção para envios normais; sem
`--adaptive-groups` não é possível iniciar ou continuar etapas.

### Continuar um pedido interrompido sem repetir respostas

Piloto local, desligado por padrão. Serve para envios iniciais com
recibo a dois ou três agentes no modo `--adaptive-groups`. Se o processo
cair, abra o mesmo workspace, faça o pareamento novamente e abra a sala.
Na lista de interrupções:

1. Selecione **Consultar retomada**. A consulta não aciona o modelo.
2. Confira a pergunta, quem já respondeu, os destinos pendentes e o
   limite de chamadas. Os destinos podem incluir provedores remotos.
3. Se concordar, marque **Autorizar apenas os agentes pendentes** e
   escolha **Retomar pendentes**. Depois volte à conversa.

Reiniciar não renova os 110 segundos da tarefa, as 12 chamadas do lote
nem o saldo original de um perfil compartilhado. A última resposta e o
recibo de conclusão são gravados juntos. Se a confirmação se perder,
consulte o recibo em **Atualizar grupo**, sem repetir o POST.

O servidor não tenta inferir o que aconteceu dentro de uma chamada.
Um agente marcado como iniciado sem resposta registrada deixa o pedido
incerto. Pedido legado sem marcação, sala com envio mais novo, versão de
agente, contexto ou destino alterado, cancelamento, dados contraditórios,
saldo insuficiente ou prazo vencido não autorizam a continuação. A
listagem de interrupções e o encerramento manual continuam disponíveis.
Isso não retoma revisões, chamadas individuais, operações externas ou
tarefas longas do CLI.

Protocolo pareado, com CSRF: `GET /api/groups/{grupo}/runs/{pedido}/resume`
retorna os identificadores, limites e uma prova vinculada ao host, à
sessão e ao estado conferido. O POST no mesmo endereço só aceita
`consent: true`, `proof` e `recipient_ids` na ordem dos pendentes.
Não passe arquivos, texto ou credenciais. Para desabilitar o recurso,
reinicie esta versão sem a opção de grupos adaptativos e mantenha a
base. As tabelas adicionais não transformam envios antigos em retomáveis.

### Pergunta aberta a um agente de um grupo

Na prévia do iniciador use `--menu --adaptive-groups`. Sem a segunda
opção o grupo mantém o comportamento anterior. Para o perfil principal
Codex a seleção também exige conversa adaptativa e perfil v3; a prévia
não autentica ninguém. Na API, `--enable-adaptive-groups` exige
`--agent-profiles --enable-adaptive-dialogue --enable-adaptive-agents`.
Nenhum desses parâmetros pode ser fornecido no texto da mensagem.

Escolha um destinatário com leitura habilitada e autorize o envio. Pode
perguntar, por exemplo, “Como estão os indicadores nas duas fichas?”.
O modelo pode responder diretamente ou propor a leitura de relatórios do
perfil. O Core verifica a autorização, os recibos e a resposta gravada.
Não há obrigação implícita de ler toda a lista nem permissão de publicação.
Confira as citações nos detalhes. Se a execução falhar, confira o recibo
antes de fazer novo pedido.

**Exigir todos os relatórios nessa pergunta.** Em servidor com grupos
adaptativos e recibos, escolha explicitamente um agente elegível, marque
a consulta de todos os relatórios dele e confira o destino antes de enviar.
Omitir a opção deixa a escolha das leituras com o modelo. O texto não
ativa a exigência. A opção não autoriza novas fontes nem ações externas.

O envio inicial com chave aceita apenas `coverage: "all_authorized"`.
O servidor fixa a lista do perfil; o cliente não envia caminhos nem IDs
de fontes. A chave não pode ser reutilizada para mudar a exigência.
Repasses, revisões e envios simultâneos para dois agentes não a aceitam.
Se faltar uma fonte e houver trechos verificados, a sala mostra **parcial**,
sem revisão nem repasse; o recibo é `failed/group_chat_report_gap`, não
`completed`. Pode também faltar verificação da síntese. Sem nenhum trecho
verificado não há resposta para encaminhar. Histórico não refaz leituras.

Esse caminho não envia a transcrição dos colegas. A lembrança canônica
autorizada continua disponível em salas de um só destino. Em salas com
destinos diferentes ela fica desligada. Mensagens com vários destinatários
e repasses seguem o contrato anterior. A revisão explícita recebe apenas
a pergunta e o texto público escolhido, sem novas leituras ou lembranças.
Para reverter, reinicie a mesma versão sem a opção de grupo. Não abra
essa base com um leitor antigo que desconhece parciais. Não apague o histórico:
mensagens anteriores continuam usando a versão original de cada registro.

No chat individual de um ambiente novo, a opção de consultar relatórios
pode ficar indisponível enquanto a tela confirma a primeira conversa.
Se não voltar, confira a seleção em Atualizar histórico antes de autorizar
outro envio. Nunca é preciso reenviar a pergunta já registrada.

### Mensagens de grupo e interrupção

Com os perfis de agentes habilitados, a Web deste piloto recebe
`data-group-send-receipts="true"`. Antes de enviar uma mensagem inicial
(sem pai), o cliente gera uma chave aleatória em memória. A mesma chave só
pode recuperar o envio correspondente a sala, texto e lista efetiva de
destinatários na ordem de execução. Não é uma permissão. O identificador
usa domínio separado dos repasses de revisão. O registro único da execução
no SQLite continua decidindo a admissão; sem tabela ou chave de conta nova.
Uma nova mensagem pode ter texto idêntico. Clientes sem chave continuam
aceitos, sem garantia de deduplicação entre requisições independentes.

Se a confirmação se perder, use **Atualizar grupo** na mesma aba. A tela
confere a execução e a sala, sem repetir o POST. Uma chave em andamento
pode receber recusa por ocupação; use a consulta, não uma segunda chave.
O ponteiro da aba não sobrevive à recarga. Depois de reabrir, confira o
histórico antes de escrever novamente. Não há deduplicação por semelhança.

Se houver uma execução de outro processo ainda sem conclusão, o servidor
a mostra como incerta. **Encerrar pedido interrompido** só aparece quando
a mensagem humana está vinculada a uma dessas execuções nos últimos 20
registros da sala e ainda está visível. A leitura negocia
`X-Jarvis-Group-Receipts: 1`. Não se infere o vínculo pelo conteúdo.
A ação consulta o estado atual antes do cancelamento explícito. Não
desfaz ações nem garante que um provedor remoto parou. Respostas já
publicadas permanecem. Se faltar confirmação, consulte antes de agir;
o sistema não retoma o trabalho antigo automaticamente. Não confundir
com recuperação de um pedido salvo com sucesso ou reexecução de tarefas.

Para encontrar um pedido anterior, escolha **Pedidos interrompidos**. Esta
lista traz até vinte mensagens humanas por vez. A página anterior substitui
a atual; atualizar volta às mais recentes. O filtro considera toda a sala,
inclusive pedidos fora das últimas sessenta mensagens. A lista não envia
pedidos. Para conversar, volte à sala, reveja o rascunho e confirme novamente.
Encerrar requer consultar o estado exato antes e depois. Se a confirmação
se perder, atualize na mesma aba; a ausência na lista não é recibo.

Consulta pareada, com CSRF e o mesmo cabeçalho de recibos: GET
`/api/groups/{group_id}/interruptions` e `/interruptions/before/{cursor}`
sob o mesmo grupo. O cursor pertence às execuções, não às mensagens. Não
há nova tabela. A consulta só ocorre sem trabalho ativo neste host e não
transfere permissões nem confirma efeito externo. Use apenas um servidor
por workspace. Para reverter, volte ao painel e ao servidor anteriores.

Para reverter, volte ao cliente e ao servidor anteriores juntos, com o
respectivo workspace de teste. Não apague registros ou credenciais.

### Início assistido no Windows

No terminal, a partir desta árvore e com o Python do projeto:

```powershell
python -B -m apps.jarvis_console.launch_jarvis --menu
```

Sem `--run`, é **prévia**. Não lê o perfil, não abre o workspace, não
consulta o Ollama e não inicia o login. Também há prévia direta sem menu:

```powershell
python -B -m apps.jarvis_console.launch_jarvis --chat codex --second --qwen-agents --studio qwen/qwen3-1.7b --web-login --adaptive
```

- O padrão desta **prévia** é Qwen. Exige a versão 4B revisada no Ollama
  para iniciar, com seis chamadas compartilhadas entre o chat e os agentes.
  Para **LM Studio como chat**, escolha 3 no menu ou use a prévia
  `python -B -m apps.jarvis_console.launch_jarvis --chat studio --studio qwen/qwen3-1.7b`.
  Substitua o exemplo pelo ID público local, nunca por credenciais.
  O chat, mensagens privadas e grupos no mesmo LM Studio dividem seis
  chamadas por execução. Qwen só entra com escolha adicional (`--qwen-agents`),
  com limite separado. Nos outros chats, `--studio ID` acrescenta apenas agentes.
  Ambos usam os dois arquivos sintéticos de `apps/jarvis_console/examples`.
- Codex A é o chat nativo; B (`--second`) é exclusivo dos agentes. O
  diálogo nativo com ferramentas usa perfil v3 e permite `--adaptive`.
  Não ative esse modo em perfil A de diálogo simples v2. O login pela
  Web exige `--web-login` e um perfil Codex já vinculado. Essa opção
  não abre o navegador nem verifica uma assinatura ao iniciar.
- Use somente perfis e servidores confiáveis no computador configurado.
  Confira o diretório privado local, sem compartilhamento ou sincronização,
  e as permissões de uso antes de escolher `--menu --run`. O iniciador
  consulta os perfis indicados **localmente** e apresenta os limites por
  processo. Se algo divergir, cancele. Nenhum gasto foi autorizado pela
  prévia. A autorização de uma prova não vale para outra.
- Após digitar `INICIAR`, o atalho com Qwen verifica três amostras de
  memória e os metadados locais do modelo. Não baixa nem aquece pesos.
  Sem Qwen não há essa sondagem. O terminal mostra o endereço local e o
  código de pareamento; use-o apenas no próprio navegador. Não o compartilhe.
  Ctrl+C encerra o serviço. Iniciar outra vez exige nova decisão.
- O histórico do menu fica em `JarvisPrivate/start-workspaces`, por
  configuração efetivamente aprovada. Trocar perfil vinculado, memória
  ou motor muda a seleção. Repetir a composição anterior permite retomar.
  Essa separação evita misturas acidentais, não substitui controle de acesso
  do sistema operacional. O pareamento permite visualizar o workspace inteiro.
  Contas e limites não são somados. Não repita `--local-turns` ou
  `--lmstudio-turns`: orçamento ambíguo impede a inicialização;
  para reverter, não use o menu nem aponte versões antigas para esta pasta.

#### Usar uma instância já carregada no LM Studio

Somente no terminal interativo com `--menu --run`, ao incluir o LM Studio
no chat ou nos agentes, digite `?` no campo de modelo. Confirme a consulta apenas
se conhecer o serviço local e puder mostrar os IDs públicos no terminal.
No modo de prévia, não há consulta. A opção manual de nome permanece.

1. O seletor consulta [GET /api/v1/models](https://lmstudio.ai/docs/developer/rest/list)
   em 127.0.0.1:1234. Só lista modelos de conversa com exatamente uma
   instância carregada, cujo identificador público coincide com a chave
   do modelo e não conflita com outra instância. Não lista embeddings,
   modelos de decisão, outros aliases ou descrições.
2. Digite o número desejado. O número não é persistido: o vínculo é
   com o nome conferido. O primeiro GET não abre workspace nem dá
   consentimento para inferência. Após `INICIAR`, há outra verificação
   de disponibilidade antes de abrir o histórico. Se faltar o nome, o
   lançamento para, sem troca automática de provedor.
3. Não há credenciais no seletor. Se o servidor exigir
   [autenticação](https://lmstudio.ai/docs/developer/core/authentication),
   não forneça o token aqui, nem altere permissões para prosseguir. Sem
   login, download, pedido de carga, conversa ou teste do modelo na consulta.
   A listagem não prova que o modelo aceita ferramentas, que o servidor
   funciona offline ou que os mesmos pesos permanecerão residentes. O
   servidor pode mudar depois da consulta; não use aliases mutáveis para
   contextos privados. Para reverter, não use a consulta interativa.

### Consultar ou restabelecer uma sessão na Web

Válido somente para perfis Codex já vinculados pelo host. Por padrão, a
Web não pode consultar nem abrir o login. Para habilitar explicitamente,
acrescente `--enable-native-accounts` à inicialização com workspace,
`--agent-profiles` e ao menos um perfil Codex de diálogo. Não habilite
em computador compartilhado. O pareamento local não prova a identidade
de uma pessoa. Feche outros clientes desse diretório privado.

1. Em **Meus agentes**, selecione o perfil Codex. Se não aparecerem
   controles, use **Atualizar agentes**. Só aparecem para um perfil
   configurado, sem transporte de teste, após consulta local do catálogo.
2. Clique em **Consultar login** apenas se autorizar o contato com o
   serviço nativo. A consulta solicita `account/read` sem forçar renovação.
   Se houver sessão com o mesmo vínculo, não há novo login. É a sessão
   do cliente **nesse perfil**. A confirmação não mede plano, acesso
   ao modelo, saldo ou requisições internas.
3. Se for necessário entrar, confirme o perfil e use **Entrar no host**
   em até 120 s. Somente o cliente no computador do servidor recebe a URL.
   Conclua no navegador oficial com a conta já vinculada. Não digite
   credenciais, códigos ou chaves no JARVIS. Não compartilhe o pareamento.
   A troca de seleção na página descarta a confirmação local; uma nova
   consulta substitui a confirmação pendente no servidor.
4. Se houver desconexão, prazo vencido ou divergência, não repita o
   login às cegas. Consulte o perfil novamente. A sessão pode ter mudado
   no cliente externo. Fechar a página não garante cancelamento no host.
   O JARVIS não adota uma conta diferente nem desfaz um login externo.
   Para desativar, reinicie sem a opção; isso não encerra a conta do Codex.

Controle: apenas POST pareado `/api/native-account`, com origem, CSRF,
destino e consentimento. Login exige também confirmação de uso único.
Sem consumo de turnos do modelo, sem conteúdo da conversa, com exclusão
mútua em relação ao trabalho do Core. O protocolo não recebe URL, caminhos
ou tokens de conta. O primeiro vínculo continua restrito à CLI.

### Segundo perfil Codex para agentes (opcional)

Com diálogo pessoal Codex ou Qwen, é possível habilitar um destino
`codex-agent` independente. Se o pessoal for Codex, a Web distingue
**perfil padrão** e **perfil do agente**. O segundo é compartilhado por
quem o selecionar, não um login por personagem. O modelo nativo revisado
continua sendo gpt-6.1-sol. Dois vínculos não provam pessoas ou planos
diferentes. Não há soma de cotas, troca automática nem uso de chave de API.

1. Siga as condições de **Primeiro vínculo** abaixo. Para este destino,
   use o subdiretório privado preexistente `JarvisPrivate\agent`, com sua
   própria cópia do catálogo revisado, e acrescente `--agent-slot` a
   **cada** comando de preparação, conexão, retomada e registro. Não copie
   sessões, arquivos de autenticação, marcadores ou recibos. Os relatórios
   deste perfil ficam em `agent\jarvis-reports`. A criação de agentes na
   Web nunca dispara login. Não compartilhe este perfil com outro cliente.
2. Para consultar, use `native_account status` como abaixo com
   `--agent-slot` e o caminho de **agent**. O comando `login` também exige
   esse seletor e uma decisão explícita. O próprio Codex controla a sessão;
   detectar divergência não desfaz um login errado. O host confere metadados
   do arquivo de autenticação sem abrir seu conteúdo. Não use links físicos,
   redirecionamentos ou perfis em diretórios sincronizados.
3. No host com workspace, agentes e diálogo pessoal, acrescente **juntas**
   `--native-agent-profile <caminho-absoluto-de-agent\conversation-v2.json>`
   e `--acknowledge-native-agent-egress`. O arquivo do segundo perfil inclui
   `native_slot: "agent"`. Cada destino tem seu teto por processo; mudança
   de vínculo não autoriza continuar os agentes de outro perfil.
4. Grupos mistos não enviam histórico automático. Em grupo de um só
   destino, também é necessário histórico habilitado no perfil. A revisão
   consentida transmite a resposta pública escolhida e o pedido atual,
   não o restante da conversa. Verifique o destinatário: o conteúdo pode
   sair da máquina. Para desativar, omita as duas opções do host no
   próximo início e mantenha os registros. Não use o novo banco em versão
   que desconheça esse destino. Não há migração de contas.

### Conferir o ambiente sem ativar uma conta

Em **Meus agentes**, se necessário, clique em **Atualizar agentes** com o host livre e
selecione o modelo. O estado reflete a última consulta, não uma reserva.
Cada proposta é uma tentativa no perfil do processo. A análise de um
relatório pode gastar mais de uma. Conversa pessoal e agente compartilham
o limite se usam o mesmo perfil. Nenhum número representa a cota do plano.

- **Configurado**: perfil de diálogo com propostas livres. Não garante
  acesso ao serviço. Se indicado **transporte de teste**, não há prova real.
- **Esgotado**: as propostas terminaram. **Interrompido**: o perfil parou,
  mesmo que existam propostas não utilizadas. Não reabra o host para
  recompor o limite. Preserve o recibo e investigue o último resultado.
- **Sem conversa**: o perfil permite outra finalidade, como relatórios.
  A ausência de perfil e a indisponibilidade também não autorizam fallback.

O navegador usa o mesmo GET pareado `/api/agents` com
`X-Jarvis-Agent-Info: 1`. Sem esse cabeçalho a resposta não ganha campos.
Somente a leitura consultada inclui `destinations`, na ordem de `models`;
uma resposta antiga ou de alteração não carrega números antigos. Se preciso,
atualize novamente. Não há login, leitura de credencial, descoberta de clientes
ou consulta de rede ao provedor por essa operação. Para reverter a apresentação,
volte ao cliente anterior: sem negociação, o catálogo original é preservado.
Os destinos e as autorizações no envio continuam sob controle do host.

### Devolver uma revisão ao autor

Se faltar orçamento ou o perfil estiver indisponível **antes da admissão**
e o servidor confirmar essa recusa, a tela mantém o rascunho e permite
voltar. Confira o perfil em **Meus agentes**. Enviar de novo requer nova
decisão do operador e ambos os consentimentos. Se não houver confirmação,
atualize o grupo para consultar o mesmo recibo; não envie de novo.

O host compara destinatário, papel, texto compartilhado, instruções e perfil
com o turno preparado antes de consumir uma proposta, inclusive na continuação.
Repete a comparação na saída. Não há troca automática de conta ou provedor.

O host usa um vínculo interno com o pedido completo, agente e execução.
Uma análise do **texto** da revisão é uma resposta, não um pedido de
pesquisa. O mesmo vale para a revisão restrita anterior. O texto bruto
continua íntegro. A finalidade não é deduzida de frases da interface.
Esse modo rejeita escopo operacional detectado e não habilita operações,
mesmo se o classificador não reconhecer um verbo. O modelo recebe o
conteúdo selecionado sem memória adicional, ferramentas ou nova fonte.
Se precisar verificar fatos nos relatórios, peça uma leitura independente.
Retirar esse ajuste restaura a limitação de roteamento anterior: não
deixe o botão de devolução ativo sem esta correção de escopo.

No chat do grupo, use **Preparar revisão** na resposta inicial de um agente
e confirme o encaminhamento ao revisor. Na revisão concluída, escolha
**Devolver a …**. Confira o nome e o motor, escreva o pedido e confirme
os dois consentimentos. O autor recebe a revisão selecionada e esse pedido,
não o rascunho anterior, outras mensagens nem ferramentas. Para pedir edição
literal, inclua no pedido apenas o trecho que pode compartilhar. O texto
recebido de outro agente não comprova as fontes que ele menciona.

É uma proposta de resposta no orçamento do destino. O cliente nativo pode
fazer várias requisições internas. Não há repasse automático, e o resultado
final não admite outra delegação. Revisões antigas sem marca, delegações
genéricas, perfis pausados ou com revisão alterada não habilitam o retorno.
O histórico não é reescrito. Um cancelamento, falha ou interrupção após
admissão consome essa devolução. Consulte o mesmo recibo, sem reenviar.

O servidor usa o fluxo existente de revisão restrita e o controle de
concorrência do SQLite, não outro orquestrador. A tabela aditiva
`collaboration_chat_reviews` guarda tipo e vínculo, sem copiar respostas.
O evento `collaboration.chat_run_started` distingue `review` de `return`.
O retorno exige `return_review: true` no pedido com `review_key`; o GET do
grupo negocia as ações por `X-Jarvis-Review-Return: 1`. Esse cabeçalho apenas
controla a apresentação, não autoriza o envio.

Para não usar, não selecione a ação. Para desativar agentes, inicie sem
`--agent-profiles`, `--enable-adaptive-agents` nem opções exclusivas de motores
de agentes. Para voltar à versão anterior, use o workspace anterior
separado. O host antigo não reconhece a marca de encerramento. No banco novo,
um gatilho rejeita a inserção de um repasse da resposta final mesmo por esse
host. Isso não garante compatibilidade de outras funcionalidades no downgrade.
Preserve a base nova com seus recibos. Não apague nem mescle históricos.

### LM Studio como chat pessoal ou destino extra dos agentes

Permite um terceiro motor sem substituir o chat pessoal. Em vez de distribuir
outro servidor ou instalar um SDK, o piloto usa o transporte HTTP limitado
existente, com [Chat Completions](https://lmstudio.ai/docs/developer/openai-compat)
e [saída estruturada](https://lmstudio.ai/docs/developer/openai-compat/structured-output).
Nenhum binário ou código de terceiros foi incorporado. O contrato HTTP não
garante a qualidade ou a compatibilidade de um modelo específico.

Somente no host, acrescente **as quatro opções juntas** ao comando de inicialização
de agentes com workspace. O caminho e o ID são exemplos.
Use o ID público exato do modelo, não um segredo: ele aparece no seletor.

```powershell
$studioJarvis = @(
  '--lmstudio-agent-model', 'qwen/qwen3-1.7b',
  '--lmstudio-turns', '5',
  '--lmstudio-report', 'documentation', 'C:\DadosSinteticos\relatorio.txt',
  '--acknowledge-lmstudio-egress'
)
# Acrescentar @studioJarvis ao comando do host. Este bloco sozinho não inicia nada.
```

Requer `--agent-profiles` e `--conversation-workspace`. Para o chat pessoal
no LM Studio, use `--enable-lmstudio-dialogue --enable-adaptive-dialogue`
e não selecione outro motor pessoal. O menu inclui também
`--enable-adaptive-agents`. Use diretório exclusivo: a origem é vinculada ao
ID do modelo, não a uma impressão digital dos pesos. Para voltar, retire
a opção de chat e reabra a composição e o workspace originais.
Sem a opção de chat, o destino atende apenas agentes. Com Ollama pessoal
use também `--enable-local-agents`; com Codex em diálogo, Ollama é opcional.
É necessária autorização própria para cada destino. Indique um ou dois
relatórios permitidos com IDs distintos e caminhos absolutos. O teto de 1–64
propostas é por processo e independente dos outros motores. O perfil permite
recuperar histórico canônico. Não reinicie para recompor o orçamento.

O destino é fixo em `http://127.0.0.1:1234/v1/chat/completions`. Não há instalação,
descoberta de modelos, login implícito, chave pessoal, alteração de autenticação
ou prova da identidade do servidor. Se precisar de autenticação, não use este
piloto nem desative proteções. Confira o servidor, o carregamento, os pesos e
qualquer encaminhamento antes de autorizar. A resposta precisa indicar o modelo
solicitado. O mesmo identificador pode ser reutilizado para outros pesos pelo
operador do servidor; o vínculo do JARVIS verifica o ID, não o arquivo de pesos.

Salas com destino local exigem um destinatário por envio. Salas mistas não
usam o histórico compartilhado como contexto automático. **Preparar revisão**
remete só a resposta escolhida e a solicitação, sem ferramentas ou memória
adicional. **Delegar** é uma tarefa comum e pode incluir novas leituras.
Para desligar, remova as quatro opções ao encerrar o servidor e iniciar outra
sessão autorizada. Mantenha o mesmo código para consultar os históricos antigos.
Não mude o ID para tentar adotar agentes anteriores. Uma versão antiga do
software desconhece o novo alias: use workspace separado para permitir rollback
sem editar ou apagar o banco.

### Primeiro vínculo, sem importar uma sessão pessoal

Somente para o operador do host de teste Windows. Os comandos abaixo estão
desligados por padrão. Não os execute em lote. Não há primeiro vínculo na Web.
Requer diretório privado JarvisPrivate já existente no caminho fixo revisado
do transporte, fora de OneDrive e de repositórios. O operador deve verificar
antes caminho físico, possível redirecionamento MSIX e acesso exclusivo pelo
usuário. A confirmação do diretório **não verifica nem altera ACLs**. Não
usar se isso não estiver garantido. Não aponte para o perfil pessoal do Codex.

1. Com os caminhos absolutos da CLI oficial revisada e do catálogo já
   verificado, defina no PowerShell:
   `$opcoes = @('--authorized','--confirm-private-directory','--executable',$exe,'--model-catalog',$catalogo)`.
   Basenames aceitos: codex.exe; catalog.json, model-catalog.json ou models.json.
   Os hashes continuam obrigatórios. Nenhum download, atualização ou cópia de token.
2. Só se ainda não existir perfil do JARVIS:
   `python -m apps.jarvis_console.native_setup prepare @opcoes`.
   Ação offline: cria codex-native, marcador e diretório irmão codex-setup-runtime.
   Não inicia o cliente, nem grava perfil de inferência.
3. Após autorização para **consultar** a conta, use
   `python -m apps.jarvis_console.native_setup connect @opcoes`.
   Reutiliza a própria sessão gerenciada pelo Codex no perfil isolado. Pode
   haver renovação feita pelo cliente. Se retornar login_required, pare.
   Apenas com autorização adicional rode connect com
   `--allow-interactive-login` para login oficial. Confira a conta no cliente
   de confiança. Nunca forneça dados de login à conversa. O recibo pendente
   é privado e não ativa a Web. Se já houver configuração concluída, use
   native_account status, não o procedimento de primeiro vínculo.
4. Se houver recibo pendente e **não** houver configuração concluída,
   use `python -m apps.jarvis_console.native_setup resume @opcoes` para
   conferir o vínculo. Isso inclui o caso em que `enroll` devolveu
   `refused` sem indicar o motivo; recusa não significa sessão expirada.
   Não cria outra associação e não ativa o perfil.
   Somente em `login_required`, após autorização específica, use
   `python -m apps.jarvis_console.native_setup resume @opcoes --allow-interactive-login`.
   Uma conta diferente é recusada mesmo após o login. O cliente oficial pode
   ter alterado a própria sessão; a recusa não desfaz o login do cliente.
   Não apague nem substitua o recibo. A confirmação seguinte usa uma nova
   sessão com a identidade exigida pelo recibo original.
   A consulta verifica o descritor devolvido pelo cliente. A ausência de
   conta é diferente de uma sessão expirada ainda com metadados. Não
   executa uma inferência para conferir assinaturas. Use um operador por vez;
   há reconferências locais, mas não há exclusão mútua entre dois clientes.
5. Só para confirmar a mesma conta e um orçamento futuro finito, use
   `python -m apps.jarvis_console.native_setup enroll @opcoes --confirm-current-account --acknowledge-upstream-egress --acknowledge-native-internal-requests --turns $limite`.
   Valida o recibo e o marcador antes de abrir uma sessão já vinculada;
   sem login neste passo. Cria conversation-v2.json, com 1–64 propostas
   por host, por padrão sem fontes ou histórico. O grupo homogêneo ainda pode
   enviar contexto das últimas mensagens. Não inicia servidor nem inferência.
   Não certifica assinatura, modelo disponível, crédito ou custo interno.

Essas operações não sobrescrevem arquivos. Um arquivo parcial, uma conta
divergente ou review_required exigem conferência manual; não tente de novo
apagando o perfil. O recibo não substitui autenticação ou proteção do disco.
**Opções só na primeira criação**: decida antes de executar o passo 5.
Estes argumentos adicionais de `enroll` não iniciam conversas. Dão ao
host permissão de incluir dados no contexto de uma futura pergunta autorizada.
O mesmo orçamento vale para as continuações de ferramentas.

- Memória: `--history recent --acknowledge-history-egress` para as últimas
  interações ou `--history lexical --acknowledge-history-egress` para incluir
  busca lexical do histórico permitido. Não habilite em um workspace cujas
  conversas não podem sair da máquina. Não combinar os dois modos.
- Relatórios: `--report documentation --acknowledge-report-egress` autoriza
  o arquivo `jarvis-reports/documentation.txt` dentro do diretório privado,
  **ao lado** de codex-native e não dentro do perfil. A outra opção é
  `--report observability` para observability.txt. Pode selecionar um ou
  ambos, cada qual uma única vez. Use exclusivamente texto UTF-8 sintético
  revisado, de 1 a 8192 bytes. Não grave chaves ou credenciais nesses arquivos.
  O comando não cria os relatórios nem lê sua prosa. Valida caminho e
  metadados antes e depois da confirmação da conta. A permissão é por caminho
  e não por hash permanente: mantenha esses arquivos sob controle exclusivo.
  A leitura efetiva depende dos controles do Core em cada turno.

O **nome** conversation-v2.json é o único local de gravação exclusiva,
inclusive com ferramentas. O campo schema_version é v3 se há relatórios;
v2 caso contrário. Não renomeie nem edite manualmente para trocar o escopo.
Registrar uma fonte não muda o roteador. No teste de diálogo pessoal, o
modo antigo recusou a solicitação de análise de um relatório. Para um perfil
com relatórios, consulte o [modo adaptativo](adaptive-web.md): somente o host
pode ligar `--enable-adaptive-dialogue`. Conversas privadas com agente exigem
também `--enable-adaptive-agents` para esse modo. A cobertura por pergunta
não vale em salas.
Se um perfil já existe, use a consulta de vínculo anterior. Para reverter o
piloto, não carregue a configuração nova; conserve separadamente os registros.

Se o arquivo de configuração mudar de nome ou sair desta pasta o operador
é responsável por não criar outra associação para o mesmo perfil.

### Revisão V6.1

O histórico pessoal com motor definido na criação recebe no SQLite uma
chave derivada por conversa e destino. Para Codex, considera o vínculo de
conta previsto. Outra rota pode consultar o histórico no workspace pareado,
mas não continuar a conversa pessoal com aquele modelo. Crie outra conversa.
Uma conversa pessoal antiga sem chave não é adotada no host novo com agentes
locais. O modo legado sem essa opção ainda admite histórias antigas sem
vínculo; use workspace novo e não alterne contas ou perfis em acervos antigos.
Isto não é autenticação humana nem uma defesa contra edição do banco.
O alias do agente não representa autorização para alternar contas nativas.

O metadado é aditivo. Código anterior à V6.1 recusa o catálogo novo:
para rollback, preserve-o intacto e volte a um workspace da versão anterior.
O acervo de referência da composição Web/voz vem da aplicação e não do
diretório de trabalho do processo. Em grupo com identidade completa,
mensagem breve pode receber resposta textual, sem acesso a operações.
O gancho não abre ferramentas por menção.

No adaptador HTTP local, a mensagem de agente sem ferramenta tem esquema
fechado de resposta e memória, sem continuação. Um turno de análise do grupo
com perfil de relatórios e sem riscos ou ambiguidade usa o planejamento
somente leitura: o nome de uma fonte não pede edição de documentos.
Continuam obrigatórias a autorização de leitura e a validação de citações.
O estado de sucesso é da resposta do agente, não de um efeito externo.
Não há ferramenta de publicação neste modo.

Em 12/12, duas extrações de 495 esquemas e a admissão offline estrita com
perfil vazio e thread efêmera de leitura permitiram fixar a CLI 0.177.1
apenas no adaptador nativo. O protocolo aceita o novo campo opcional de
moderação somente se nulo; sinalização ou formato desconhecido impede a
entrega. O perfil privado continua exigindo o caminho do executável
revisado; a CLI não atualiza arquivos antigos, não importa a conta do app
e não prova assinatura ou disponibilidade de modelo.

O host publica opções, não credenciais. O navegador pareado pode criar
agentes (nome, papel e opção do catálogo) e grupos. O agente não pode trocar
de motor por texto. `default` em agente é o perfil nativo; `ollama-qwen`
é Qwen 4B no Ollama; `lmstudio` é o modelo explicitamente configurado pelo
operador na seção acima. Se uma opção sumir, não há fallback. A conversa pessoal
continua com o perfil definido no início. Não compartilhe o pareamento.

## Inicialização opcional

Com Python e as dependências do projeto já ativos, use um workspace novo
com caminho absoluto e relatórios sintéticos autorizados. Exemplo no PowerShell:

```powershell
python -m apps.jarvis_api --authorized --conversation-workspace $workspace --agent-profiles --enable-local-agents --enable-local-dialogue --enable-adaptive-dialogue --acknowledge-local-egress --local-turns 6 --local-report documentation $report
```

Requer `qwen3:4b-instruct` no serviço confiável em 127.0.0.1:11434. Esse
serviço pode encaminhar dados: confirmar antes. A cota local é compartilhada
entre agentes e conversa pessoal local; não reinicie para contornar o teto.
Esse exemplo mantém o contrato anterior nas conversas privadas com agentes.
Para estender o [modo adaptativo](adaptive-web.md) a elas, acrescente
`--enable-adaptive-agents` ao comando. É uma opção do host para todos os
agentes compatíveis, não uma seleção de provedor ou de conta. Sem
`--agent-profiles` ou sem `--enable-adaptive-dialogue`, o host recusa a opção.

Para misturar Codex e Ollama, parta do exemplo e substitua
`--enable-local-dialogue` por
`--enable-native-conversation --native-conversation-profile $profile`.
O perfil privado já deve estar provisionado para diálogo, com conta, modelo,
catálogo e binário revisados. Escolha **uma** configuração:

- Fluxo anterior nos dois chats: retire `--enable-adaptive-dialogue`.
- Adaptativo só no chat pessoal: mantenha `--enable-adaptive-dialogue`.
- Adaptativo também no chat privado com agente: mantenha
  `--enable-adaptive-dialogue` e acrescente `--enable-adaptive-agents`.

Os dois últimos casos exigem perfil nativo pessoal v3 (`dialogue_tools`),
mesmo para conversar com um agente local. O Codex passa a ser o motor pessoal,
com orçamento e relatórios próprios; a cota de turnos não mede requisições
internas. Não mude o motor pessoal em workspace com histórico privado de outro
destino. Se for apenas Codex, retire `--enable-local-agents`, `--local-turns`,
`--local-report` e `--acknowledge-local-egress` com seus valores. LM Studio
continua opcional, com autorização e orçamento próprios.

O destino do agente recebe a pergunta, o identificador, o nome e o papel do
agente, o histórico permitido daquela conversa e os trechos lidos quando
houver. Confira o que
pode sair da máquina. Exigir todos os relatórios usa somente os do perfil
selecionado; dois agentes no mesmo perfil podem acessar as mesmas fontes e
consomem o mesmo orçamento. Não há transferência automática para outro motor.
Uma leitura pode exigir propostas adicionais para concluir a resposta.
Para voltar ao fluxo anterior dos agentes, retire só `--enable-adaptive-agents`
na próxima inicialização autorizada e faça novo pareamento. Não apague o
histórico nem reinicie para renovar o limite.

## Sessão nativa

Com perfil **já vinculado** e cliente compatível, apenas sob autorização:

```powershell
python -m apps.jarvis_console.native_account status --authorized --native-conversation-profile $profile
```

Somente se aparecer `login_required`, o operador pode escolher a ação
`login` no lugar de `status` para entrar pelo navegador oficial. Não colar
tokens, usar o perfil pessoal do desktop, aceitar outro hash ou fazer
fallback para chave de API. O status usa App Server e pode envolver
renovação do próprio Codex. Não inicia turnos de modelo; autenticação não
comprova direito a um modelo, disponibilidade ou saldo.

## Grupos e reversão

Confirme os destinatários. Em grupo misto (inclusive com membro pausado)
o histórico permanece visível no workspace, mas não é injetado automaticamente
nos motores. Uma delegação transmite a resposta pública selecionada e a
instrução atual. Na API interna do host, uma revisão com a mesma chave
recupera o recibo e não permite ferramentas nem histórico adicional.
Na V6.2, **Preparar revisão** também usa esta chave. Se faltar a confirmação,
**Atualizar grupo** consulta o recibo nesta aba; nunca dispara novo POST.
Após recarregar, confira o histórico manualmente. A chave não é salva no
navegador. Não confunda com **Delegar**, que continua sendo uma tarefa comum.
Cada motor ainda recebe o contexto de
papel e os dados que suas ferramentas autorizadas lerem.

Para desligar, pare o host e omita as opções de agentes locais, seus
argumentos locais e, se aplicável, o perfil nativo. Não apague o workspace.
Ao voltar a código antigo, use workspace separado: o cliente antigo não
reconhece o novo identificador. Não há migração nem exclusão automática.

Referências de desenho, sem importar runtime ou código: [Nightly, separação
de perfis](https://github.com/nightly-labs/openbot/blob/1775c0d866777d3773532d4171ab9eb9950030bf/src/backend/agent/provider-accounts.ts#L170-L186)
e [CopilotKit, vínculo de conta](https://github.com/CopilotKit/openbot/blob/8fbbff1d2397f9bcbb175c6c9c613bf9d13da19c/desktop/src-tauri/src/chatgpt_sign_in.rs#L325-L347).
Reutilizamos o App Server e os adaptadores internos já delimitados em vez
de manter outra implementação OAuth ou importar a pilha de desktop.
