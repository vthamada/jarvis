# Relatórios locais: projeção de CSV

O host pode compor o leitor abaixo no mesmo `ModelToolLoopConfig(reader=...)`
que já atende `read_local_report`. Não há ferramenta nova, descoberta automática,
seleção por extensão enviada pelo modelo nem alteração dos perfis padrão.

```python
from operational_service.adapters.projected_report_reader import CsvReport, ProjectedReportReader

reader = ProjectedReportReader({
    "policy": policy_txt_path,
    "totals": CsvReport(totals_csv_path, ("day", "value")),
})
```

Os caminhos são objetos `Path` absolutos escolhidos pelo host. O catálogo comporta
até três IDs. Um arquivo TXT é entregue como texto inteiro; para CSV a seleção
de colunas é obrigatória. Alterar a ordem ou o conjunto de colunas muda o
fingerprint que o Core já vincula à execução. Para desligar, volte a compor
`LocalReportReader` somente com os TXT originais; **não** passe os CSV brutos
ao leitor legado como substituição.

## Garantias e limites

- A autorização é para **ler o arquivo inteiro localmente**. A projeção limita
  o conteúdo compartilhado, não o acesso local. Use somente arquivos que o
  host esteja autorizado a abrir e as colunas que possa revelar ao modelo.
- O Core mantém a decisão por efeito, os recibos e o limite de chamadas.
  Por recurso, há uma leitura física estável de até 8.192 bytes UTF-8; não
  há pré-leitura, execução de fórmulas, busca de links ou conversor externo.
  O leitor fixa o estado do arquivo inteiro, inclusive das colunas ocultas.
  Cancelamento e prazo são cooperativos; não interrompem uma chamada do SO.
- Windows: recusa unidade não fixa e marcadores de arquivo offline ou de
  recuperação sob demanda. Em POSIX o host deve fornecer armazenamento local
  (não existe detecção universal de montagens remotas neste adaptador).
- Perfil CSV com vírgula, sem BOM. Cabeçalhos ASCII distintos sem diferenciar
  caixa, começando com letra e seguidos por letras, números ou sublinhado
  (até 48 caracteres). A projeção usa a grafia exata. Máximo de 16 colunas,
  oito projetadas, 64 linhas de dados, 256 caracteres imprimíveis por campo.
  Permite vírgula em campo entre aspas, não aspas literais ou célula multilinha.
  Cada linha precisa ter pelo menos um valor visível não vazio.
- Projeção inteira ou recusa; nenhum fallback para o CSV sem filtro. A ordem
  das linhas é mantida; colunas seguem a ordem definida pelo host, quebras
  são LF, e o CSV é serializado novamente. As citações são literais **da
  observação projetada**, não provam o conteúdo das colunas ocultas.
- DOCX permanece no fluxo de prévia. Seu teto próprio de 2 MiB e prazo de 5 s
  não foram transportados para este instrumento de leitura curta.

## Verificar

```powershell
python -B -m pytest tests/unit/test_projected_report_reader.py tests/integration/test_projected_report_core.py tests/unit/test_local_report_reader.py tests/integration/test_model_tool_loop_core.py
```

Os testes misturam um TXT e um CSV sintéticos e exercitam política, recibos,
citações, persistência e recusa de argumentos extras pelo Core real. O provedor
é roteirizado. Não há evidência de inferência real nem de habilitação na Web UI.
