# Graphify no código do JARVIS: experimento sem modelos

## Decisão

Manter como complemento experimental de navegação técnica. Não substituir rg,
busca de memória, memória canônica ou Core. Não instalar skill global, servidor
MCP ou dependência no runtime. Cinco perguntas estáticas não demonstram melhor
harness, respostas factuais, recordação ou ganho agêntico.

## Proveniência e escopo

Pedido: somente código, sem chamadas a modelos, comparando com busca atual de
código por rg/leitura de fontes. Não é comparação com recuperação semântica
de memória do JARVIS. Nenhum chat, áudio, segredo ou banco entrou no corpus.

- Projeto: [Graphify-Labs/graphify](https://github.com/Graphify-Labs/graphify).
- Pacote oficial [graphifyy0.9.97](https://pypi.org/project/graphifyy/0.9.97/),
  com dois y; versão fixada, não alegação de latest ou pin do branch atual.
- Wheel graphifyy-0.9.97-py3-none-any.whl,1776583bytes. SHA256:
  eb24dd7f93293753c001ca36e7304e0b52e86fe4124c2f531dcdb3d64865e01a.
- Apache-2.0 e notices MIT preservados na distribuição privada, sem código
  externo copiado para produção.
- Python3.12 isolado; networkx3.4.2, numpy2.2.6, rapidfuzz3.14.3, PyYAML6.0.2,
  tree-sitter0.25.2/tree-sitter-python0.25.0. Wheels e hashes conferidos contra
  metadados oficiais.18.012.592bytes baixados, preparação do ambiente86,766s.
- Perfil Python mínimo, não todas as gramáticas. Artefatos privados:
  graphify-code-20261029-01 na pasta de artefatos desta conversa.

## Método congelado

Multiagente independente preparou cinco perguntas/18fatos antes de ver qualquer
grafo. Gold SHA256:
a9a7458ddaccdccaa51b454e9cdb2990a1836ec53651f3eb1a9f6bbc76fa8c17.
Perguntas: IDs/progresso/autorização do loop; observação de fases; recordação
atribuída ao USER; reuso de referência TTS; replay Hermes.

Corpus: dez fontes do gold+seis módulos de suporte,16arquivos Python,
237.700bytes. Cópias explícitas com hashes antes/depois, sem drift; fontes não
importadas/executadas. CLI/bindings alterados em paralelo ficaram fora.
plan.json/gold.json preservam lista, parâmetros, hashes e referências.

Três braços, até12mil caracteres por pergunta:

1. rg técnico: regex/arquivos pré-definidos no gold, --no-config, -n, -C3,
   --with-filename. Baseline informado por especialista, não pesquisa cega.
2. Grafo com pergunta original em português.
3. Grafo com termos técnicos/símbolos declarados antes da extração.

API extract com parallel=False/root explícito/cache separado; build com
directed=False,dedup=False,dedup_llm_backend=None; _query_graph_text com BFS,
profundidade2/token_budget2000. Este último é limite suave/estimado do Graphify:
Q3 declarou5364tokens estimados; por isso teto externo de caracteres.
Nenhum token real de modelo foi medido.

Cinco repetições sequenciais medem latência/estabilidade da mesma consulta,
não tarefas independentes. Pontuação é presença de localizadores dos arquivos
esperados, não acerto dos18fatos. Menção a caminho apenas no corpo não conta.
Ponteiro válido exige fonte na allowlist, contida no corpus e linha existente;
isso não prova correção de relação ou resposta.

## Resultado

353nós/951relações. Importação1,251s, extração2,938s, build2,540s:
6,729s de preparação, excluindo download/instalação. Não é latência de integração
Core/MCP, que não foram implementados.

| Braço | Arquivos-alvo localizados por pergunta, somados | Mediana das medianas de consulta | Caracteres, cinco perguntas |
| --- | --- | --- | --- |
| rg técnico com arquivos conhecidos | 10/10 | 68,48ms | 37.252 |
| Grafo, pergunta PT-BR | 9/10 | 20,10ms | 38.834 |
| Grafo, termos técnicos | 10/10 | 9,41ms | 33.039 |

Tempos não equivalentes: grafo já carregado versus processos novos do rg,
1–2execuções por pergunta. Não alegar speedup geral. Menos caracteres no braço
técnico não provam economia de tokens/custo/tempo total. A ordem do rg variou em
duas perguntas; pontuação usa primeiro retorno limitado. Saídas do grafo foram
estáveis nas cinco repetições. Dados brutos em comparison.json e textos por braço.

Q3 não localizou shared/conversation_recall.py no retorno PT-BR limitado:
escolheu inclusive docstrings de outros módulos. Braço técnico localizou a fonte,
sem provar que entendeu a política. Todos os apontadores presentes foram válidos
por caminho/linha, não por conteúdo semântico.

### Limitação concreta de direção

Revisão independente encontrou inversão de caller/callee no caminho biblioteca,
grafo não dirigido e serialização usado. graph.json representa
tool_loop_response_format→_tools em native_tool_format.py:L174 e
_generate_batch→main em worker.py:L701. extraction.json e fontes mostram os
sentidos opostos. Não interpretar arestas como prova de fluxo. Conferir fonte;
avaliar grafo dirigido/loader que preserve origem antes de expor caller/callee.
Não generalizar este achado a todos os caminhos do CLI upstream, que tem
tratamento próprio de origem de arestas.

## Segurança e falhas preservadas

Host em primeiro plano, sem serviço persistente. Ambiente sem credenciais;
tentativas de SDK/modelo/HTTP, socket, subprocesso e execução do corpus bloqueadas
no caminho Graphify. Escrita limitada à tentativa; inputs preservados.
Audit hooks são defesa adicional, não sandbox de segurança do SO.
Tentativa03: nenhum backend HTTP/modelo da denylist carregado, nenhuma tentativa
bloqueada; input/output_tokens da extração0. Zero chamadas corresponde ao caminho
AST observado e guardas, não contador independente de inferências de terceiros.

Duas tentativas sem pontuação preservadas: timeout180s; depois exit3221225477,
stack em pathlib.resolve do audit hook/tempfile/cache. A proteção inicial
comparava caminhos longos sem normalizá-los e lançava PermissionError, que
tempfile pode retentar no Windows. Normalização lexical testada/recusa fail-fast
permitiram tentativa03 com mesmo corpus/gold/consultas. Não imputar os180s ao
parser nem esconder custo de preparar o experimento.10testes locais conferem
caminhos longos/case/escape, allowlist/hashes e métricas.

Artefatos: probe.py/scripts anteriores, audit_paths.py/test_probe.py, gold/plan,
wheel-manifest/preparation, comparison.json; attempt03 contém extraction.json,
graph.json, graph-results.json, runtime-audit.json e saídas por pergunta.
Rollback: não usar o sidecar; JARVIS/rg continuam sem dependência dele.
Sem síntese vocal, OAuth, API paga, troca da R0 ou promoção de readiness.

## Próximo passo

Não ampliar para documentos/modelos/memória agora. Se tarefa real exigir relações
que rg não localize bem, avaliar o sidecar com fonte conferida e custo total num
corpus maior. Antes de expor direção, adicionar teste de origem/caller/callee.
Prioridade permanece conversa útil com ferramentas e memória, não crescer índice.
