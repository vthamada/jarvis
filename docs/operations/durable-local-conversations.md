# Conversas locais persistentes

## Uso diário e reinício

O host escolhe explicitamente um workspace. Ele mantém um único Core/store
canônico e vínculos estáveis por conversa; cookies, pareamento, CSRF e tickets
continuam efêmeros. Reiniciar não renova nem reexecuta pedidos antigos.

Workspace novo escolhido pelo operador em2026-11-15:
`C:\Users\vtham\AppData\Local\JarvisPrivate\conversations`, fora do OneDrive.
Preparado vazio, sem bancos canônicos ainda ou modelo habilitado. Os runtimes
anteriores permanecem intactos, sem varredura, importação ou migração.

Na raiz do repositório, iniciar com:

```powershell
.venv\Scripts\python.exe -m apps.jarvis_api --authorized --conversation-workspace "C:\Users\vtham\AppData\Local\JarvisPrivate\conversations" --port 0
```

Abrir o endereço loopback mostrado no terminal e usar o novo código de pareamento.
Após outro reinício, repetir o comando com o MESMO workspace e parear novamente.
A conversa selecionada reaparece; `Conversas salvas` permite criar outra, abrir
uma existente, atualizar a lista e consultar mensagens anteriores.

O comando acima não habilita modelo, voz ou ferramentas externas. Para conversar
com um motor configurado, o host precisa habilitar o perfil correspondente com
orçamento/autorização válidos. Workspace não importa credenciais/perfis, não
reabre campanhas encerradas nem amplia budgets. O consentimento por pergunta e
as ferramentas somente leitura selecionadas pelo host continuam inalterados.

## Autorização e persistência

O pareamento desta execução permite ler e continuar conversas apenas do workspace
escolhido pelo host. Não é login de pessoa, identidade de sistema operacional,
concessão de ferramenta nem acesso a outros diretórios. Manter o caminho privado.
Não expor o servidor à rede. O navegador envia só IDs opacos e cursores, nunca
caminhos, sujeitos, modelos ou identidades canônicas.

- `conversations.sqlite3`: IDs, datas, seleção e identidade física dos bancos;
  nenhum texto de mensagem, token, relatório ou resultado duplicado.
- `core/memory.db` e `core/events.db`: memória e eventos canônicos existentes.
- `.workspace.lock`: lock de processo; liberado inclusive após crash, arquivo retido.
- Marker identifica exclusivamente o formato desta aplicação.

Diretórios desconhecidos, links/junctions, hardlinks e substituições observadas
são recusados. Após inicialização completa, bancos ausentes ou substituídos no
restart são recusados, não recriados vazios. As identidades físicas não são prova
criptográfica: cópias/restaurações legítimas de backup exigem revisão explícita.
Não apagar markers/metadata para forçar aceitação. Não há migração automática
ou ferramenta de reenrollment neste recorte.

## Navegação, ferramentas e memória

Reuso escolhido: parsers e validadores existentes de exportação/readback, com
uma leitura paginada para o store ativo. O exportador offline inteiro exige bancos
quiescentes e limites históricos diferentes; executá-lo diretamente no servidor
não preservaria esse contrato. Nenhum framework ou store de mensagens novo entrou.

Lista em páginas de20 conversas, mensagens em páginas de até4 turnos completos
e limite de bytes. Mensagem não é cortada para caber. A tela mantém janela de
até12 turnos arquivados; `Mensagens anteriores` avança para os mais antigos e
`Atualizar` volta à página recente. Isso limita apresentação, nunca os registros.

Leitura usa snapshots SQLite somente leitura e confere sujeito, sessão, texto,
hashes de correspondência e quatro eventos correlacionados. Projeções de diálogo
e relatórios são reconstruídas pelos parsers existentes, independentes do perfil
atual; seus nove campos canônicos e texto integral permanecem idênticos. O schema
visual arquivado pode ser o filho diálogo/relatórios em vez da união do ticket
antigo. Não se persiste um segundo DTO nem se inventa ticket ativo para mensagens
antigas. Vínculos ausentes/corrompidos são recusados, sem backfill ou reparo oculto.

No modo persistente, emitir ticket exige `X-Jarvis-Conversation` com a seleção
confirmada (`none` antes da primeira conversa). A conferência é atômica com a
emissão. Se um POST de navegação tiver resultado incerto, a seleção antiga não
redireciona silenciosamente a próxima pergunta: atualizar o histórico reconcilia
o estado por GET. O modo efêmero legado não exige esse header.

Criar/trocar conversa é bloqueado enquanto um ticket está issued/running ou o
Core está ativo. A identidade canônica é capturada no ticket antes do worker;
trocar a seleção não redireciona um pedido já emitido. O próximo envio normal
passa pelo mesmo Core, governança, memória e ferramentas selecionadas. Conversas
diferentes não compartilham o histórico da sessão por essa navegação.

Navegar/recarregar não chama modelo, cria resumo, aciona microfone ou reproduz
TTS. Respostas/digests atrasados são descartados após saída ou troca de contexto.
O navegador não usa localStorage/sessionStorage como autoridade de histórico.

## Verificação e limites

Prova HTTP com Core/SQLite reais e provider injetado cobre ferramentas antes do
restart, nova autenticação, histórico idêntico, memória posterior, controle em
conversa separada e leitura sem inicializar Core ou consumir orçamento.
Testes cobrem69 turnos sem modelo, paginação após restart, Unicode escapado sem
recorte, corrupção, arquivos substituídos e lock durante commit tardio.
Browser07 comprova processo realmente encerrado/recriado, paginação, continuação,
controle, troca e reload; nove turnos simulados, zero modelos reais/contas.
Web completa1.610 Node e regressão integrada214 casos passaram, incluindo seleção
incerta, ticket parado recuperável e a corrida Windows de journal
nlink0 durante unlink. Só sidecars conhecidos têm essa exceção; arquivos
permanentes continuam protegidos. Gate standard da rodada passou14.027 aprovados/
124 pulados, zero falhas/erros, com1.076 fontes/13 inputs privados sem drift.
Prova HTTP adicional pós-gate passou1/1 sem mudar as fontes aprovadas: executou
novamente as duas ferramentas após restart, recuperou a declaração USER original
em seguida e absteve-se em conversa separada, mantendo turns/events anteriores.
Somente provider injetado, zero modelo real/conta. Recibo/JUnit privados
durable-history-tools-postgate-20261115-01; não somar baterias/cotas separadas.
A evidência não prova reboot físico do
Windows nem recuperação transacional de todos os pontos de um crash de energia.
Trabalho interrompido nunca é reexecutado automaticamente. Memória semântica geral,
voz/full-duplex e ativação de modelo real continuam aceites separados.

Rollback: iniciar sem `--conversation-workspace` mantém o modo efêmero legado;
o workspace e todos os históricos ficam retidos, sem remoção ou conversão.
