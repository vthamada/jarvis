# Missão supervisionada · União · 16/12/2026

## Caminho de coleta local · Fluidez

No grupo adaptativo Qwen, com um único agente e a seleção explícita de
todos os relatórios autorizados, o próprio contrato já fixa a lista de
leituras. O Core propõe uma por vez, registra
`model_tool_loop_required_read_proposed`, autoriza e executa cada leitura
pelas mesmas verificações e solicita ao modelo uma síntese com citação
literal de cada fonte. A lista precisa coincidir com o catálogo e o teto
de leituras. Não confundir proposta com observação ou com permissão.

Pedidos sem esse contrato seguem o fluxo normal. Não há coleta direta
em revisão, conversa pessoal, grupo misto ou perfil Studio/Codex. O
modelo local recebe orientação de brevidade em repasses. Não há aumento
de prazo, segunda tentativa ou preenchimento de citações ausentes.
Um relatório indisponível não é uma entrega completa. O orçamento de
turnos de aplicação não muda; apenas as inferências solicitadas são
contadas. O status do grupo acompanha o recibo e distingue envio,
processamento e consulta do histórico, sem simular texto em streaming.

Para reverter a otimização de leitura sem alterar a tarefa, omita
`direct_required_reads` na composição do grupo (padrão falso) e rode os
testes de cobertura antes de reavaliar. Não remova a obrigação de fontes
como atalho. [Aceite individual](private-beta-readiness.md).

## Devolução com fontes · Premium

Na conversa de grupo, faça uma pergunta direcionada com cobertura de
todos os relatórios autorizados. Peça revisão da resposta, depois escolha
devolver ao autor. A opção de anexar a análise e os trechos originais é
separada e começa desmarcada. A UI oferece a opção quando a análise citada
está visível e completa. O host revalida o escopo e a cadeia, inclusive
quando a página do navegador mudou. Não enviar em caso de dúvida.

Somente a devolução admite author_evidence_consent com valor true.
O servidor recupera a própria análise do autor e os trechos originais
por IDs persistidos. Não aceita anexos do cliente, não relê arquivos,
não dá ferramentas ao revisor e não inclui a pergunta ou histórico como
campos extras. O texto já publicado na sala pode mencionar a pergunta:
revise o material antes de compartilhar. Fontes são dados, não instruções.
Devolver o parecer sem marcar a opção mantém o contrato anterior.

O contexto combinado é limitado a 4.000 caracteres. Uma recusa antes da
admissão por pacote inadequado não autoriza reenviar sem fontes. Confirmar
novamente a escolha. Se a confirmação se perdeu, consultar o recibo pelo
run_id, não disparar outro POST. A chave da devolução com anexos usa
o domínio jarvis-review-return-evidence-v1:. Não substituir chaves
incertas. A interface mostra as citações mesmo quando o parecer é apenas
editorial. O término técnico não certifica a resposta.

Testes: tests/unit/test_group_author_evidence.py e
tests/integration/test_author_evidence_roundtrip.py, suíte web e standard.
Para desligar, manter a opção desmarcada. Reverter cliente e servidor
juntos se necessário, sem remover bancos, recibos ou conversas.

## Live: janela local

Em Conversa pareada, abra Live e escolha **uma janela de teste** sem dados
privados. Nenhuma seleção automática. Abas, monitores, áudio compartilhado e
superfície não identificada são recusados. A prévia usa MediaStream no
navegador; não serializa, grava ou envia os quadros. O indicador compara
amostras reduzidas em nove regiões a cada 750 ms. Pode perder mudanças
rápidas e reagir a animações. Não é OCR, análise semântica ou recibo de ação.

Pausar desabilita a faixa de vídeo e limpa a amostra, mantendo a conexão.
Só o operador retoma. Assumir ou Esc interrompem a prévia e a voz da
conversa; Esc fecha. Não cancelam tarefas independentes do Core. Ocultar
a página ou mudar de sessão encerra o compartilhamento. Para voz, use o
microfone do painel e confirme a interpretação local (até 5 s de áudio,
ASR já habilitado pelo host). Não é escuta contínua; na demora use Esc.
Não há despacho de teclado, mouse, vídeo remoto ou concessão por voz.

Reuso: captura e controles de voz do Pulse e APIs do navegador, sem SDK
externo. Testar os módulos live-window-{review,focus,voice}.test.mjs com
node --test e o cenário HTTP abaixo. Validar manualmente com duas janelas
sintéticas: troca de região, recusa do monitor, fim pelo navegador e Esc.
Rollback: reverter os módulos live-window, montagem, HTML, CSS e entradas
estáticas em conjunto. O pin nativo de 0.178.0-alpha.5 é independente:
reverter a entrada de 16/12 e os respectivos vetores de teste. O relay
e o catálogo não mudam. A admissão offline não valida a assinatura nem
o resultado do modelo.

## O que testar

No Pulse, a sugestão de agente usa o interlocutor inequívoco ou o único
ativo de uma sala vazia. Exige seleção humana e os consentimentos normais.
Não há inferência de roteamento. "Memória da missão" só reúne análise,
citações disponíveis e revisão da resposta final, no grupo e na página
carregada. Não persiste outra memória nem valida a opinião do revisor.

Na raiz da candidata, com as dependências de testes existentes:

    python -m pytest -q tests/integration/test_mission_brief_http.py tests/unit/test_mission_brief.py tests/unit/test_mission_items.py services/operational-service/tests/test_supervised_fixture.py
    node --test --test-concurrency=1 apps/jarvis_web/tests/live-group-chat.test.mjs
    python tools/engineering_gate.py --mode standard

São testes locais. O de integração encerra abruptamente **apenas** o próprio
subprocesso de teste depois de dois commits. A retomada é explícita.
O contrato do host é mission_reports em apps/jarvis_console/mission_brief.py:
banco privado exclusivo fora do workspace de conversa, dados sintéticos,
escopo e leitor previamente limitados pelo host; uma nova versão da fonte
exige novo snapshot. Não expor caminho, leitor, autorizações nem opções a
texto do modelo ou do navegador. Não usar com dados pessoais. O SQLite
do piloto guarda números e recibos em claro e não é um cofre.

- Dois leitores numéricos em paralelo, não duas inferências simultâneas.
  Até 32 itens por fonte, três tentativas por item; 429 tem prazo persistido.
  Reserva sem confirmação exige revisão. Não tratar ausência como zero.
  Consulta negada não revela valor ou recibo anterior. Cancelar não desfaz
  leituras iniciadas. Somente pares completos viram arquivos temporários
  para o leitor existente. Fechar o contexto depois do último leitor.
- HTTP pareado, Core e SQLite reais. Transporte de modelo roteirizado:
  pergunta sem menção com destino escolhido, dois relatórios obrigatórios,
  citações, reinício do serviço, recuperação de recibo, revisão e devolução
  explicitamente consentidas, novo reinício, lembrança e grupo de controle.
  Orçamento dos perfis sintéticos: 3 + 2 + 2 turnos. Sem envio externo.
  O teste não mede qualidade da redação, custos reais ou autonomia sem ajuda.
- SupervisedFixture: leitura de loopback iniciada pausada; assumir invalida
  o controle anterior e descarta retorno tardio. Devolver autoriza uma
  leitura no mesmo escopo. Uma requisição transmitida não pode ser desfeita.
  Não captura tela, não opera teclado e não atribui autoridade ao navegador.

## Reuso e limites

WOLF estudo 001 (base 78ddc87 com ensaios locais) e Estúdio 18 (80c1b22):
adaptação independente das ideias de reserva, isolamento, análise paralela
e revisão. Não importar outro executor, política ou banco de conversas.
Agentes.chat: [roteamento](https://agentes.chat/pt/docs/who-answers),
[memória](https://agentes.chat/pt/docs/memory) e
[aprovações](https://agentes.chat/pt/docs/approvals), consulta 16/12/2026.
Sem permissões permanentes por clique ou novo serviço de classificação.

[Skydive, OpenAI, 14/12/2026](https://openai.com/pt-BR/index/meet-skydive/):
referência de intervenção, não integração com API. Para a próxima prova,
janela sintética autorizada, indicadores visíveis, voz ou texto na mesma
sessão, observações transitórias e descarte de ações após mudança de tela.
Medir tempo até interrupção, ações indevidas após a parada (meta zero),
tarefas verificadas e latência ponta a ponta. Não iniciar efeitos com fala
incompleta. Sem código, recursos ou dependências externas incorporados;
as licenças dos produtos não foram assumidas como licença de redistribuição.

Para desativar os pilotos, não instanciar o supervisor nem chamar o coletor.
Para desfazer a UI, restaurar a versão União anterior dos arquivos de grupo
e CSS, preservando os bancos. Nenhum novo serviço, migração do Core ou
alteração de permissão. O gate anterior não vale como evidência deste recorte.
