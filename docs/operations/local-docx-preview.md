# Prévia local de texto em DOCX

A CLI permite inspecionar um único DOCX simples e selecionar um parágrafo
numerado com proveniência. Não conecta o arquivo à conversa do Core, não
instala Docling/Word e não importa dados para a memória ou o conhecimento.
As instruções contidas no texto são dados sem autoridade.

Use somente um caminho absoluto para um arquivo local escolhido pelo operador.
O primeiro comando só imprime metadados e hashes. Copie o
`document_sha256` e o número de parágrafo para autorizar a prévia literal:

```powershell
python -m apps.jarvis_console.local_docx_cli --authorized --file C:/Documentos/relatorio.docx
python -m apps.jarvis_console.local_docx_cli --authorized --file C:/Documentos/relatorio.docx --paragraph 3 --expected-document-sha256 HASH_DA_PRIMEIRA_PREVIA
```

O número é o ordinal (a partir de 1) do parágrafo no corpo OOXML, incluindo
posições vazias. Não é número de página do Word. O SHA-256 do documento verifica
os bytes lidos, o SHA-256 do XML liga ao membro do ZIP e o do parágrafo corresponde
ao texto UTF-8 extraído. Esses hashes verificam consistência, não autoria,
verdade dos fatos, anonimização ou autenticidade de uma fonte.

Só são lidos o manifesto de tipos e `word/document.xml`. Não há extração do ZIP
em disco, relação externa aberta, OCR ou renderização. O texto exibido de um
hiperlink pode ser extraído, mas o destino não é seguido. Tabelas, alterações
rastreadas, campos e outros elementos ambíguos no corpo são recusados, em vez de
apresentar uma leitura parcial como completa. Cabeçalhos, rodapés, imagens e
estilos não são interpretados. A CLI omite o trecho se detectar um padrão
sensível conhecido, sem fingir preservar uma citação sobre texto mascarado.

Limites: ZIP de 2 MiB, até 128 membros, manifesto de 16 KiB, XML do corpo de
256 KiB, até 512 parágrafos e 8 KiB por parágrafo. DTD e estruturas XML profundas
são recusados. O leitor reutiliza verificação local de arquivo regular,
identidade estável e ausência de links/reparse. No Windows só aceita disco fixo
e recusa atributos de arquivo offline ou sob demanda. O prazo de 5 s é
cooperativo e não pode interromper E/S bloqueada pelo sistema operacional.

Próximo recorte: associar o hash e o ordinal ao contrato de evidência do Core
mediante revisão explícita e comparar DOCX, PDF e planilhas com conversores
dedicados. Não mapear arquivo local para uma URL HTTPS fictícia.
