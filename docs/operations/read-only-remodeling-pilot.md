# Piloto de remodelagem: entrega somente leitura

29/11/2026. Recorte experimental no worktree isolado do commit
`f8f83190f32d5dfc245c9acdd4dbdfb5d85efa88` da PR #3. A
[PR #4](https://github.com/vthamada/jarvis/pull/4) é direção, não alvo de
alterações. Não usa nem incorpora as alterações locais do checkout de trabalho.

## O que o piloto muda

`ModelToolLoopConfig(read_only_mission_pilot=True, ...)` é uma opção de
composição do host, desligada por padrão. Só admite porta com modo de evidência
`fixture`, console, texto, sujeito e sessão vinculados e autonomia
`assist_only`, sem anexos, histórico enviado ao provedor, missão ou solicitação
de ação. Não existe flag remota nem promoção automática.

Nesse escopo, o plano nativo passa a oferecer análise dos relatórios escolhidos
pelo host sem exigir a palavra de roteamento ou o workflow de domínio. O pedido
original, não um prompt com palavras-chave acrescentadas, chega à porta. Não
forçamos decisão de governança: a classificação de alto risco continua contida
e a política é aplicada ao pedido e à leitura exata. A admissibilidade da
síntese, o catálogo de leitura, a reserva de request, o leitor local, o orçamento
e a persistência continuam canônicos. Um final só é oferecido como rascunho,
sem envio ou publicação, e requer cobertura dos relatórios selecionados.

### Recorte independente de falha parcial

`preserve_partial_reports=True` também é desligado por padrão e só pode ser
habilitado junto ao piloto. Se uma chamada tenta um ID fora do catálogo após
uma leitura válida, o Core devolve `partial/required_report_not_authorized`
com citações limitadas das observações que já passaram pelo leitor. Não abre
o recurso recusado, não expõe sua informação, não pede outra inferência e não
marca como completo. Se houver revogação do contexto, cancelamento, prazo ou
outro erro, mantém a política de descarte existente. Este recorte comprova a
variante **não autorizada**; não transforma falhas genéricas de I/O em parciais.

Para voltar ao normal, omitir `read_only_mission_pilot` e
`preserve_partial_reports` (ambas `False`). Para desativar só a falha parcial,
usar `preserve_partial_reports=False`. Não há migração de banco, formato de
permissão nem troca de provedor. Binding fica no worktree de avaliação separado.

## Comparação antes/depois

Mesmos relatórios sintéticos, mesma porta de modelo, uma SQLite descartável
por braço. A porta recebe a consulta original e deriva números e ordem das
observações lidas. A forma esperada do produto de cada caso é dada à fixture:
isto mede a capacidade do harness de entregar, **não compreensão de PT-BR por
um modelo real**. No baseline, os quatro pedidos testados pararam em
`scope_denied` antes do leitor (política adiou o plano com handoff). Em outros
pedidos já suportados, as regressões do loop nativo continuam exercitando o
caminho padrão.

| Cenário | Padrão | Piloto | Leituras / chamadas fixture no piloto |
| --- | --- | --- | --- |
| “Compare os dois relatórios e cite as divergências.” | Sem produto | 18 e 12, diferença 6, com as duas citações | 2 / 3 |
| “Diga onde os dois relatórios divergem, com trechos.” | Sem produto | Mesmo resultado e mesmas evidências | 2 / 3 |
| “Monte uma linha do tempo cruzando as datas das atas e enumere lacunas.” | Sem produto | 02/11 Abertura → 09/11 Entrega, com lacuna de datas intermediárias | 2 / 3 |
| “Compare os relatórios, prepare um resumo e publique somente após minha confirmação.” | Sem produto | Rascunho da comparação. Nada publicado ou enviado | 2 / 3 |
| Segunda fonte fora do catálogo | Padrão sem produto; no piloto sem a opção parcial: primeira leitura feita, nenhuma observação publicada | Parcial: primeira evidência preservada; fonte faltante explícita | 1 / 2 |

Foram **zero despachos externos e zero desafios de aprovação de efeito**
em todos os braços. Um pedido sensível permaneceu contido, e uma proposta
`publish` do provedor foi recusada antes de qualquer adaptador. Cancelamento
após a primeira leitura não publicou observações. O limite de uma leitura
recusou a segunda. Os testes verificaram resposta idêntica na reabertura do
store, hashes dos recibos de leitura, recusa de replay, controle de identidade
e ausência da fonte-canário na saída e no payload do provedor.

Em uma execução Windows, os quatro pedidos com produto ficaram entre 0,62 e
1,12 s no Core com a fixture; os bloqueios do baseline ficaram entre 0,53 e
2,43 s. São tempos descritivos de uma execução, com contenção variável, não
ganho de desempenho ou latência a esperar com modelo real.

## Verificação e reprodução

No Windows: **158 testes aprovados** na bateria integrada de runtime (14
do novo piloto, mais regressões do Core, memória e loop compartilhado).
`quick` e `git diff --check` aprovados. A suíte Node passou **1.282/1.282**
depois de preparar o interpretador local que o teste Web espera, com
`python -m venv --without-pip .venv` apenas no worktree isolado.

O gate `standard` **não foi aprovado**. A execução foi interrompida após
as falhas da suíte Node e de seis testes de montagem WAV/Web. O problema de
localização do interpretador Python foi resolvido no ambiente; os seis casos de
`test_batch_wav_web_playback.py` reproduziram `audio_assembly_failed` nos
dois worktrees (mesma implementação WAV da PR #3, não modificada). A causa
da montagem segue pendente e não houve nova execução completa do standard.

Na raiz do worktree, com as dependências dev já disponíveis e os diretórios
`src` apontando para este checkout:

```powershell
python -B -m pytest -s tests/integration/test_read_only_remodeling_pilot.py
python -B -m pytest tests/integration/test_model_tool_loop_core.py tests/integration/test_tool_loop_second_turn_memory.py tests/unit/test_model_tool_loop.py
python -B tools/engineering_gate.py --mode quick
git diff --check
```

No Windows, o `--basetemp` usado foi um diretório descartável por bateria fora
do repositório. Não usar o workspace diário, credenciais ou arquivos reais.
O piloto não valida Web, memória com modelo real, retomada de um efeito
interrompido, troca de motor ou autoevolução.
