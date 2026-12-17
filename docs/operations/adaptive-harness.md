# Harness adaptativo de leitura — candidato 2026-12-11

## Composição local

Ponto de entrada de host, não HTTP. Use uma instância exclusiva por execução
ou a exclusão mútua do host. Exige sujeito já autenticado, uma sessão
correspondente, texto e autonomia assist_only. O ambiente fornece a porta
de inferência já consentida e os caminhos absolutos de relatórios sintéticos.
A opção padrão continua ausente. Não deriva permissão do texto ou do modelo.

```python
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_dialogue import ModelDialogueConfig, with_adaptive_turn
from orchestrator_service.model_tool_loop import ModelToolLoopConfig

options = dict(port=peer, model="synthetic-natural", timeout_seconds=85,
               include_canonical_history=True)
tools = ModelToolLoopConfig(**options, reader=LocalReportReader(paths),
                            max_tool_calls=2, grounded_recall=True)
profile = ModelDialogueConfig(**options, report_tools=tools)
original = core.model_dialogue
try:
    core.model_dialogue = with_adaptive_turn(profile, request, required_reports=("a", "b"))
    result = core.handle_input(request)
finally:
    core.model_dialogue = original
```

Para tarefa aberta, omita required_reports. A lista só define obrigações
naquela requisição, nunca concede leitura. Sem requisitos, o modelo pode
responder sem ferramenta. A instrução de resposta não autoriza ações reais.
Para um provedor local compatível com saída estruturada, selecione o provedor,
modelo e evidence_mode correspondentes nos dois níveis do perfil. A variante
JSON de escolha exige grounded recall e não habilita native_tool_calls ou
bound_tool_progress. Nenhuma conta real é necessária para a suíte.

## Contratos

V5.1 (revisão separada): com fontes obrigatórias lidas e citação inexata,
descartar toda a síntese e a recordação. Se o restante da proposta é válido,
publicar somente uma parcial com trechos montados pelo host. O motivo
`citation_not_exact` é preservado no evento de término. Não recuperar de
erro de identidade, prazo, cancelamento ou falha de privacidade. Não se
aplica a tarefas abertas. O rótulo público continua `report_gap`.

Persistência: uma lista de eventos do mesmo turno no repositório SQLite
nativo usa uma transação. Conflito de identidade invalida o lote inteiro.
Isso não agrupa a memória e os eventos em uma transação distribuída.
O espelho continua após o commit. Um evento, gravadores personalizados e
outros bancos mantêm o caminho individual. O limite do loop não inclui
todo o tempo de persistência. Ver `test_event_batch.py`.

Na escolha adaptativa, `continuation.required_unread_resource_ids` contém
somente a interseção das obrigações explícitas com o catálogo ainda legível,
em ordem de catálogo. Não é uma permissão. Se houver fonte obrigatória legível
pendente, a única proposta solicitada é leitura. Se faltarem apenas fontes
inacessíveis, o Core devolve trechos já verificados como parcial ou recusa
sem evidência. Não usa uma fonte opcional no lugar da que falta. Em tarefa
aberta o campo é vazio; a escolha entre resposta e ferramenta segue do modelo.
No provedor estruturado local sem fala anterior de usuário, o ramo de memória
aceita apenas ausência com campos nulos. O Core valida a proposta recebida
independentemente do formato solicitado ao provedor. Reverter a opção de
turno adaptativo preserva a entrada anterior e não apaga sessões.

O Core mantém identidade, memória canônica, limite de autonomia, decisão
de governança, síntese e gravação. A solicitação vinculada tem um envelope
mínimo compatível com o contrato de plano, sem estratégia executável,
workflow ou indicação de especialista. As proteções para marcadores de
risco permanecem; não há autoridade para executar operações nem para
decidir permissões a partir do histórico. O novo ramo reutiliza a extensão
de proposta/observação existente em vez de embutir um agente externo.
O caminho de linguagem natural não substitui os de missão, confirmação,
LangGraph, agente de grupo ou fonte de conhecimento já revisada.

O limite do loop é uma proposta inicial e no máximo uma continuação por
leitura. A decisão pela leitura é do modelo; política, seleção de recursos e
consumo único são do host. O catálogo não é uma lista de obrigações.
A restrição de fonte obrigatória verifica observação e citação, não a verdade
semântica de toda conclusão. O evento response_synthesized é a referência
de status: model_dialogue_status para fala ou model_tool_loop_status para
relatório. A falta de fonte obrigatória, falta de citação de uma das fontes,
leitura ausente ou não admitida após progresso válido pode gerar partial
com report_gap e trechos locais, sem reproduzir a declaração de sucesso
do modelo. Cancelamento, mudança de contexto, falha de integridade ou prazo
não autorizam publicar uma parcial. Um pedido duplicado não é executado de
novo. Não há retomada de uma inferência intermediária interrompida.

## Validação e rollback

- Executar python -B -m pytest tests/integration/test_adaptive_harness.py
  tests/unit/test_harness_reply_format.py e o gate standard no candidato.
- Rever [recibos](receipt-harness.md), [colunas CSV](projected-report-reader.md),
  [delegação](harness-delegation.md) e [comparador](harness-evolution.md).
- Retornar o perfil original desativa o novo ramo; não migrar nem apagar
  histórico. Não ligar a opção à projeção Web antiga: ela distingue
  relatórios por intent e ainda não representa partial como entrega útil.
- A rota derivou da observação dos loops Pi e Hermes: uma escolha do modelo
  com protocolos locais, sem importação de código, novo runtime ou custo
  de um classificador de intenção por inferência. Governança por efeito,
  deduplicação e auditoria continuam sendo do JARVIS.
