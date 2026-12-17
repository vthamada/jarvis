# Recuperar uma checagem local sem reler a fonte

O [runner de relatório](../../apps/jarvis_console/report_change_job.py) aceita
`ReportChangeJobRunner(store, worker_id, persist_observation=True)` em um
`SqliteJobStore` local já selecionado. A opção é do host, desligada por
padrão. Registrar e executar continuam exigindo `authorized=True` explícito.
Cabe ao host autenticar o usuário e fornecer as referências confiáveis de
ator e sessão; essas referências delimitam escopo, não autenticam.

Após uma leitura aceita, o [ledger](../../services/job-service/src/job_service/store.py)
grava estado da comparação, SHA-256 observado e checksum na tabela opcional
`report_change_receipts_v1`, na mesma transação que conclui o job. O checksum
vincula o recibo ao ID, ator, sessão e referência de entrada. Detecta corrupção
acidental ou troca entre jobs, não protege de um escritor malicioso do banco.
O banco não recebe texto do relatório nem caminho em claro. Trate também os
digests como dados privados.

Depois de reiniciar, reabrir o mesmo banco e chamar `run_once` com o mesmo ID,
escopo, caminho, digest anterior e autorização devolve a observação original
com `read_attempted=False`. É uma observação passada, não uma confirmação do
estado atual. Uma checagem nova exige outro ID e autorização. Não há scheduler,
notificação, replay automático, execução do Core ou permissão adicional.

Sem recibo, inclusive em jobs antigos ou no piloto anterior sem checksum, a
consulta devolve apenas o estado e não cria evidência. Recibo inconsistente
gera `invalid_report_change_observation`, sem nova leitura. Pausa, cancelamento
ou vencimento da concessão antes da confirmação impedem aceitar o resultado.
Para desativar, omitir a opção ou passar `False`; os dados já gravados ficam
intactos e não são retornados pelo runner.

Teste: `python -B -m pytest tests/integration/test_report_change_receipt_recovery.py`
inclui reabertura em outro processo com a fonte ausente, concorrência,
isolamento, interrupção, falhas de gravação e corrupção.

## Comparar outra versão com a observação confirmada

O runner com `persist_observation=True` pode formar a próxima entrada com o
recibo anterior. Não há leitura no preparo, nem cadastro, autorização ou
notificação automática. Use o mesmo banco privado e as referências
autenticadas do host. O exemplo parte de um primeiro job bem-sucedido com
recibo, de sua entrada exata e de consentimento para a nova operação:

```python
next_check = runner.followup_input("report-01", first_input, authorized=True)
registered = runner.register(
    "report-02", next_check, deadline=deadline_utc, authorized=True,
)
result = runner.run_once(
    "report-02", next_check, expected_version=registered.version, authorized=True,
)
```

O vínculo do novo job inclui o ID anterior e o SHA-256 confirmado, além
do caminho selecionado. O host conserva a entrada anterior ou a recompõe
após reiniciar; não é possível recuperar o caminho somente pelo ID.
Dois recibos de mesmo conteúdo e IDs diferentes não são intercambiáveis.
Uma nova comparação pode, por sua vez, usar o recibo de `report-02` e
`next_check`. A verificação é do antecessor imediato, não de toda a cadeia.

O ledger confere o recibo ao preparar, registrar e iniciar a checagem. A
ausência, corrupção ou troca de escopo impede o início, sem usar o arquivo
como substituto do recibo. É possível pausar a checagem mesmo se o recibo
anterior estiver indisponível. Uma entrega duplicada do mesmo ID não relê
o arquivo. A validação do recibo e a aquisição do job não são uma transação
única; o modelo de confiança continua sendo o ledger local sob controle do
host. Não há permissões novas, migração, agenda nem envio ao usuário.

Para voltar ao modo antigo, omita `followup_input` em novos trabalhos;
os IDs e vínculos anteriores continuam válidos. Testes em
`tests/integration/test_report_change_followup.py`.
