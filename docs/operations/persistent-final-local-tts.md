# Sintese persistida -> TTS local explicito

## Voz real adiada pelo operador; conversa browser comprovada — 2026-11-06

Operador informou que não haverá RAM suficiente agora. Não iniciar síntese nesta
rodada nem reduzir minimum_available_ram_bytes=5GiB. R0/preview/L02/perfil ativos
preservados; candidato Qwen0.6B/ICL/L02/seed42 e texto canônico51chars preparados,
cinco checks passaram, sem SDK/pesos, aquecimento, TTS/ASR, upload/download ou apps
pessoais fechados. Não há novo áudio, ganho de naturalidade/latência ou voz aprovada.

Campanha de texto web-natural-tools-live-20261106-01 passou6/6turnos nativos:
comparação de duas fontes automática, lembrança USER após ferramentas e controle
sem histórico, mesmo Core/store/quatro finais. Desktop/mobile e recuperação sem
reenvio conferidos; recursos próprios encerrados. Não é prova de fala ou microfone.
Standard02 passou13.735pass/124skip e freezes; diagnóstico Windows ficou só na
fixture, com mesmos prazos/critério/produção. Causa do primeiro evento não explicada.
Retomar uma síntese curta e comparação auditiva com R0 apenas sob admissão segura;
não tocar uma gravação como fallback para texto diferente nem trocar perfil por suposição.

## Preparação da fala canônica e limite de RAM — 2026-11-06

Script privado voice-canonical-proof-20261105.py validou, somente leitura, a
resposta real anterior: “A primeira frase que você enviou foi: ‘Olá, JARVIS!’”.
Projeção exata de51 caracteres, vínculo com row/eventos canônicos, referência
L02/ICL/seed42 e hashes de R0/preview/perfil/DBs conferidos; cinco checks passaram.
Não é ainda prova de síntese, qualidade vocal ou voz na Web UI.

Preflight real-voice-20261105-02 foi adiado com2,33GiB disponíveis contra5GiB.
Rechecagens oscilaram; nova medição2,72GiB, ainda abaixo da guarda. Nenhum SDK/pesos,
aquecimento, TTS/ASR, upload/download, mudança de voz ativa ou aplicativo pessoal
fechado. Script admite uma síntese curta supervisionada somente após revalidar
RAM, com prazo300s e sem retry; não foi acionado. R0 permanece controle, não fallback
de texto arbitrário. Recursos de browser/modelo e TTS devem ser serializados.

Browser real de texto fechou parcial em4/6 turnos por espera do cliente30s,
embora o Core tenha concluído a comparação; recuperação GET não inferiu novamente.
Novo ajuste/testes/gate/prova autorizado, sem misturar esse resultado com voz real.

O gate completo da correção da UI falhou no processo sintético normal-base de
test_voice_worker_lifecycle_windows: nenhum READY/ACK/capture-ready em7s, stdout
vazio e stderr descartado. Reprodução única0,702s passou com stderr preservado;
origem do primeiro evento segue indeterminada. Não houve SDK/áudio/conta nesse teste,
nem evidência para culpar RAM ou atribuir correção ao patch JavaScript. Preservar
diagnósticos da fixture, mesmos prazos7s/8s e confirmação de saída antes de cleanup.
Instrumentação limitada foi acrescentada somente ao teste: stderr4.096bytes,
etapa allowlisted64bytes e returncode/elapsed/existência de metadados, sem payloads;
três checks de diagnóstico e quatro processos sintéticos passaram (7/7), Ruff passou.
Produção intacta; a causa original não está explicada. Novo gate diagnóstico exigido.

## Conversa HTTP comprovada; voz real permanece separada — 2026-11-05

Nova campanha autorizada natural-tools-live-20261105-01 passou6/6turnos nativos
com gpt-6.1-sol:saudação, duas leituras/citações, lembrança USER após ferramentas
e controle sem histórico; mesmo Core/store,4finais persistidos. Sem API paga,
retry ou novo login manual. Isso é prova HTTP com modelo real, não de browser,
microfone ou TTS real. Não houve síntese, ASR, aquecimento, upload/download ou
troca de perfil/áudio R0 nesta campanha. Última RAM4,04GiB<guarda5GiB continua
evidência para adiar TTS, não reserva permanente nem afirmação de uso em tempo real.
Fonte/runtime/testes sem drift após standard03, quick pré-prova aprovado;
encerramento completo auditado. Próxima fala real exige teste próprio com condição
segura e revisão humana, sem tocar a R0 como fallback para outro texto.

## Continuidade segura — 2026-11-05

Conversa com ferramentas passou standard03 (13.732pass/124skip), mas a prova
nativa encerrou antes do modelo por perfil JarvisPrivate/codex-native ausente.
Usuário depois autorizou recriação/login apenas; perfil novo autenticado sem
inferência,0turnos e conta humana confirmada. Nenhuma credencial importada ou síntese
improvisada. Atualização autorizada do
executável Codex só acrescentou digest revisado, sem tocar em voz.
RAM inicial1,06GiB; rechecagem após gate/login aproximadamente4,04GiB disponíveis,
ainda abaixo da guarda5GiB.
Sem SDK/pesos carregados, aquecimento, síntese, upload, download, voz ativa/R0
substituída ou aplicativos fechados. Liberar disco não comprova liberar RAM.
O candidato continua preparado/não selecionado; perfil ativo e áudios preservados.
Latência/naturalidade novas continuam não comprovadas. Mesmo rollback e limites.

## Admissão opcional de RAM e candidato R0 — 2026-11-04

LocalFinalTtsConfig.minimum_available_ram_bytes=0 preserva o comportamento anterior
e não consulta a RAM. O perfil privado do host pode selecionar um inteiro
0<=valor<2**63; bool/float/negativo/overflow são recusados. Nunca é parâmetro do
navegador. Quando habilitado, preflight recusa RAM insuficiente ou medição inválida/
indisponível antes de assets/SDK/worker. Windows usa GlobalMemoryStatusEx64bytes;
POSIX suportado usa páginas físicas disponíveis, sem subprocesso/modelo para medir.

Web permite o campo opcional em tts e revalida antes de cada síntese, não só no boot.
CLI mantém a final textual persistida/auditoria ao recusar; não chama o Core outra
vez. Rollback:omitir campo ou usar0. Isso é admissão momentânea, não reserva de RAM,
monitor de memória em voo, medição de VRAM ou garantia geral de ausência de OOM.
Testes novos28; regressão403pass/0fail/0skip e Ruff. Standard natural-tools01
passou13.704pass/124skip; standard02 após a correção de contexto falhou em timeout
de retomada durável (530pass/8skip/1fail), sem nova inferência ou síntese. Limpeza da
Temp priorizada; referências/áudios e recibos fora dos alvos. Outro gate ainda necessário.

Foi preparado candidato privado derivado da R0 aprovada:Qwen3-TTS0.6B/ICL,
L02 integral/transcrição humana confirmada/seed42 e guarda5GiB, sem ASR. Não foi
selecionado como perfil ativo nem comprova reprodução bit-idêntica da R0. O antigo
.research/voice-lab/web-voice-profile.json permanece intacto:usa caminhos anteriores
à movimentação e referência x-vector/baseline, não esse candidato. Não iniciar voz
com esse arquivo antigo por suposição. Perfis privados/áudio não entram no Git.

Preflight real adiou a geração:1.426.329.600bytes disponíveis<5.368.709.120 exigidos;
rechecagem após gate01:1.022.345.216bytes disponíveis (0,952GiB), ainda insuficientes.
zero sínteses, aquecimentos ou SDK/pesos carregados. R0/L02/preview preservados por
hash; nenhum aplicativo foi fechado. Recibos real-voice-20261104-01 privados.
GGUF1.7B anterior usou x-vector e não substitui a R0/ICL por ter runtime diferente.
Nenhum ganho de naturalidade ou latência foi medido nesta continuidade.

Próximo teste seguro:com RAM suficiente, uma resposta canônica curta pela referência
correta, tempo ponta a ponta/duração do áudio e R0 como controle de audição, seguido
de revisão humana. Nunca tocar R0 gravada como fallback de texto diferente. O novo
diálogo com ferramentas narra só reply/analysis literal do ticket validado, não
recordação técnica nem prefixo canônico; a prova browser usou tom simulado, não TTS.

## Reuso de referência por lote — 2026-10-28

`LocalFinalTtsConfig.reuse_voice_prompt=False` preserva o caminho anterior. O
perfil privado do host pode definir `tts.reuse_voice_prompt: true`; a validação
exige bool exato, engine Qwen e batch. CLI/adaptador persistente e Web encaminham
a opção somente se habilitada, para o reuso já existente no worker por lote.
Não existe opção equivalente fornecida pelo navegador, worker residente ou
streaming novo. Testes sintéticos308 passaram; não houve nova síntese, alteração
de áudio/R0 ou ganho físico medido. Para respostas de um segmento, não se espera
economia por evitar condicionamentos entre segmentos. Rollback: omitir o campo.

## Escopo MB224

MB225 acrescenta modo batch opt-in para finais longas, sem alterar o single
documentado aqui. Veja [lote integral e seus limites](full-final-local-tts-batch.md).

MB224 done no recorte local, gate standard global Windows passou. Este fluxo
estende `transcript-review` do
MB223: documento/transcricao revisados -> Core persistente -> final canonica ->
laboratorio local Chatterbox ou Qwen. O laboratorio e complemento de saida;
nao interpreta pedidos, nao substitui o Core nem adquire autoridade de ferramenta.

Nenhum modelo, referencia humana ou dispositivo de audio foi acionado pela
implementacao/testes. Evidencia sintetica e marcada `fixture`; nao prova qualidade
vocal, autenticidade do falante, inferencia real ou aceite perceptual.

## Uso explicito

O caminho sem flags TTS permanece textual. Para uma nova interacao, forneca por
stdin o envelope MB223 e autorize o turno e a fala separadamente. Exemplo
PowerShell 7, com caminhos **ilustrativos** (nao arquivos distribuidos):

```powershell
Get-Content -LiteralPath C:/JarvisPrivate/handoff.json -Raw -Encoding UTF8 |
  .venv/Scripts/python.exe -m apps.jarvis_console --format json transcript-review `
    --authorized --include-content --tts-authorized `
    --tts-engine qwen3_tts `
    --tts-reference C:/JarvisPrivate/reference.wav `
    --tts-model-dir C:/JarvisPrivate/qwen-model `
    --tts-python C:/JarvisPrivate/qwen-venv/Scripts/python.exe `
    --tts-show-output-path
```

O operador deve ter direito/consentimento para usar a referencia. Nada seleciona
automaticamente a gravacao humana, baixa pesos, autentica conta ou usa chaves.
Modelos/SDKs devem estar preparados localmente. Para Chatterbox use
`chatterbox_pt_br` e, quando exigido pelo SDK preparado,
`--tts-sdk-source-dir` com raiz local explicita. `--tts-device cpu` e padrao;
`cuda:0` exige selecao explicita. Nenhum playback automatico.

Use apenas executaveis, SDKs e pesos confiaveis. Ambiente de subprocesso
separado nao e sandbox de sistema operacional: este recorte nao prova que
codigo arbitrario de um SDK selecionado e incapaz de acessar o host ou a rede.
O adapter nao baixa dependencias nem garante essa seguranca por validar paths.

Opcoes de qualidade existentes: `--tts-voice-profile baseline`,
`chatterbox_conversational`, `qwen_icl` ou `qwen_icl_draft`,
`--tts-reference-start`, `--tts-reference-duration`, `--tts-seed`.
`qwen_icl` exige `--tts-reference-transcript` exata da janela e
`--tts-transcript-confirmed`. O perfil draft exige transcricao nao confirmada
e continua experimento, nao voz aprovada. Transcricao de referencia em argv
pode ser visivel no historico do shell e na lista de processos: nao passe
segredos e nao use esta opcao quando essa exposicao for inadequada.

Todas as opcoes TTS sao recusadas sem `--tts-authorized`; esta autorizacao nao
substitui `--authorized`. JSON importado nao pode selecionar arquivos/modelos.
Consulte tambem [o fluxo textual](reviewed-transcript-web-to-core.md).

## Fronteiras e falhas

- Configuracao/consentimento sao validados sem IO antes de ler stdin. Envelope
  valido precede preflight readonly dos paths, WAV, pesos e janela; nenhum
  bootstrap Core ocorre para configuracao/fonte invalida.
- Paths devem ser locais, absolutos, sem travessia, redirecionamento, dispositivo
  ou rede. Referencia e SDK/pesos nao sao abertos para escrita pelo adapter.
- Apenas a final exata vinculada ao request, resposta, memoria e eventos locais
  pode chegar ao laboratorio. O pedido revisado nao vira texto de TTS.
- Falha/timeout/cancelamento de TTS nao desfaz turno ja persistido, nao reenvia
  Core e nao tenta outro motor. A final textual permanece canonica.
- O modo single tem limite600 codepoints por final. Acima dele a fala e
  recusada, sem abreviacao/truncagem. O modo `--tts-batch` MB225 usa limites
  separados; nao confundir integridade estrutural com qualidade vocal aprovada.
- Audio declarado como sucesso deve existir, ser WAV mono valido e concordar
  com duracao/rate/digest e binding do resultado. Parcial nao e sucesso.

`--include-content` permite mostrar texto/final somente se o redator aceitar;
conteudo sensivel e omitido integralmente. Fallback disponivel significa que
o texto esta preservado, nao que sua exibicao privada foi autorizada.

Codigo de saida0 confirma o handoff textual concluido, nao a existencia de
audio: inspecione `tts.status` e `tts.artifact_available`. Falha vocal preserva
esse sucesso textual; erro previo ao Core continua recusado pelo console.

## Onde fica o audio

O laboratorio cria uma pasta propria no diretorio temporario do sistema.
Metadata normal nao mostra paths nem digests. `--tts-show-output-path` solicita
um **localizador relativo seguro**, nao suspende a redacao de paths privados.
Quando disponivel, `tts.output_location` contem `base=system_temporary_directory`
e `relative_path=jarvis-voice-lab-<run>-<suffix>/sample.wav`.

Para resolver o localizador no mesmo computador/processo de configuracao:

```powershell
# Use o relative_path retornado pela sua propria execucao, sem inventar run/suffix.
Join-Path ([System.IO.Path]::GetTempPath()) 'jarvis-voice-lab-<run>-<suffix>/sample.wav'
```

Diretorios temporarios podem ser removidos pelo sistema; este fluxo nao exporta
automaticamente para Downloads, nao publica arquivo no servidor Web e nao toca
clipboard. Artefatos de laboratorio podem conter audio, referencia preparada e
metadados/textos de trabalho: trate a pasta inteira como privada. Nao afirmar
retencao segura, limpeza automatica ou criptografia que o laboratorio nao oferece.

## Observabilidade, validacao e rollback

Os eventos `local_final_tts_requested` e `local_final_tts_finished` sao locais
e sem texto/path/hash; eventos existentes de
governanca, sintese e memoria continuam soberanos. Falha de auditoria impede
promover audio a sucesso. Os stores de Core humanos nao sao usados pelos testes.

542 testes focados passaram/zero skips: baterias unitarias adversariais,
parser/CLI, Core real com SQLite/restart e laboratorio injetado. Gate `standard`
global Windows passou.93 testes do adapter,154 de opcoes e57 E2E novos;
238 regressoes relacionadas completam a bateria focada. Nenhum skip nela;
o gate global tem skips opcionais/plataforma, nao e campanha real de modelos.
O caminho com final curta usa test double explicito de sintese, nao modelo real;
Core nativo sem esse double tambem precisa provar preservacao da final longa.

Rollback: nao fornecer flags TTS. O fluxo MB223, final e memoria persistente
continuam funcionando. Nao e necessaria migration, promocao de capability,
API mutante publica, alteracao de auth ou troca do cerebro do sistema.
