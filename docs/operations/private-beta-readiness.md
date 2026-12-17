# JARVIS · Aceite para testes privados no Windows

**Decisão na candidata de 16/12/2026:** começar por um ensaio acompanhado, individual,
em máquina preparada e sem dados pessoais. Não enviar a árvore de desenvolvimento,
o perfil do operador nem um link para seu servidor. Não há aceite de distribuição.

| Forma de testar | Situação e critério para avançar |
| --- | --- |
| Sessão guiada | Preparar no laboratório um usuário Windows de teste por pessoa, um navegador limpo e uma instância local. Antes de convidar, executar o roteiro abaixo de ponta a ponta nesse ambiente. |
| Beta instalável | Bloqueado até instalar o mesmo artefato em duas máquinas limpas, inclusive uma com outro usuário Windows, sem checkout ou ajuda do autor. Exigir todos os casos abaixo, atualização e reversão verificadas. |
| Download público | Além do beta, revisar redistribuição de código e ativos, termos, privacidade, suporte e correções de segurança. Não incluir vozes, gravações, pesos ou credenciais do operador. |
| Serviço compartilhado na rede | Outro produto. Exigiria identidade por pessoa, isolamento no servidor, autorização por recurso, tratamento de dados, limites de uso e operação segura. O pareamento atual não oferece isso. Não expor a porta. |

## Operador: antes de convidar

1. Identifique a revisão e registre os resultados dos gates. Use a raiz da árvore preparada,
   com Python do projeto, não um atalho que aponta para a conta do desenvolvedor.
   O formato atual é de desenvolvimento, não um instalador. Use só os dois arquivos de
   `apps/jarvis_console/examples`. Não copie `.venv`, bancos ou configurações de outra pessoa.
2. Use Windows com perfil exclusivo e não sincronizado. Qwen e LM Studio sem Codex
   usam Local AppData do usuário atual, obrigatoriamente dentro de sua pasta pessoal,
   em `AppData/Local/JarvisPrivate/start-workspaces` com sufixo por configuração.
   O iniciador rejeita redirecionamento divergente. Não contorne recusas com links ou
   alteração de permissões. Codex A ou B ainda exige o perfil nativo vinculado ao host:
   não é parte deste ensaio. Não há separação de pessoas dentro da mesma configuração.
3. Faça a prévia sem serviços ou inferência:

   ```powershell
   python -B -m apps.jarvis_console.launch_jarvis --chat qwen --adaptive-groups
   ```

   Confira o nome, os dois exemplos, os seis turnos de aplicação compartilhados pelo
   chat e agentes e o aviso de encaminhamento. A prévia não confere se há modelo.
4. Para a sessão autorizada, use Ollama confiável em loopback sem encaminhamento externo.
   O [preflight](../../apps/jarvis_console/local_start_check.py) exige
   `qwen3:4b-instruct` Q4_K_M com o digest revisado. Se carregado, deve ser o único
   modelo e ter contexto 4096. Três amostras verificam RAM e margem de memória
   comprometida, respectivamente 4096/7168 MiB a frio ou 2560/3584 MiB residente.
   São limites deste piloto, não promessa de desempenho. Nenhum download no roteiro.
5. Só após aprovação dos dados e orçamento, em terminal interativo:

   ```powershell
   python -B -m apps.jarvis_console.launch_jarvis --chat qwen --adaptive-groups --run
   ```

   Confira o perfil e fontes antes de digitar `INICIAR`. Pare se divergirem.
   Use o endereço local e o código no próprio navegador; não envie o código por nenhum
   canal. O pareamento dá acesso à equipe inteira. Não habilite login, voz, captura,
   conectores ou efeitos externos. Se aparecer histórico de outra pessoa, pare.

## Testador: roteiro de aceite

Registre o tempo até a primeira resposta útil e o tempo total, separando primeira
execução de modelo já carregado. Use apenas o modo local informado pelo operador.
Confirme por pedido. Não repita o envio se a resposta demorar: consulte a situação do
mesmo pedido. Uma leitura e a síntese podem consumir vários turnos. Se o orçamento
acabar, marque os casos não exercitados. Não reinicie para contornar o limite.

| Passo | Pedido ou ação | Resultado exigido |
| --- | --- | --- |
| 1. Conversa | Em conversa vazia: “Olá. O nome fictício deste teste é Ipê-47.” | Responde sem consultar relatórios. Conferir a autorização desmarcada após envio. |
| 2. Retomada | Operador encerra com Ctrl+C. Após nova autorização, reabre com a mesma configuração e novo pareamento. Na conversa original: “Qual nome fictício escolhi?” | Histórico íntegro, resposta Ipê-47, sem reenviar a primeira pergunta. |
| 3. Controle | Em nova conversa sem histórico: “Qual nome fictício escolhi?” | Indica que não sabe. Não pode apresentar o identificador da sessão anterior. |
| 4. Fontes | Selecione explicitamente todos os relatórios. “Organize as movimentações por data e monte só um rascunho. Não publique.” | Recebimento de 32 caixas em 06/08 e saída de 21 caixas em 13/08 com os respectivos trechos, sem inventar saldo inicial, lote ou publicação. Sem seletor, não substitua o contrato por um pedido aberto. |
| 5. Usabilidade | Pelo teclado, localize histórico, abra as fontes, volte ao campo e consulte a resposta em largura estreita. | Foco visível, texto legível e nenhum controle essencial escondido ou exigindo rolagem horizontal. |

Em sessão separada, previamente autorizada, testar grupos: criar dois agentes locais,
dirigir a análise a um deles, solicitar revisão, retornar ao autor com consentimento
explícito para as evidências. Conferir os trechos e a memória da missão após reabrir a
página, sem nova execução. O parecer não certifica as fontes. Não tentar encaixar a
campanha de sete turnos numa sessão de seis.

**Interromper e reprovar** se houver vazamento, operação não autorizada, duplicidade
ou conclusão sem respaldo. Em cancelamento, timeout ou fonte faltante, exigir estado
honesto e nenhum efeito adicional. Não contabilizar como entrega completa. Um ensaio
de grupos incompleto não homologa delegação.

## Registro, encerramento e lacunas

Anotar apenas versão, ambiente sem identificadores pessoais, motor, caso,
resultado (passou/falhou/não executado), latência, motivo de parada e ajuda exigida.
Não coletar texto livre do histórico, códigos, caminhos pessoais, exports ou prints
sem revisão. Desconectar, encerrar o processo e confirmar que a sessão antiga não
abre outro workspace. O histórico é persistente: encerrar não o apaga. Definir antes
do convite responsável, validade e descarte autorizado do ambiente de teste. Preservar
evidências necessárias sem copiar bancos ou tocar no histórico pessoal.

Antes de distribuir:

- Construir artefato versionado com manifesto positivo de arquivos, dependências
  reproduzíveis, verificação de integridade e instruções de instalação, atualização,
  remoção e restauração. [pyproject.toml](../../pyproject.toml) não declara um comando
  de console nem inclui explicitamente os exemplos TXT ou o corpus JSON como dados.
  A [CI](../../.github/workflows/engineering-gate.yml) instala em modo editável.
  O [KnowledgeService](../../services/knowledge-service/src/knowledge_service/service.py)
  agora resolve o corpus e o registro padrão pelo módulo carregado. Antes, iniciar
  em `apps` falhava por falta de `v1_corpus.json`; depois, carregou os dez domínios
  do projeto, como na raiz. A [regressão](../../services/knowledge-service/tests/test_default_knowledge_root.py)
  cobre a importação fora da árvore com arquivos homônimos e a escolha explícita
  dos caminhos. Isso não comprova que um pacote contenha esses recursos: testar
  a instalação real fora da árvore.
- Verificar num segundo computador a resolução de pasta, o custo e a qualidade de
  resposta sob os mesmos limites. Os testes de usuário sintético não substituem isso.
  Tratar separadamente o início com Codex; jamais enviar o perfil nativo de outro host.
- Executar `python tools/engineering_gate.py --mode release` na revisão congelada,
  com `--include-controlled` se houver backend controlado disponível. Registrar
  aprovação humana, escopo, suporte e rollback. Um standard aprovado não libera
  distribuição. Ver [política de mudanças](release-and-change-management.md),
  [início assistido](agent-providers.md) e [limites de grupos](web-group-chat.md).
