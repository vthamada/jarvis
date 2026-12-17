# WOLF Desktop → JARVIS Alpha privada

Revisão de código de 16/12/2026. **Adaptar o ciclo de instalação e as provas
de recuperação. Não incorporar outro executor ao Core.** Para quem usa
modelos abertos, o primeiro objetivo é descobrir e confirmar um modelo
compatível sem enviar uma pergunta nem migrar para a nuvem.

## Origem e alcance

- WOLF Agent Engine local: ramo `codex/roadmap-empresarial`, HEAD
  `1fc43bbfaeaf75394ecb3ad7798d99f3e98d483c` (Desktop 050.1). As referências
  WOLF abaixo são relativas à raiz desse projeto. Para verificar uma versão
  sem modificar a árvore: `git show 1fc43bb:caminho/do/arquivo`. As mudanças
  de rotinas e navegação entraram em `1fd9332` e `02a5b42`.
- A árvore local já diverge do HEAD. O suporte 051, inclusive Linux, está em
  arquivos locais ainda não rastreados e em alterações a arquivos existentes.
  Os arquivos locais `LICENSE`, `NOTICE`, `MARCA.md` e `TERCEIROS.md` indicam
  Apache-2.0 para o código próprio e reserva da marca e dos logotipos. Ainda
  não rastreados nesta inspeção, não estabelecem por si sós a licença do
  commit. Não foram copiados código,
  binários, dados ou perfis. Confirmar versão, direitos e avisos de cada
  componente antes de qualquer redistribuição.
- JARVIS: candidata isolada `jarvis-alpha`, derivada de `jarvis-fluidez`.
  A referência é o comportamento de partida; a inclusão nesta lista não prova
  implementação na Alpha. Esta revisão leu código e testes, sem executar o WOLF.
  O próprio `docs/decisoes/050-rotinas.md:51` ainda distingue homologação local
  de reinício físico, prova contínua e segunda estação.

## P0 · Antes de entregar a outra pessoa

1. **Instalar sem depender do checkout.** O WOLF fixa origem e hash do
   Python Windows, inventaria arquivos e separa programa de dados
   (`ensaios/desktop/empacotar.py:16-70`). O gerenciador confere o conjunto
   exato e os hashes, testa a cópia antes de ativá-la e troca atomicamente
   a referência à versão atual/anterior
   (`ensaios/desktop/gerenciar.py:31-106,141-159`). O teste
   `ensaios/desktop/verificar.py:20` usa duas versões e um perfil temporário.
   **Adaptar** esse fluxo ao layout de arquivos do JARVIS, não copiar o ZIP
   nem presumir que um único arquivo Python empacotado resolve os recursos
   web, relatórios e conhecimento. A soma dentro do pacote não autentica o
   distribuidor. Conferir o artefato por canal independente antes de executar.
   Aceite: instalar, repetir, atualizar, recusar arquivo extra/adulterado e
   troca com banco ocupado, reverter só a versão compatível e desinstalar sem
   tocar no histórico. Se a migração for incompatível, bloquear a reversão
   automática; restaurar só uma cópia validada e autorizada.
2. **Configurar o motor local.** No WOLF,
   `wolf_local/config_modelos.py:16-24,134-157` distingue Ollama, LM Studio
   e llama.cpp. `wolf_local/modelos_http.py:156-193,267-283` separa descoberta
   da inferência e verifica metadados de localidade do Ollama. O teste
   `test_vinculos050.py:117` cobre revisão de conexão alterada. No JARVIS,
   [seletor LM Studio](../../apps/jarvis_console/studio_picker.py),
   [checagem Qwen](../../apps/jarvis_console/local_start_check.py) e
   [revisão da sessão](../../apps/jarvis_console/launch_jarvis.py) já têm
   responsabilidades distintas. **Reutilizar** os três: listar só por
   escolha, mostrar destino/modelo e limite, revalidar seleção, manter o
   Qwen homologável por digest. Acrescentar llama.cpp depois de testar
   catálogo, formato de saída, cancelamento e ausência de redirecionamento.
   Compatibilidade com HTTP local não prova suporte ao protocolo de ferramentas
   nem ausência de encaminhamento pelo servidor. Aceite: modelo removido
   entre seleção e envio resulta em zero inferências e nenhuma troca automática.
   Ver [teste do seletor](../../apps/jarvis_console/tests/test_launch_studio_chat.py)
   e [isolamento do roteamento](../../tests/integration/test_group_provider_routing.py).
3. **Provar Linux separadamente.** No trabalho local 051,
   `wolf_local/linux051.py:9-27,39-72` exige usuário não privilegiado, dados
   privados e chave separada. Não simular Windows inteiro no Linux nem tratar
   diretório privado como criptografia. `ensaios/desktop/verificar_linux.py`
   descreve contêiner sem rede, sem montagem do host e sem privilégios.
   `test_linux051.py:29,49,62` cobre proteção, rotina e conversa reaberta com
   servidor **simulado**. **Adaptar** a prova usando o artefato JARVIS,
   conta não root e perfil descartável; recusar links e perfil de outro
   usuário. Diferenciar a prova isolada da instalação: o empacotador local
   `ensaios/desktop/empacotar_linux.py:19-30` inclui o lançador, lista de
   dependências, avisos e somas, não o interpretador nem as dependências.
   O guia `docs/linux.md` pressupõe CPython 3.12, venv, x86_64 e uma primeira
   instalação via PyPI; relata ensaio Linux com modelo simulado e ainda
   deixa em aberto desktop gráfico e modelo real. São requisitos do WOLF,
   não pré-requisitos automáticos do JARVIS.
   Depois testar em Linux real com navegador e modelo aberto
   identificados. Contêiner sem navegador não aprova a experiência desktop.

## P1 · Usabilidade e recuperação

- **Avisos sem contaminar a conversa.** O WOLF trata um evento repetido
  como o mesmo sinal e separa recibo de entrega
  (`wolf_local/rotinas.py:214-247`); o chat mostra avisos fora da memória
  (`estudio/conversas.js:210-218`). Análise é outra autorização: vincula
  destinatário, revisão de conexão e orçamento
  (`wolf_local/vinculos050.py:67-122`). Adaptar como projeção de recibos
  existentes no Pulse, sem iniciar serviço no login. Aceite: sinal repetido
  e reinício deixam um aviso só no canal certo, zero inferências e nenhuma
  mudança na memória; revogação antes da próxima etapa bloqueia o envio.
  Referências: `test_vinculos050.py:71-157`, `ensaios/estudio.cjs:496-524`.
- **Distinguir demora de perda de execução.** No WOLF 050.1 há uma tensão:
  `wolf_local/modelos_http.py:101-102,283` admite até 420 s para geração local;
  `wolf_local/supervisao050.py:73,91-101` interrompe o filho após 240 s sem
  sinal. `wolf_local/rotinas.py:317-319` sinaliza antes da análise da equipe.
  Uma geração longa sem novo sinal pode perder o executor antes do limite HTTP.
  É risco de código, não falha reproduzida nem explicação do timeout do JARVIS.
  Não importar esses prazos nem o reinício automático. Manter o menor prazo
  efetivo e o orçamento do [executor de grupos](../../apps/jarvis_api/group_chat_execution.py)
  e a [retomada explícita](../../apps/jarvis_api/group_chat_resume.py).
  Testar com relógio controlado: atraso dentro do prazo, expiração, queda
  antes/depois do recibo, resposta tardia e reserva incerta sem reenvio.
  Referências: `test_supervisao050.py:89-138` e
  [queda de processo no JARVIS](../../tests/integration/test_group_resume_crash.py).

## P2 · Experimentos separados, desativados na primeira instalação

- **Leitura assistida**: no WOLF 050.1,
  `wolf_local/navegacao050.py` limita duração, links e páginas, com autorização
  temporária por alvo. Não equivale a controle irrestrito do navegador.
  Usar como teste de interrupção, troca de janela e recusa de submissão
  (`test_navegacao050.py:55-157`), sem ampliar permissões do chat.
- **Ambientes por agente**: no trabalho local 051,
  `wolf_local/ambientes051.py:20-50,156-181,211-260` usa imagem fixa para
  analisar sintaxe em contêiner descartável sem rede. Não é uma VM isolada
  por bot. Avaliar apenas para tarefas de código, sem exigir Docker para
  conversar. Antes: testar separação, cancelamento, resultado atrasado e
  descarte sem atuar no ambiente de outro agente (`test_ambientes051.py:82-202`).

**Decisão de distribuição:** usar o [roteiro do JARVIS](private-beta-readiness.md)
e as evidências do próprio pacote. A aprovação de uma versão do WOLF não é
transferível. Em caso de falha, manter o programa anterior, os dados separados
e as extensões opcionais desligadas.
