# Experimento Codex App Server — 2026-10-29

Estado no fechamento em2026-10-30: implementação default-off e gate completo
aprovados. A campanha OAuth nova encerrou no primeiro POST200 sem Content-Type,
antes de qualquer saída aceita ou fase de memória. Não houve promoção, nova
conversa útil demonstrada ou comparação pareada. Este fechamento é documental,
posterior ao gate e à campanha; não reclassifica provas ou cotas anteriores.

## Objetivo e composição

Comparar uma alternativa pequena ao transporte atual, mantendo o Core como
autoridade de ferramentas, memória e síntese. Não instalar Nightly OpenBot,
copiar seu código PolyForm, importar outro banco ou substituir o harness nativo.
O adaptador usa o protocolo público do Codex instalado; nenhuma dependência de
runtime foi adicionada. Referências: [App Server](https://learn.chatgpt.com/docs/app-server),
[OAuth via App Server](https://developers.openai.com/siwc/token-sharing-open-source/codex-app-server)
e [limitações](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations).

O provider aceita um único USER com o contexto delimitado já construído pelo
Core e devolve texto bruto. O Core valida propostas JSON, autoriza e executa
leituras, devolve observações e publica somente a síntese canônica. Não há callback
de ferramenta executável no App Server, repair, retry ou fallback pago.
Schema por progresso é opcional; fica desligado na comparação com baseline OAuth.

Cada proposta usa processo/thread efêmeros e perfil/cwd próprios. Não retoma
histórico oculto nem usa os diretórios pessoais do Codex. Hash do executável e do
catálogo restrito são verificados; o catálogo é copiado para o runtime próprio.
O host valida modelo/provedor, modo somente leitura, política, diretório,
ausência de instruções herdadas e thread nova antes de iniciar o turno.

Pin local: Codex0.166.0-alpha.5.1,
SHA256 `3097c909fb6d5cd63510d44aceb1d42df9f6e85722a3e447e477def1ecf60e16`.
Catálogo instalado capturado offline com `debug models --bundled`; modelo mantido
`gpt-6.1-sol`, sete controles de ferramentas restritos, sem trocar pesos ou nome.
Catálogo candidato SHA256
`3ec9eea4a4401a40887243c732dd70a5184a546d315d89ca8010206666c7afee`.
Esse arquivo privado não é adicionado ao repositório. A combinação é experimental
e específica ao pin; não suporta automaticamente outras versões/plataformas.

## Descobertas verificadas sem conta

- `dynamicTools=[]` não desliga ferramentas embutidas. O catálogo e os controles
  explícitos foram necessários para observar zero ferramentas anunciadas.
- Os limites de retry HTTP/SSE não desativavam a reconexão ilimitada do CLI.
  O experimento desliga também `unbounded_connection_retries`, recuperação por
  proxy e WebSockets; nenhum retry de inferência é autorizado.
- A prova adversarial06 recebeu `function_call` desconhecido com ferramentas
  ausentes e produziu **dois POSTs**: continuação interna, não retry HTTP.
  Logo, contar apenas `infer`/`turn/start` seria insuficiente para limitar consumo.
- O relay local agora reserva no máximo um encaminhamento antes de acessar o
  token/rede. O CLI recebe uma capability aleatória local, não o token OAuth.
  Apenas o pai usa TLS verificado para o destino fixo `api.openai.com:443`.
  Propostas com modelo/configuração incompatíveis recusam; bytes válidos seguem
  intactos. Pedidos adicionais recebem409 e a saída não pode ser aceita como sucesso.
- O relay exige HTTP200, media type SSE e encoding identity. HTTP200 sem
  Content-Type continua recusado; não é inventado MIME para aceitar a resposta.
- A prova08 com CLI real/servidor sintético teve: sucesso1POST; função desconhecida
  1POST encaminhado +1tentativa adicional bloqueada; MIME ausente1POST, zero bytes
  repassados. Todos encerraram com cleanup confirmado e nenhuma conta/modelo real.
- A projeção inicial duplicava instruções. Com baseInstructions vazio e
  developerInstructions contendo o texto exato, a prova07 observou uma única
  mensagem developer e uma USER; não foi criado prompt novo para favorecer o motor.

Recibos privados preservados: `codex-appserver-schema-20261029-01/capture.json`,
`codex-loopback-policy-20261029-05-*`, `-06-unknown-function`, `-07-200` e `-08-*`.
As primeiras provas01/02 falharam antes do POST no ambiente restrito;03 tinha
oráculo que exigia array vazio em vez de também aceitar campo ausente. Não são
provas aprovadas. Não reclassificar o experimento06 depois da correção.

## Testes locais e comparação com baseline

Foco03: **122passed/0failed/0errors/0skipped**,86,701s, incluindo processos e
sockets reais com peers sintéticos, TLS/configuração, limites, cancelamento,
recusa de chamadas extras, Core/leitores/SQLite, restart, memória e controle.
Foco01 teve defeito nos IDs de um teste grande no Windows, corrigido sem retirar
o caso; foco02 tinha82passagens. As contagens se sobrepõem, não somar.

O comparador injetado executou as mesmas propostas sem schema pelos ports Codex
e ChatCompletions: mesmas instruções e contexto lógico, duas leituras reais,
fontes revisadas13/170/fixed, recall USER, controle sem marcador e replay sem
novas chamadas. Isso prova integração e paridade de contrato, não qualidade de
modelo, OAuth bem-sucedido ou superioridade de latência.

## Campanha real autorizada e limites prospectivos

Nova autorização do operador: mesma conta OAuth, `gpt-6.1-sol`, até8chamadas
sintéticas no total, renovação somente se expirada, parada na primeira falha de
autenticação/transporte, sem retry/API paga ou reutilizar cotas antigas.

A comparação completa de dois motores com memória e controle exigiria no mínimo
12inferências. Com8, a ordem será controle→memória do App Server usando duas
cópias do seed Qwen real já aceito e a mesma pergunta/fontes revisadas. O baseline
real anterior serve só de contexto histórico; não é comparação contemporânea
pareada. Não iniciar uma fase baseline sabidamente impossível com saldo<3.

Antes de qualquer conta: gate standard completo, manifest de todos os arquivos
não ignorados intacto, private helpers fixados, ambos os clones iguais e revisão
semântica original preservada. C07=N/A: o seed contém um marcador, não uma
preferência de apresentação. Nenhum aquecimento/novo seed será inferido.
Root revisará também a análise livre, não apenas a presença do marcador.

O relay garante uma tentativa upstream por proposta; o host mantém o teto global.
Token é fornecido somente da memória após admissão da sessão; refresh pertence
ao helper explícito do host. Falha/cleanup incerto encerra a campanha e pode
preservar o runtime para diagnóstico. Não prometer contenção de processos
arbitrários: este recorte usa um executável fixado e ferramentas nativas removidas.
DNS/connect/callbacks confiáveis podem não ser imediatamente interrompíveis;
cleanup não confirmado jamais autoriza aceitar uma resposta.

## Resultado terminal,2026-10-30

Standard oficial `codex-adapter-standard-20261029-01`: **13235casos,
13111passed/124skipped/0failed/0errors**,exit0,2293,547s. Todos os1008arquivos
não ignorados, inclusive MD, permaneceram idênticos antes/depois. Não houve
edição concorrente no repositório; agentes produziram análises/fixtures no ART.
Quick anterior também passou. Os122testes focados integram a suíte completa,
portanto não devem ser somados. Helpers privados adicionais:20fixtures do
coordenador e28de conta, sem conta/modelo/rede. A primeira execução privada do
coordenador falhou por cwd incorreto para o corpus; recibo01 preservado. Execução
no cwd correto passou; a entrada real passou a recusá-lo antes do gate/conta.

Provas09 com `exec_command`, `apply_patch` custom e função usaram só echo/patch
vazio. Nenhum item nativo, pedido de ferramenta ou saída de comando foi observado,
mas houve tentativa adicional local409 nos três casos:1POST upstream, cleanup
confirmado e nenhuma saída aceita. Seu oráculo mais forte terminou
`not_established`, não aprovado. A ausência de execução observada não prova que
handlers jamais executariam, nem a origem de `relay.outcome=failed`. Não alterar
os recibos. O limite de encaminhamento permanece necessário.

Conta: `codex-account-20261029-renew-01.json`, sessão realmente expirada→atual,
um único grant de refresh sob lock, mesmo perfil/host/escopo, sem login novo ou
credenciais expostas. Campanha `codex-appserver-oauth-20261029-01`: catálogo
GET iniciado/concluído uma vez e modelo selecionado; **1de8tentativas reservada,
1POST upstream,0saídas aceitas**. Primeiro controle falhou em6,344s no host,
tempo que inclui catálogo/inicialização/recusa, não latência de geração útil.

O relay registrouHTTP200, media type ausente, `response_media_type_present=false`,
`bytes_forwarded=0`, `extra_requests_rejected=0`, `cleanup_confirmed=true`,
`last_error=codex_protocol_error`. O CLI recebeu recusa local e o provider
`codex_inference_failed`, texto vazio. Core não completou a tarefa; revisão
semântica e memória não foram alcançadas. Parada imediata sem retry/API paga ou
aquecimento. Sete tentativas restantes encerradas e não reutilizáveis; tokens e
custo desconhecidos, não zero. Sem novas inferências de seed.

O resultado reproduz a classificação observada no baseline histórico, mas o
upstream deste recorte também usa **nosso relay Python HTTPS**, enquanto o CLI
fala com loopback. Portanto não é teste independente da pilha HTTPS nativa do
Codex, prova de defeito do App Server/OpenAI ou avaliação negativa da semântica
do modelo. Query/instruções/contexto de controle permaneceram equivalentes;
tratamento inclui App Server, relay e catálogo restrito. A comparação real
pareada e qualquer superioridade continuam não estabelecidas.

Auditoria `codex-appserver-closure-audit-20261030-01.json` passou por leitura:
fontes/helpers exatos, seed original e registro canônico do seed no controle
intactos, clone de memória ainda byte a byte igual, controle sem histórico/
marcador em todo o request, uma tentativa/um POST, nenhuma saída repassada,
nenhum runtime residual e orçamento encerrado. Nenhuma conta ou inferência na
auditoria. Origem definitiva do header ausente permanece não estabelecida.

Próximo P0: diagnosticar a fronteira HTTPS autenticada e o formato recebido,
preservando validação MIME/TLS e limite de consumo. Não usar os sete saldos
encerrados, renovar outra vez ou mudar endpoint para retentar automaticamente.
Prova útil com ferramentas, memória e controle continua pendente no norte atual.

## Rollback e promoção

Não configurar esse provider para manter o comportamento anterior: não há
default, registry novo, rota Web ou escolha automática de conta. Retirar a
composição experimental não muda Core, grants, memória ou respostas persistidas.
Promoção exige prova real útil em duas interações, ausência de contradições,
controle/restart e comparação apropriada. Gate e fixtures não promovem capability.
