# Avaliação: vínculo de produto com execução canônica

29/11/2026. Alteração separada no commit-base `f8f8319`, sem alterações do
piloto de runtime, sem mudança de defaults, sem chamadas externas.

O modo opt-in `CanonicalMissionTaskPort(..., bind_canonical_product=True)`
instrui a porta a retornar só o produto no anexo de análise. Não acrescenta
IDs internos ao pedido ou a seus dados. Depois de conferir sujeito, sessão,
request, ausência de autoridade de execução, final e recibos canônicos,
o host coloca o **texto exato do produto** no envelope que o grader consome.
JSON inválido, chaves duplicadas e envelope inventado pela porta são recusados;
o host não corrige fatos, citações ou efeitos nem cria um recibo ausente.
Remover a opção (ou indicar `False`) volta integralmente à projeção legada.

O teste A/B usa dois runtimes frescos, a mesma fonte admitida e uma fixture
que só lê o payload observado, sem acesso ao Binding nem ao oráculo. O mesmo
produto ficou `invalid_output` no modo legado e `passed` no envelope do host.
Citação faltante, fato errado, revisão de outra execução e recibo apagado
continuaram recusados. O teste usa um brief de análise que passa a admissão
atual; **não corrige a classificação ou relevância do corpus real** e não
conta como aumento de capacidade.

Verificação local: 117 testes (fixture A/B, port canônico, grader e CLI de
campanhas), aprovados; gate `quick` aprovado. Os 1.282 testes Node passaram
após a preparação do interpretador aguardado pelo teste Web. A montagem WAV
da base falhou também aqui nos seis casos direcionados, sem tocar nessa
implementação. Não é um aceite de gate completo.

```powershell
python -B -m pytest -s tests/integration/test_canonical_mission_binding_receipt.py tests/integration/test_canonical_mission_port.py tests/unit/test_mission_grader.py tests/unit/test_mission_campaign_cli.py
python -B tools/engineering_gate.py --mode quick
git diff --check
```

Use um `--basetemp` novo fora do repositório. Não invoque o piloto de modelos
vivos da campanha para reproduzir esta validação.
