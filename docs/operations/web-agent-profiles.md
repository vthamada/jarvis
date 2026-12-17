# Agentes criados pelo usuário na Web UI

Atualização2026-11-16: o [chat coletivo com menções e repasses explícitos](web-group-chat.md)
estende este recorte. As limitações de chat/grupos abaixo registram a entrega
histórica de15/11; para o estado atual, usar o novo runbook e HANDOFF.

Estado em 2026-11-15: primeiro recorte implementado e validado localmente.
Reaproveita perfis/grupos do serviço de colaboração e o Core existentes. Não
incorpora outro runtime, transcript, provider, scheduler ou autoridade de memória.
Os estudos de OpenBot/Grok orientam o produto; não houve cópia nova de código externo.

## Ativação e uso

Ativação explícita, somente com um workspace persistente selecionado pelo host:

```powershell
python -m apps.jarvis_api --authorized --conversation-workspace C:\Users\vtham\AppData\Local\JarvisPrivate\conversations --agent-profiles
```

Esse comando não configura modelo, conta ou voz. Sem perfil de diálogo autorizado,
é possível configurar agentes/grupos, mas não obter respostas deles por um modelo.
O modelo continua desligado por padrão. Para diálogo, manter as opções já
documentadas de --enable-native-conversation/--native-conversation-profile, um
perfil válido de dialogue ou dialogue_tools e autorização/orçamento próprios.
Nenhuma campanha anterior é reaberta. Consentimento por pergunta permanece exigido.

1. Parear com o código efêmero do servidor; não guardar código ou cookies em docs.
2. Abrir Meus agentes → Criar e organizar agentes.
3. Informar nome, papel/instruções e o modelo autorizado pelo host; Criar agente.
4. Usar Conversar para abrir uma conversa nova vinculada àquele agente. Autorizar
   a opção de conversa com modelo para cada envio; ferramentas continuam limitadas
   aos relatórios explicitamente selecionados pelo host.
5. Criar outros agentes e um grupo com 2–8 participantes ativos selecionados.
6. Após reiniciar, parear novamente e escolher uma conversa salva. O papel e os
   registros anteriores continuam vinculados, sem reproduzir perguntas ou áudio.

Há pausa/ativação. Criar uma conversa abre contexto novo, não funde históricos
privados. Para continuar a mesma memória, selecionar a conversa salva existente.
O grupo persiste participantes; ainda não oferece mensagens coletivas, menções,
delegação automática ou execução paralela. Não confundir configuração com execução.

## Contratos e limites

- Até 32 agentes e 32 grupos; nome até80, papel até2000 e título até120 caracteres.
- Modelo selecionável neste recorte: somente alias default do host. Não há escolha
  livre de provider/modelo, endpoints, caminhos, credenciais, grants ou ferramentas.
- GET /api/agents; POST /api/agents; POST /api/groups;
  POST /api/agents/agent-ID/status; POST /api/agents/agent-ID/conversations;
  GET /api/agent-context. IDs reais são prefixo agent- seguido de32 hexadecimais.
- Envelope de configuração jarvis-agent-profiles-v1. Seleção reutiliza
  jarvis-local-conversation-selection-v1; contratos antigos de histórico não mudam.
- Origin/Host/cliente/cookie/CSRF, prazos e seleção confirmada seguem no HTTP local.
  Pareamento concede acesso ao workspace do host, não autentica uma pessoa ou
  concede acesso operacional. Não expor servidor como produto multiusuário remoto.
- Perfis e grupos ficam no SQLite canônico de MemoryService, sob governança e
  auditabilidade existentes. Workspace guarda apenas afinidade conversation→agent,
  opcional/aditiva/atômica, sem texto, conta ou transcrição duplicada.
- Ticket captura identidade canônica e revisão do agente. Pausa/mudança de revisão
  recusa execução/publicação; não há fallback silencioso para JARVIS genérico.
  Mutação/navegação durante ticket issued/running é recusada; cancelar entrega não
  desfaz uma operação ou commit já realizado.
- No servidor pareado, o vencimento da sessão também sinaliza cancelamento
  cooperativo de tickets e de execuções em grupo. O sinal usa o relógio da
  sessão e é consultado mesmo sem GET. Se já vencer antes da admissão do
  grupo, não iniciar recibo nem mensagem. Depois da admissão, interromper nas
  fronteiras de leitura, continuação e repasse. Não é encerramento forçado
  de uma inferência externa nem estorno do orçamento já usado. Um histórico
  ou recibo existente continua disponível para reconciliação autorizada.
- Papel/nome são dados de contexto não autoritativos, nunca grants ou declarações
  USER. Diálogo e ferramentas usam memória da conversa selecionada e busca lexical
  se o perfil host já a habilita. Contextos de agentes não viram fatos compartilhados.
- UI escapa texto, bloqueia envios até reconciliar afinidade e descarta respostas
  tardias. POST com confirmação incerta não é repetido; atualizar agentes e
  histórico reconcilia o estado persistido. Não há localStorage/sessionStorage.

## Evidência e lacunas

Testes locais cobrem criação, grupo, papel no payload, ferramentas, memória USER,
reinício, controle sem histórico, pausa/reativação, negativas HTTP e compatibilidade
do host legado. Provider injetado: prova de transporte/isolações, não qualidade ou
obediência de modelo real. Navegador isolado com Chrome/Playwright, plugin Browser
ausente: desktop1672x942 e mobile390x844, sem overflow/pageerror/overlay ou egress.
Prova privada agent-profiles-browser-20261115-02: seis chamadas simuladas, zero reais,
dois registros originais intactos/quatro finais; perfis/grupo restaurados com novo
servidor e novo pareamento, reload somente GET, recursos próprios encerrados.
Browser03 repetiu na fonte final e confirmou bloqueio do compositor e remoção do
rascunho/consentimento/tela anterior quando a afinidade é recusada após uma troca;
recuperação pela conversa salva sem repetir inferência.1.649 testes Node passou.
Browser04 repetiu o mesmo fluxo após corrigir o guard de contexto inválido, com
sucesso e os mesmos seis chamados simulados/zero reais. Standard03 completo:
14.132 aprovados/124 pulados,14.256 coletados, zero falhas/erros,2.295,797s;
1.087 fontes/7 inputs privados sem drift. Retenção removeu apenas10.436 arquivos
de fixtures próprios (1.510.611.189 bytes lógicos), retendo JUnit e recibos.
O gate anterior detectou TypeError para object() onde o contrato exigia ValueError;
reprodução antiga foi mantida, validação tipada corrigida e67 focados passaram.
Primeira prova encontrou corrida entre painel e hidratação; correção preserva a
ordem de navegação e leitura. Recibos das falhas preservados; resultado no HANDOFF.

Pendentes: editar/arquivar perfil, avatar, catálogo de vários motores autorizados,
gestão fina de ferramentas/conhecimento, conversa coletiva/menções, fila paralela,
orçamento global de delegação e validação de equipe com modelos reais.

## Rollback

Encerrar normalmente o servidor e iniciar sem --agent-profiles. Perfis, grupos e
históricos ficam preservados; não apagar tabelas ou bancos. Conversas ligadas a
agentes não inferem sem o recurso habilitado, mas permanecem navegáveis. Nada
migra runtimes antigos, inicia modelo ou concede inferências implicitamente.
