# Alpha privada · operação local

Candidata de engenharia. Não enviar antes de rever origem, licença, assinatura,
gate standard e release e testar em contas comuns limpas. O inventário interno
detecta alterações acidentais; não substitui autenticação do pacote externo.
A configuração antiga fica intacta. Sem login, captura, modelo baixado,
telemetria do instalador ou exposição na rede. Um usuário do SO por pessoa.

## Montagem em ambiente isolado

Usar a raiz da candidata revisada. O empacotador só lê a lista de fontes
revisada em tools/private_alpha/files.txt e os arquivos do instalador.
Rever qualquer divergência, sem habilitar pastas pessoais, .venv ou testes.

```text
python -B tools/private_alpha/build.py linux.zip
python -B tools/private_alpha/build.py windows.zip --windows-embed python-3.14.11-embed-amd64.zip
```

O runtime Windows deve ser o arquivo original do [Python 3.14.11](https://www.python.org/ftp/python/3.14.11/),
com SHA-256 fixado no [empacotador](../../tools/private_alpha/build.py).
Não incluir Python instalado nem modelos. O ZIP Linux usa Python 3.11+
e SQLite do sistema, sem instalação global de bibliotecas. No Arch x86_64
verifique [python](https://archlinux.org/packages/core/x86_64/python/),
inclusive a dependência opcional SQLite, e se necessário
[Ollama](https://archlinux.org/packages/extra/x86_64/ollama/).
A plataforma não seleciona aceleração gráfica nem configura serviços.

## Primeiro uso e reversão

Siga o [guia do ZIP](../../tools/private_alpha/LEIA-ME.txt). A abertura sem
instalação não é suportada. Cada versão fica sob seu hash de inventário;
o atalho muda por substituição atômica após validar e carregar a cópia.
A instalação concorrente é recusada. Uma interrupção abrupta pode reter
.install-lock; verifique processos e inventário antes de qualquer intervenção.
Restaurar alterna o código de duas versões disponíveis, sem desfazer o banco.
Conservar a versão anterior durante o ensaio. Não importar histórico antigo.
O espaço de dados é alpha-v1/start-workspaces sob a pasta privada de cada SO.

A opção 3 só descreve limites. A opção 1 requer a revisão de Qwen local
já aceita pelo preflight; em Linux, exige /proc e hierarquia cgroup v2
verificável ou controlador v1 de memória do Docker com montagem exclusiva,
raiz e limites confirmados. A opção 2 consulta o catálogo do LM Studio local somente com
consentimento e revalida a escolha. O operador deve assegurar que o servidor
não retransmite dados. A Alpha não habilita provedores remotos e preserva
a confirmação por pedido, orçamento e limite de 85 s do piloto de missão.

## Critérios

Executar o [roteiro individual](private-beta-readiness.md) no programa
instalado (não no atalho de desenvolvimento). Incluir reinício, controle
sem memória, fontes, rascunho sem publicar, cancelamento e revisão em grupo.
O ensaio tools/private_alpha/linux_trial.py é apenas de laboratório, em
contêiner descartável sem rede, com catálogo simulado: não certifica o modelo.
Na memória de grupo do Qwen local, o transporte pode omitir o histórico
duplicado após verificar equivalência; os textos, IDs citáveis e verificações
integrais continuam no Core. O tamanho transmitido não mede a latência.

Comparação e oportunidades: [WOLF](wolf-alpha-review.md).
Não publicar como beta sem segunda máquina e os controles de liberação.
