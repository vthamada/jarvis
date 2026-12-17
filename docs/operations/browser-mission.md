# Navegador sob demanda · piloto local

Somente para o operador em diretório privado novo, sem outros usuários.
Não faz parte dos instaladores ou do chat padrão. A autorização de leitura
vale somente para um pedido do catálogo sintético orders-v1; a autorização
independente de revisão vale para uma dupla, um grupo e uma missão. Nenhuma
concede acesso geral. A resposta é um artefato do piloto, não uma fala do
modelo nem uma nova memória de conversa.

## Montagem e uso

Use uma máquina de laboratório com Docker Linux local e recursos suficientes.
Em Windows, consulte antes `python tools/bot_workspace_preflight.py linux_container`.
O navegador tem limite de 768 MiB (acima dos 512 MiB do perfil genérico);
reserve 2 GiB adicionais para o host. Não monte a área pessoal ou o socket no
convidado. A construção usa internet para pacotes; a execução não usa rede.
Revise o Dockerfile e o worker, use só esses dois arquivos no contexto.
A tag é uma conveniência; para executar, registre e confira o ID imutável
da imagem de confiança produzida nesta máquina. Nunca use ID enviado por
agente, mensagem ou página. No Windows, use o Docker Desktop local padrão;
no Linux, o socket local de sistema. Não há fallback para Docker remoto.

Exemplo em PowerShell na raiz da candidata; pasta nova em armazenamento privado:

```powershell
docker build --pull=false -t jarvis-browser-lab:trial tools/browser_guest
$image = docker image inspect --format '{{.Id}}' jarvis-browser-lab:trial
$lab = Join-Path $env:LOCALAPPDATA ('jarvis-browser-' + [guid]::NewGuid().ToString('N'))
$opts = @('--workspace', $lab, '--image-id', $image)
python -m apps.jarvis_console.browser_mission @opts init
$id = 'browser-' + [guid]::NewGuid().ToString('N')
python -m apps.jarvis_console.browser_mission @opts submit P-101 --id $id --authorize-read --authorize-review
python -m apps.jarvis_console.browser_mission @opts work --maximum 1 --wait 10
python -m apps.jarvis_console.browser_mission @opts status $id
```

`init` cria a dupla real no Core isolado. A API Python também recebe
perfis e grupo existentes pelo host confiável. Não usar os bancos de outros
ambientes. No Linux, use os mesmos argumentos com python3 e caminhos absolutos.
Para cancelar, `cancel ID`; para retomar ou conferir uma tarefa específica,
`run ID`. Conserve o ID original se perder a confirmação. Uma chave nova é
uma nova missão. Sem opções de consentimento não há admissão. O operador
aprova antecipadamente o par, não o agente. A fila em primeiro plano admite
até oito itens por invocação, espera ociosa de até 300 s e um navegador por
banco. Não é um serviço 24/7 nem impõe limite global entre instalações.
O parâmetro --wait também limita a espera para iniciar por falta de RAM;
se a margem continuar insuficiente, retorna queued com deferred=host_headroom.
Só se volta a consultar a memória antes de reservar a execução, nunca
depois do despacho. O prazo do mandato não é prorrogado. O limite de 85 s
de uma navegação é separado da espera e da reconciliação final de até 10 s.
O código de saída 0 confirma o processamento do comando; verifique o campo
status do recibo. Apenas completed com artifact e review verificáveis é entrega.

## Escolha de revisor e acompanhamento opcional

Em laboratórios novos, o anfitrião registra as capacidades do revisor e
do especialista. Para obter uma **proposta**, execute antes do submit:

```powershell
python -m apps.jarvis_console.browser_mission @opts suggest P-101 --id $id
```

Confira missão, pedido, dupla, grupo, motivo e revisões. Se concordar,
adicione ao submit do exemplo `--proposal HASH` com o fingerprint exibido.
Não envie várias vezes nem gere outro ID para resolver uma dúvida de entrega.
A proposta não autoriza leitura, não transfere permissão e não gasta turno
de modelo. Uma troca de candidato exige nova decisão. Sem proposta, vale
o vínculo manual. O callback de escolha é uma porta de teste, não um LLM ativo.

Para acompanhar, execute em outro terminal com os mesmos argumentos do host:

```powershell
python -m apps.jarvis_console.browser_mission @opts web
```

Pareie pelo código temporário **só no endereço local impresso**. No Pulse,
abra Painel → Atividade → Missões de navegação → Atualizar missões. É uma fotografia
das 20 atualizações mais recentes desse laboratório; não é streaming. O
operador pareado pode cancelar uma missão existente. Não pode lançar um
navegador, editar o mandato, iniciar uma leitura ou trocar o revisor pela API.
O consumidor `work` continua separado; Ctrl+C encerra o painel sem cancelar
o trabalho. O servidor padrão não anuncia a capacidade. Não use o laboratório
com vários operadores ou como histórico de chat pessoal.

## Resultado e limites

- P-101 e P-202: o worker preenche o formulário, consulta e abre o detalhe
  se necessário. Até cinco passos são escolhidos pelos controles observados;
  o layout padrão roda no contêiner e as variantes inline e drawer são
  exercitadas por injeção nos testes. Ambiguidade ou repetição interrompe.
  O host só entrega o trecho observado se o verificador independente do
  revisor o aceitar. P-303: ausência explícita, parcial, sem texto criado.
- As páginas são servidas em memória. Sem cookies prévios, conta, site real,
  texto livre como instrução, código remoto ou LLM. O processo não resolve
  páginas inéditas. O revisor é uma regra de catálogo, não um parecer de IA.
- A fila registra uma reserva antes da chamada; dispatches mede reservas,
  não prova execução física. Uma queda antes da observação deixa a operação
  iniciada, sem reenvio. Após o prazo consulte run pelo mesmo ID: incerteza
  bloqueia outras aberturas. Não recicle o banco: reconciliação física manual
  obrigatória. Já em observed, retomar só a revisão, de forma idempotente.
- Cancelamento é persistido e consultado pelo broker. Enquanto a limpeza
  não for confirmada não assumir que a tarefa terminou. Só o próprio
  contêiner identificado por nome, ID, imagem e nonce é elegível para remoção.
- Decisão de reuso: adaptar a API do Playwright Python 1.56.0 (Microsoft,
  Apache-2.0) e o Chromium headless do Debian na imagem; não instalar drivers
  no Core. A leitura HTTPS existente não processa o JavaScript do formulário.
  Não importar um segundo orquestrador. O contêiner compartilha kernel:
  não oferece uma VM nem um perfil de navegador persistente por agente.
  Reavaliar versões, avisos e licenças antes de distribuir uma imagem.
- Reversão: encerrar o consumidor e não chamar o módulo. Os bancos
  operacionais e eventos de colaboração devem ser preservados. Sem autostart,
  vínculo com provedores ou mudança de configuração do usuário.
