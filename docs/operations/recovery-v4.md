# Recuperação após perder a confirmação de um trabalho do Core

Extensão local e explícita do [runner de tarefas nativas](durable-native-task-resume.md).
Depois de uma interrupção, a versão de `submit` pode estar obsoleta. **Não tente
adivinhar versões, registrar outra tarefa ou apagar a reserva de execução.**
Use os mesmos diretório privado, ID, ator e sessão do trabalho autorizado.

```powershell
python -m apps.jarvis_console.durable_task_cli status --authorized --runtime-dir ABSOLUTE_PRIVATE_DIRECTORY --job-id daily-task --actor-ref local-operator --session-ref daily
```

O comando consulta `jobs.db` existente em uma transação SQLite somente de
leitura. Confere o vínculo da tarefa e retorna `job.version`, fase e orientação
sem divulgar pergunta, resposta ou nomes do ator e da sessão. Não instancia o
Core, não grava a versão, não confirma o recibo e não inicia trabalho.
Os identificadores delimitam o escopo; cabe ao host autenticar o operador.

| Orientação | Próximo passo permitido |
|---|---|
| `wait_active` | Há uma concessão vigente. Não disputar a tarefa; consultar depois. |
| `resume_explicit` | O despacho ainda não começou. `resume` pode executar o Core uma vez. |
| `reconcile_only` | Despacho iniciado ou incerto. Usar `reconcile`, sem chamar o Core novamente. |
| `verify_recorded` | O ledger indica conclusão. `reconcile` verifica a resposta canônica já existente. |
| `stopped` / `deadline_passed` | Não executar. Preservar pausa, cancelamento ou prazo. |

Para conciliar, substituir `VERSION` pela versão observada:

```powershell
python -m apps.jarvis_console.durable_task_cli reconcile --authorized --runtime-dir ABSOLUTE_PRIVATE_DIRECTORY --job-id daily-task --actor-ref local-operator --session-ref daily --expected-version VERSION
```

Ao contrário de `status`, `reconcile` abre os serviços de persistência e pode
gravar o recibo validado ou marcar a entrega como incerta. Reutiliza o mesmo
runner e verificador de `resume`, mas proíbe iniciar trabalho ainda não
despachado. Não aceita `--include-content`. Uma versão obsoleta é recusada:
consultar `status` novamente. A orientação é momentânea, não uma permissão.
Somente `result_accepted=true` no resultado da verificação confirma aceite.
Sem evidência suficiente, `needs_decision` não autoriza repetir o trabalho.

O runner nativo também recusa um perfil de diálogo de modelo antes de
reservar a tentativa, tal como já fazia com o loop de ferramentas. Não há
recuperação de inferências interrompidas ou de efeitos externos aqui.
O ledger e a memória continuam sem transação distribuída. Não houve migração,
novo banco ou serviço em segundo plano. Para retirar a extensão, deixar de usar
os dois subcomandos; não remover os bancos nem forçar repetição.

Regressão: `python -B -m pytest tests/integration/test_recovery_v4_cli.py`.
Três processos de teste interrompidos deliberadamente cobrem queda antes do
despacho, depois do marcador e depois do registro da resposta no Core.

Evidência local de 11/12/2026: antes do recorte, o perfil de diálogo de
teste chegou a `model_dialogue_model_requested` e a tarefa ficou com uma
tentativa em `needs_decision`. Depois, os dez casos novos passaram, inclusive
a recusa com zero tentativas. Na primeira regressão conjunta, 170 passaram e
um falhou: em `tests/integration/test_durable_task_resume.py:409`, cenário
`canonical_commit`, o subprocesso `after_core_commit` ultrapassou 30 s
na linha 61 antes da injeção do desvio. Isso não verifica nem invalida a
detecção do desvio nesse cenário. XML: `recovery-v4-integrated.xml` fora
da cópia. Verificar em série sem alterar o limite.
