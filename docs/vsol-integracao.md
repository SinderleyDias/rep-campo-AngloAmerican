# Incorporação da VSOL como segunda fonte de laboratório

> Documento de planejamento/arquitetura, escrito antes de qualquer implementação.
> Objetivo: registrar as decisões já validadas em conversa, o que ainda está aberto, e servir de
> referência única quando a implementação começar. Nada aqui foi codado ainda.

## 1. Contexto

Hoje o pipeline (`01_extracao_api` → `02_limpeza` → `03_validacoes` → `04_envio_sharepoint`) atende
`1233_IC_BA` e `1233_IC_CDM` com uma única fonte de laboratório: a API Campo Análises.

Um segundo laboratório, **VSOL**, vai passar a atender amostragem tanto de BA quanto de CDM. A API Campo
continua existindo e não é substituída — os dois laboratórios vão coexistir por projeto.

A VSOL entrega resultado de duas formas, com colunas diferentes entre si:

1. **E-mail semanal** — planilha com duas abas relacionadas, `SYS_Sample` e `SYS_SampleAnalysis`.
2. **Download do portal** — planilha única, achatada (uma linha por amostra × parâmetro).

**Decisão de escopo (histórico)**: na primeira etapa deste documento, o formato do e-mail ainda estava
sendo validado pelo laboratório e ficou fora de escopo — só o portal/site foi coberto. Isso mudou: o
laboratório confirmou o formato do e-mail em 2026-09-15 (seção 3.2), e a partir de 2026-12-07 o e-mail
passou a ser o **gatilho principal** do pipeline (seção 11), com o portal/site mantido como formato
alternativo que o widget `formato` do `01_extracao_excel.ipynb` também sabe ler. A seção 13 lista o que
ainda falta.

### Pasta de pouso no SharePoint (dado bruto da VSOL)

**Revisão 2026-12-07**: esta seção substitui o desenho original (pasta única compartilhada). O
gatilho do laboratório é por e-mail, não pelo portal/site (ver seção 11), e cada projeto passou a
ter sua própria pasta de pouso — tanto para o anexo que o Power Automate salva automaticamente
quanto para quando o Sinderley solta um arquivo manualmente.

**Revisão 2026-12-15**: a pasta "Dados Brutos Vsol" foi substituída pela estrutura `EDDs/`, que
também organiza a entrega final (ver seção 9/12). Dentro de "Investigação Confirmatória" de cada
projeto:

```text
EDDs/
├── Campo/                        ← entrega final da fonte Campo (04_envio_sharepoint)
└── VSOL/
    ├── EDDs Tratados/            ← entrega final da fonte VSOL (04_envio_sharepoint)
    └── EDDs Brutos Recebidos/    ← pouso do Excel bruto da VSOL (01_extracao_excel)
```

Site `1233_BR_SE_AA_PGRH_GAC_BACKGROUND`:

- **BA**: `General/06 - Análise de dados/Suporte Digital/Barro Alto/Investigação Confirmatória/EDDs/VSOL/EDDs Brutos Recebidos`
- **CDM**: `General/06 - Análise de dados/Suporte Digital/CODEMIN/Investigação Confirmatória/EDDs/VSOL/EDDs Brutos Recebidos`

Cadastradas em `config/projetos.py` em `sharepoint_vsol_bruto_folder` — um valor **distinto
por projeto**, igual a `sharepoint_depara_folder`/`sharepoint_escopo_folder`. A entrega final
(`sharepoint_envio_folder_api`/`sharepoint_envio_folder_vsol`) também passou a apontar pra dentro
dessa mesma estrutura `EDDs/`, uma pasta por fonte (seção 9/12).

A pasta antiga (`General/06 - Análise de dados/Suporte Digital/dados_brutos_vsol`) deixa de receber
anexo automaticamente e passa a ser o destino de **fallback**: quando o Power Automate recebe um
e-mail da VSOL mas não consegue identificar o projeto pelo assunto (ver seção 11), o anexo é salvo
ali, sem disparar nenhum Job, e um aviso é enviado ao Teams pra revisão manual.

## 2. Decisões já fechadas (resumo)

| Decisão | Resposta |
|---|---|
| Repositório novo para a VSOL? | **Não.** Mesmo repo, mesmo padrão config-driven (`config/projetos.py`). |
| A VSOL substitui a Campo? | Não — convivem, cada uma alimentando o mesmo destino final por projeto. |
| Os dois laboratórios amostram a mesma amostra (risco de duplicidade)? | Não, são conjuntos de amostra totalmente disjuntos — não precisa de deduplicação entre fontes. |
| Onde a campanha (BA vs CDM) é resolvida pro arquivo do site? | Coluna `Proposta Comercial` do próprio Excel — confirmado visualmente, valores limpos e únicos por projeto. |
| `source_project` do SQL Server serve pra isso? | **Não** — é de outra fonte/modelo, descartado como sinal de campanha. |
| `codigoHga`/`alternate_name` pra VSOL | Mesmo mecanismo de hoje: parsing do identificador da amostra + join com `station`/`SYS_Sample` do SQL Server pelo nome da amostra. |
| De-para de parâmetro | Mesma planilha de sempre — só ganha linhas novas com os nomes de parâmetro da VSOL. |
| Execução das duas fontes | **Desacoplada** — cada fonte dispara e roda no seu próprio ritmo (freschor do banco é prioridade; não há necessidade de correção por overlap de amostra). |
| Rastreabilidade da fonte (Campo vs VSOL) | Campo `laboratorio` (já existe no schema hoje) + nome do arquivo de saída (`Dados_Tratados_<data>.xlsx` ou `Dados_Tratados_<arquivo_bruto>.xlsx`). |

## 3. Fontes de dados VSOL

### 3.1 Portal/Site (foco desta etapa)

Planilha única (`Sheet 1`), achatada — uma linha por amostra × parâmetro. Colunas observadas no arquivo
de exemplo:

```
Código da Amostra, Nº Amostra, Proposta Comercial, Identificação, Tipo de Amostra, Empresa Solicitante,
Data de Coleta, Data de Recebimento, Data de Publicação, Parecer, Contratante, Nº Proposta Comercial,
Ponto de Coleta, Previsão de Entrega, Situação da Amostra, Data da Situação Atual, Empresa Faturamento,
Representante, Grupo de Amostras, Identificação da Análise, Resultado da Análise,
Unidade de Medida da Análise
```

Pontos de atenção confirmados no arquivo de exemplo:

- ~~Encoding~~ — **correção**: cheguei a suspeitar de acentuação corrompida (`C�digo`,
  `Identifica��o`) ao inspecionar o arquivo, mas era só um artefato do terminal usado na análise. Byte a
  byte o arquivo já vem correto (`"Código da Amostra"`, `"Identificação"`) — `pandas`/`openpyxl` leem sem
  problema, nenhum tratamento de encoding é necessário.
- **Números com vírgula decimal**: `Resultado da Análise` vem como texto, ex. `"109,39"` — precisa de
  parsing locale-aware antes de virar `resultadoNumerico`.
- **Campanha confiável**: `Proposta Comercial` tem exatamente os valores esperados —
  `Projeto_1233_IC_BA - BARRO ALTO` e `Projeto_1233_IC_CDM_CODEMIN/GO` (confirmado via filtro do Excel,
  screenshot em conversa). Esse é o campo fonte da verdade pra resolver `campanha`.

### 3.2 E-mail (`SYS_Sample` + `SYS_SampleAnalysis`) — confirmado, em desenvolvimento

**Atualização 2026-09-15**: o laboratório confirmou o formato. Perfil feito em cima de 10 arquivos reais
enviados pela VSOL (`CAC4567_2026 REV.xlsx`, `CAC4567_2026 REV (EMAIL).xlsx` — mesmo conteúdo, ver nota
abaixo — e `CAC5148`, `CAC5213`, `CAC5227`, `CAC5342`, `CAC5351`, `CAC5353`, `CAC5409`, `CAC5443`, todos
`_2026.xlsx`). Estrutura confirmada (duas abas relacionadas por `Cod Amostra Lab`):

- `SYS_Sample`: `Codigo Ponto`, `Nome Amostra`, `Cod Amostra Lab`, `Data Coleta`, `Amostra Coletada`,
  `Razao Nao Coleta`, `Data Inicio Amostragem`, `Data Fim Amostragem`, `Prof inicio (m)`, `Prof fim (m)`,
  `Tipo Qualidade`, `Tipo Amostra`, `Matriz Monit`, `Tecnica Coleta`, `Laboratorio`, `Data Envio Lab`,
  `Data Recebimento Lab`, `Metodo Entrega`, `Cadeia Cust`, `Responsavel Coleta`, `Comentario`.
- `SYS_SampleAnalysis`: `Cod Amostra Lab`, `Cod Parametro`, `Unidade`, `Resultado Numerico`,
  `Nome Param Original`, `Resultado Original`, `Unidade Original`, `Resultado Textual`, `Qualificador`,
  `Data e Hora Analise`, `Metodo Analise`, `Tipo Analise`, `Fator Diluicao`, `LD`, `LQ`, `Comentario`.

Esse modelo (duas tabelas, amostra + parâmetro) é estruturalmente muito parecido com o schema que a API já
produz — a maior parte das colunas bate quase 1:1.

**Ainda não tem `Proposta Comercial`** nos 10 arquivos históricos analisados — confirmado com o Sinderley:
é uma coluna que o laboratório vai passar a adicionar em `SYS_Sample` (mesmo texto/valores já usados no
SITE, ex. `Projeto_1233_IC_BA`), ainda não chegou em nenhum arquivo real. **Bloqueia rodar a resolução de
campanha do e-mail em produção** até o primeiro arquivo com essa coluna chegar — ver seção 13.

**Boa notícia**: diferente do SITE, o e-mail já traz preenchidos os 3 campos que lá estavam bloqueados
(seção 4): `Metodo Analise` (100%), `Data e Hora Analise` (100%) e `LQ` (94,5%). Isso desbloqueia as
validações de método/holding time do `03_validacoes` pro lado da VSOL assim que a campanha estiver
disponível.

Pontos de atenção confirmados nos 10 arquivos:

- **Decimal inconsistente dentro da própria aba**: `Resultado Original` vem com **ponto**
  (ex. `"< 250.00"`, `"906958.15"` — diferente do SITE, que usa vírgula). `LQ` vem como texto com
  **vírgula** (ex. `"250,00"`). `LD` vem numérico com ponto. Cada coluna precisa do parsing certo — não dá
  pra tratar a aba inteira com uma regra só de locale.
- **Qualificador embutido no resultado**: mesmo padrão do SITE — 9.938 de 11.776 resultados (84%) vêm como
  texto com prefixo `<`/`>` (ex. `"< 250.00"`). Reaproveita `_parse_resultado` (seção 4/notebook), a regex
  já aceita ponto e vírgula.
- **`Matriz Monit`** usa códigos curtos — `SO`, `ASUB`, `LNAPL` — diferente do SITE (`Solo`,
  `Água subterrânea`). Precisa de de-para próprio (`LNAPL` = produto livre/fase separada, matriz nova que
  não existe ainda no schema atual).
- **`Nome Amostra`/`Codigo Ponto`** usam o mesmo formato de identificador do SITE
  (`SDI-123-FL-070726 - 0,8`) — o join com `station`/`SYS_Sample` do SQL Server (seção 6) se aplica igual.
- **`Cod Amostra Lab`** (chave entre as duas abas) tem sufixo `/2026.0` ou `/2026.1`. O sufixo `.1`
  corresponde exatamente às linhas com `Tipo Analise == "Reanálise"` — é uma propriedade do código de lab
  inteiro, não por parâmetro (nunca aparece `Inicial` e `Reanálise` pro mesmo `Cod Amostra Lab` +
  `Cod Parametro`). Em todos os 8 arquivos "normais", cada amostra de campo tem exatamente 1
  código de lab. Não precisa de lógica de merge/supersede — reportagem repetida (mesmo laboratório reemitir
  resultado em uma entrega futura) já não é tratada entre Runs nem para a Campo hoje, então não é caso
  especial da VSOL.
- **Regra de qualidade nova — amostra/parâmetro deve ser único**: `CAC4567_2026 REV.xlsx` e
  `CAC4567_2026 REV (EMAIL).xlsx` (mesmo conteúdo — o `REV.xlsx` só tem uma coluna extra com 2 anotações
  manuais do Sinderley, não é diferença de formato do lab) são uma **reemissão/correção** pontual de 2
  amostras (`SDI-123-FL-070726 - 0,8` e `SDI-123-FL-060726 - 0,6`), cada uma dividida em 2 códigos de lab.
  Dentro dessa divisão, 4 parâmetros de controle se repetem para a mesma `Nome Amostra` sob códigos de lab
  diferentes — 3 batem exatamente, mas `4-Bromofluorobenzeno (TPH)` vem com **valores diferentes**
  (96,98% vs 81,14% numa amostra; 105,38% vs 82,14% na outra). Esse padrão **não aparece em nenhum dos 8
  arquivos normais** — é exclusivo desse arquivo de revisão, e foi devolvido para a VSOL confirmar qual
  valor está certo. **Decisão**: o pipeline (`01_extracao_excel.ipynb`) detecta esse caso de forma
  genérica — mesma `Nome Amostra` + `Cod Parametro` com `Resultado Original` divergente entre códigos de
  lab — e **exclui só as amostras conflitantes** da carga (loga como aviso acionável), sem travar o
  arquivo inteiro nem depender do nome do arquivo.

## 4. Schema canônico de destino (Bronze)

Esse é o schema que `01_extracao_api` já produz hoje (função `parse_hga_api_json_to_df`,
[01_extracao_api.ipynb](../notebooks/01_extracao_api.ipynb)) e que **toda fonte nova deve convergir para
o mesmo formato**, para que `02_limpeza`/`03_validacoes`/`04_envio_sharepoint` não precisem saber a
origem do dado:

```
codigoHga, idAmostra, nomeAmostra, descricaoAmostra, matriz, dataHoraAmostragem, codigoQualidade,
frequencia, laboratorio, comentario_amostra, parent, dataEnvioLab, dataRecebLab, profInicial, profFinal,
composta, coletada, acreditacao, legislacao, finalidade, campanha, motivoNaoColeta, dataLiberacao,
parametroPadrao, resultadoNumerico, dataHoraAnalise, resultadoTexto, unidadePadrao, qualifier,
limiteDeteccao, limiteQuantificacao, parametroOriginal, resultadoOriginal, unidadeOriginal,
metodoAnalise, comentario_parametro, tipoAnalise, reportavel, qaqcFlag, acreditacaoMetodo,
CC_* (bloco de cadeia de custódia)
```

Mapeamento proposto **SITE → canônico** (a confirmar linha a linha durante a implementação):

| Canônico | Origem no SITE | Observação |
|---|---|---|
| `campanha` | `Proposta Comercial` (parseado) | fonte da verdade — ver seção 3.1 |
| `nomeAmostra` / `descricaoAmostra` | `Identificação` | |
| `matriz` | `Tipo de Amostra` | |
| `dataHoraAmostragem` | `Data de Coleta` | |
| `dataRecebLab` | `Data de Recebimento` | |
| `dataLiberacao` | `Data de Publicação` | |
| `laboratorio` | constante `"VSOL"` | não há coluna de lab no SITE |
| `parametroPadrao` / `parametroOriginal` | `Identificação da Análise` | |
| `resultadoNumerico` / `resultadoOriginal` | `Resultado da Análise` | parsing de vírgula decimal |
| `unidadePadrao` / `unidadeOriginal` | `Unidade de Medida da Análise` | |
| `codigoHga` / `alternate_name` | derivado via join (seção 5/6) | chave = `Identificação` (formato `SDN-83-SO-100826-0,5`) — **não** usar `Ponto de Coleta`, vem 100% vazio no arquivo real (ver seção 14) |
| `qualifier` | derivado da própria `Resultado da Análise` | parsing de prefixo `<`/`>` no texto (ex.: `"< 0,0030"` → `qualifier="<"`, valor `0,0030`) |

### Campos do `api_validado` sem equivalente no SITE — status de cada um

Comparado à lista final que o `03_validacoes` grava (`colunas_finais_1`), estes campos não têm coluna
correspondente no Excel do SITE. Status de cada um (decisão do Sinderley em 2026-09-11):

| Campo final | Situação |
|---|---|
| `laboratory` | **Resolvido** — constante `"VSOL"` para toda linha dessa fonte. |
| `qualifier` | **Resolvido** — derivado por parsing de `Resultado da Análise` (ver tabela acima). |
| `sample_date_sent`, `quality_code`, `frequency`, `result_comment`, `sample_comment` | **Sem ação necessária** — esses campos não são carregados no banco final, então ficam vazios/nulos para linhas VSOL sem problema. |
| `analysis_method`, `AnalysisDate`, `quantification_limit` (LQ) | **Bloqueado pro SITE, resolvido pelo E-MAIL.** O SITE não traz essas 3 colunas — inferi-las do texto do resultado cobriria só os ~85% qualificados, não os ~15% numéricos. Mas o formato **e-mail já traz as 3** (`Metodo Analise`, `Data e Hora Analise`, `LQ`), ver seção 3.2. Não vale mais a pena pedir isso ao SITE — quando o e-mail estiver em produção, as validações de método/holding time do `03_validacoes` passam a rodar pra VSOL a partir dessa fonte. |

### Mapeamento proposto **E-MAIL → canônico**

Mesmo schema canônico da tabela acima. Diferente do SITE, a leitura passa primeiro por um join
(`SYS_SampleAnalysis` ⋈ `SYS_Sample` por `Cod Amostra Lab`) — a tabela abaixo já assume o resultado desse
join:

| Canônico | Origem no E-MAIL | Observação |
|---|---|---|
| `campanha` | `Proposta Comercial` (`SYS_Sample`, parseado) | **ainda não existe em nenhum arquivo real recebido** — pendente do laboratório, ver seção 3.2/13 |
| `idAmostra` | `Cod Amostra Lab` | chave de join entre as duas abas |
| `nomeAmostra` / `descricaoAmostra` | `Nome Amostra` | mesmo formato de identificador do SITE (`SDI-123-FL-070726 - 0,8`) |
| `matriz` | `Matriz Monit` | códigos curtos (`SO`, `ASUB`, `LNAPL`) — de-para próprio, diferente do de-para do SITE |
| `dataHoraAmostragem` | `Data Coleta` | |
| `dataRecebLab` | `Data Recebimento Lab` | |
| `dataEnvioLab` | `Data Envio Lab` | 100% vazio nos arquivos observados, mas existe no schema |
| `dataHoraAnalise` | `Data e Hora Analise` | **novo** — SITE não tinha |
| `laboratorio` | constante `"VSOL"` | mesmo padrão do SITE |
| `parametroPadrao` / `parametroOriginal` | `Cod Parametro` | apesar do nome, vem com o nome do parâmetro, não um código — mesma planilha de de-para (seção 7) |
| `resultadoNumerico` / `resultadoOriginal` | `Resultado Original` | parsing de **ponto** decimal (diferente do SITE, que é vírgula) |
| `unidadePadrao` / `unidadeOriginal` | `Unidade Original` | |
| `qualifier` | derivado de `Resultado Original` | mesma regex do SITE (`_parse_resultado`), já aceita ponto e vírgula |
| `metodoAnalise` | `Metodo Analise` | **novo** — SITE não tinha |
| `limiteQuantificacao` | `LQ` | **novo** — SITE não tinha; vem como texto com vírgula decimal (ex. `"250,00"`), diferente de `Resultado Original` (ponto) — precisa de cast próprio em `02_limpeza.ipynb` |
| `tipoAnalise` | `Tipo Analise` | `"Inicial"` ou `"Reanálise"` — carregado pro schema só como rastreabilidade, sem lógica de merge (ver seção 3.2) |
| `codigoHga` / `alternate_name` | derivado via join (seção 5/6) | mesma chave (`Nome Amostra`) e mesmo mecanismo do SITE |

## 5. Resolução de campanha (BA vs CDM)

- **SITE**: parsing de `Proposta Comercial` (contém literalmente `Projeto_1233_IC_BA` ou
  `Projeto_1233_IC_CDM`) → mapear pra chave do `config/projetos.py`.
- **`source_project` do SQL Server**: descartado — é outro modelo de dado, não confiável pra essa
  finalidade.
- **E-mail**: em aberto, fora de escopo por ora (seção 13).

## 6. `codigoHga` / `alternate_name` via join com `station`

Mecanismo hoje (`02_limpeza.ipynb`, célula da query SQL):

```sql
select
    s.Name as codigoHga,
    s.alternate_name,
    smp.Name as SampleName
from station s
join SYS_Sample smp
    on s.ID = smp.Station
where source_project = '{cfg["source_project_sql"]}'
```

Pra VSOL, mantém a mesma ideia: casar pelo identificador da amostra (`Identificação`/`Ponto de Coleta`)
contra `SampleName` dessa mesma tabela. Como a campanha do SITE já vem confiável de `Proposta Comercial`
(seção 5), **não é necessário tirar o filtro `where source_project`** aqui — ele pode continuar filtrando
pelo projeto já resolvido, exatamente como a Campo já faz hoje. (A ideia de usar esse join pra descobrir a
campanha em si foi avaliada e descartada — ver seção 5.)

## 7. De-para de parâmetro

Mesma planilha de de-para já usada hoje (`depara_filename` / `sharepoint_depara_folder` em
`config/projetos.py`) — sem estrutura nova. Conforme os nomes de parâmetro da VSOL (`Identificação da
Análise` no SITE) aparecerem sem mapeamento, adicionar as linhas correspondentes nessa mesma planilha.

**Revisão 2026-12-15**: `sharepoint_depara_folder` mudou de pasta — saiu de dentro da pasta de cada
projeto (`.../Investigação Confirmatória/Depara`) e passou para uma pasta única, compartilhada por
todos os projetos, direto em `Suporte Digital`:
`General/06 - Análise de dados/Suporte Digital/Depara`. O arquivo (`depara_filename`) e o
mecanismo (planilha única pros três projetos) não mudam, só o caminho.

## 8. Estrutura do Data Lake

Mantém o layout medallion já existente, só espelhando a origem dentro de cada camada:

```
/mnt/wst/<projeto>/
├── BRONZE/
│   ├── api/apiCAMPO_<inicio>_<fim>_<timestamp>/      ← já existe (Campo)
│   ├── vsol/vsolSITE_<data_arquivo>_<timestamp>/     ← novo (Bronze canônico, colunas renomeadas pro schema interno)
│   └── vsol_bruto/vsolSITE_<data_arquivo>_<timestamp>/ ← novo (cópia integral do arquivo, sem filtro nem rename — usada na aba "Dados Originais")
├── SILVER/
│   ├── api_limpo/                                     ← 02_limpeza (compartilhado)
│   ├── api_validado/<output_filename>/                ← 03_validacoes (compartilhado)
│   ├── resumo_por_estacao/ , resumo_amostra/ , parametro_extra/ , metodo/ , holding/ , ...
│   └── export_continuo/Dados_Tratados_<data>.xlsx (ou Dados_Tratados_<arquivo_bruto>.xlsx) ← 04_envio_sharepoint (compartilhado)
├── GOLD/
└── execution_log/
```

**Decisão**: a divisão por projeto acontece já na escrita da Bronze — `01_extracao_excel` recebe `projeto`
como widget, filtra pra ele via `Proposta Comercial`, e grava só aquela fatia no `BRONZE/vsol/` daquele
projeto (mesmo princípio que `01_extracao_api` já aplica hoje: busca tudo, filtra por campanha, só então
grava).

**Correção de rota (2026-09-11)**: a primeira tentativa criou um `02_limpeza_vsol.ipynb` separado, cópia
de `02_limpeza.ipynb`. Ao portar célula a célula ficou claro que isso era duplicação desnecessária —
normalização de data, join de Station, de-para de amostra e de parâmetro/unidade são **idênticos**
independente da fonte, porque `01_extracao_excel` já entrega o mesmo schema canônico que a API entrega.
As únicas diferenças reais eram os caminhos de pasta (Bronze/Silver). Solução adotada: **um widget
`fonte`** (`"api"` por padrão, ou `"vsol"`) direto em `02_limpeza.ipynb` e `03_validacoes.ipynb`, só pra
escolher os 2 caminhos que precisam mudar — sem duplicar as ~40 células de lógica que são as mesmas pras
duas fontes. `02_limpeza_vsol.ipynb` foi removido.

Regra geral usada pra decidir o que vira widget/branch e o que não vira: **um tratamento que não faz mal
nenhum rodar em cima do dado da Campo entra direto no notebook compartilhado, sem condicional** — foi o
caso da normalização de matriz, que já ficou case-insensitive nos dois notebooks (cobre `"Água
Subterrânea"` da API e `"Água subterrânea"` do SITE com a mesma linha). Só vira `if fonte == ...` o que
literalmente muda de pasta/caminho. E o que é **genuinamente específico da VSOL** (parsing de
qualificador do resultado, filtro de amostra pendente) fica isolado dentro do `01_extracao_excel.ipynb` —
esse notebook nunca roda pra Campo, então não tem risco de vazar tratamento de uma fonte pra outra.

`02_limpeza.ipynb` grava `SILVER/api_limpo` com `mode("overwrite")` — não é uma tabela cumulativa, é o
"lote em processamento" daquele Run. Como Campo e VSOL rodam desacopladas (podem coincidir no tempo), se
gravassem no mesmo caminho uma execução apagaria o lote da outra. Por isso, com `fonte="vsol"`, o
`02_limpeza.ipynb` grava em `SILVER/api_limpo_vsol` em vez de `api_limpo` — e o `03_validacoes.ipynb`
(mesmo widget `fonte`) lê do caminho correspondente. **Resolvido** — não precisa mais de um
`03_validacoes_vsol.ipynb` dedicado.

**Importante para o Job da Campo**: nenhuma mudança de configuração necessária nele. O widget `fonte`
tem default `"api"` — como o Job da Campo não passa esse parâmetro hoje, ele automaticamente cai no
default e reproduz exatamente o comportamento atual. Só o Job da VSOL precisa passar `fonte=vsol`
explicitamente nas tasks de limpeza/validação.

A garantia de "não perder o dado bruto original" não depende de manter uma cópia não-dividida no lake: o
**Excel original enviado pela VSOL continua intacto no SharePoint**. Convenção: mover o arquivo pra uma
subpasta `processado/<data>/` depois que `01_extracao_excel` concluir com sucesso (nunca apagar) — isso
é o que permite reprocessar do zero se a lógica de resolução de campanha precisar de ajuste depois.

### 8.1 Tabelas catalogadas para o Power BI (Hive metastore)

**Nova em 2026-12-17**: além da pasta por execução (`SILVER/api_validado/<output_filename>/`,
`SILVER/resumo_amostra/<output_filename>/`, `SILVER/metodo/<output_filename>/`,
`SILVER/holding/<output_filename>/`, acima — que continuam existindo do jeito que já eram,
inalteradas), `03_validacoes.ipynb` passou a manter também, para cada uma dessas quatro, uma
**tabela única e acumulada**, registrada no Hive metastore do workspace — pra servir de
fonte estável pro Power BI, no mesmo padrão `Databricks.Catalogs` já usado por outros relatórios da
empresa (`Catalog="hive_metastore"`, `Database=<projeto>`). Implementado originalmente na função
`merge_tabela_catalogo` (célula logo após a gravação da Silver) — **substituída em 2026-12-21 (3)**
por `substituir_tabela_catalogo_por_arquivo` em todas as tabelas, ver mais abaixo:

| Base | Tabela | Situação em 2026-12-21 |
|---|---|---|
| Resultados validados | `validado` | Mantida, agora com auto-cura |
| Resumo por amostra | `resumo_amostra` | **Removida do Hive em 2026-12-21** — ver nota abaixo |
| Método divergente | `metodo` | Mantida, agora com auto-cura |
| Holding time vencido | `holding` | Mantida, agora com auto-cura |

**Nova em 2026-12-21**: `05_qaqc.ipynb` passou a manter, no mesmo padrão, uma tabela por checagem
de QAQC (Surrogate, Total vs. Dissolvido, DBO vs. DQO, Cromo — as checagens de Branco e
RPD/Réplica foram removidas, por não fazerem sentido fora de uma consulta manual ao banco de
amostras):

| Checagem | Tabela |
|---|---|
| Surrogate fora da faixa 80–120% | `qaqc_surrogate` |
| Dissolvido maior que Total | `qaqc_totais_dissolvidos` |
| DBO maior que DQO | `qaqc_dbo_dqo` |
| Inconsistência entre espécies de Cromo | `qaqc_cromo` |

Cada tabela só recebe as linhas que já estão com alguma flag disparada naquela checagem (mesmo
filtro que vira aba no Excel consolidado de QAQC) — colunas enxutas, com nomes amigáveis
(`Parametro`, `Codigo da Amostra`, `Codigo do Laboratorio`, `Status` com o texto da flag,
`Arquivo de Origem` com o `data_source` da execução que gerou a linha), sem nenhuma coluna
técnica do pipeline.

**Diferença importante na coluna `Laboratorio`**: em `03_validacoes.ipynb`, cada execução processa
só uma fonte (`fonte` = `"api"` ou `"vsol"`). Já `05_qaqc.ipynb` junta Campo + VSOL no mesmo
`df_api` numa execução só (o widget `fonte` ali só indica qual Job disparou a rodada, não filtra
dado — ver `README.md`, tabela de widgets) — por isso `05_qaqc.ipynb` calcula `Laboratorio` por
linha, a partir da fonte real de cada uma (`fonte_qaqc`), em vez de usar o widget. Essa é também a
razão de `substituir_tabela_catalogo_por_arquivo` (abaixo) receber a lista de combinações
`(data_source, Laboratorio)` a substituir como argumento, em vez de calculá-la sozinha: em
`03_validacoes.ipynb` é sempre uma combinação só (a execução inteira), em `05_qaqc.ipynb` pode ser
até duas (uma por fonte).

**Nova em 2026-12-21 (2)**: `03_validacoes.ipynb` passou a catalogar também três listas de
"problema" que antes só existiam como aba do Excel / pasta por execução: `amostra_nao_cadastrada`,
`parametro_fora_escopo` e `parametro_sem_mapeamento`. São listas que o time de campo corrige e
depois reprocessa o mesmo EDD pra conferir — com MERGE normal (só insere/atualiza, nunca remove)
a linha resolvida ficaria parada na tabela pra sempre, mostrando no Power BI um problema já
corrigido. Isso foi o motivo original da função `substituir_tabela_catalogo_por_arquivo`, que
depois (**2026-12-21 (3)**, abaixo) passou a ser usada em **todas** as tabelas, não só nessas três.

**Nova em 2026-12-21 (3) — consolidação final**: todas as tabelas catalogadas (as 4 originais +
as 3 de "problema" + as 4 de QAQC) passaram a usar `substituir_tabela_catalogo_por_arquivo`,
substituindo de vez `merge_tabela_catalogo` (removida dos dois notebooks — nenhuma tabela usa mais
MERGE por chave). Resumo do que mudou nessa consolidação:

- **Toda tabela agora tem auto-cura**: reprocessar o mesmo arquivo (`data_source`) depois de
  corrigir o problema faz a linha antiga sumir de verdade — não só as 3 de "problema", mas também
  `validado`, `metodo`, `holding` e as 4 de QAQC, que antes ficavam com a limitação de nunca
  remover uma linha (ver a seção "Limitação conhecida", abaixo — hoje só documenta a história,
  não é mais verdade pra nenhuma tabela).
- **`resumo_amostra` saiu do Hive** (a pedido do Sinderley) — continua existindo normalmente como
  aba do Excel (`df_resumo_amostra`), só não tem mais tabela catalogada.
- **Padronização de nomes de coluna em todas as tabelas "amigáveis"** (`metodo`, `holding`,
  `parametro_fora_escopo`, `amostra_nao_cadastrada`, e as 4 de QAQC): `Codigo da Amostra` (que
  antes vinha de `sample_id`, o código do **laboratório**) virou `Codigo do Laboratorio`;
  `Nome da Amostra` (que vinha de `sample_name`, o código da amostra no padrão de campo) virou
  `Codigo da Amostra`. `validado` não foi afetada — usa os nomes técnicos (`sample_id`,
  `sample_name`) direto, sem alias amigável.
- **`parametro_sem_mapeamento` redesenhada**: não tem mais nenhuma coluna por amostra
  (`Codigo da/do Laboratorio`, `Resultado`) — o problema ali é identificado por
  `Parametro Original` + `Unidade Original` + `Matriz` (é exatamente essa combinação que precisa
  ser adicionada na planilha de de-para pra resolver, não importa em qual amostra apareceu). A aba
  do Excel "Parametros Sem Mapeamento" também passou a mostrar só essas 3 colunas, em vez do
  conjunto completo (~32 colunas) que mostrava antes.
- `substituir_tabela_catalogo_por_arquivo` ganhou um parâmetro novo, `combinacoes_para_substituir`
  (lista de pares `(data_source, Laboratorio)` a apagar antes de inserir) — em
  `03_validacoes.ipynb` é sempre uma combinação só (`laboratorio_atual` calculado do widget
  `fonte` + `nome_excel_exportado`); em `05_qaqc.ipynb` pode ser até duas (uma por fonte, já que
  `df_api` ali junta Campo + VSOL), calculadas a partir do `df_api` completo — não apenas das
  linhas com flag, pra conseguir limpar uma linha antiga mesmo quando a checagem não encontra mais
  nenhum problema naquele arquivo. Ver `docs/guia-adicionar-tabela-powerbi.md` pro padrão
  atualizado (agora o único documentado).

**Nova em 2026-12-22**: duas tabelas novas, pensadas pra fechar lacunas do BI de validação
(Power BI) que as tabelas acima não cobriam — "quantos arquivos chegaram" e "o pipeline rodou
sem erro" não tinham fonte própria, só dava pra aproximar a partir de `validado` (que nem
sempre existe, se o arquivo falhar antes de gerar nenhuma linha validada):

| Tabela | O que é | Gravada por | Padrão de escrita |
|---|---|---|---|
| `arquivos` | Uma linha por arquivo recebido (`data_source`+`Laboratorio`) — contagens de amostras/resultados (repassadas de `03_validacoes.ipynb` via `taskValues`) e o link do SharePoint (`web_url` do retorno de `upload_file()`, antes descartado em texto livre) | `04_envio_sharepoint.ipynb` | `substituir_tabela_catalogo_por_arquivo` (auto-cura) |
| `execution_log` | O log de execução que já existia (`persistir_log()`, Delta em `SILVER/execution_log`) — agora também registrada no Hive metastore, com `data_source`/`Laboratorio` por linha quando disponível | Todos os 6 notebooks (duplicado, mesmo padrão de sempre) | Append simples — é histórico, nunca é "substituído" |

`arquivos` é gravada em `04_envio_sharepoint.ipynb`, não em `03_validacoes.ipynb`, de propósito:
é o único lugar do pipeline que já tem o retorno do `upload_file()` (com o `web_url`), e `03` não
tem motivo pra saber nada sobre SharePoint. As contagens (`qtd_amostras`, `qtd_resultados_total`,
`qtd_resultados_validado`) são calculadas em `03_validacoes.ipynb` (onde já existem
`df_formatado_1`/`df_formatado_final`) e repassadas por `dbutils.jobs.taskValues.set` — mesmo
mecanismo já usado por `output_filename`/`arquivo_bruto` entre `01` e `02`/`04`. **Pendente**: o
`taskKey` usado em `04_envio_sharepoint.ipynb` pra ler esses valores (`TASK_KEY_VALIDACOES`, hoje
com o palpite `"03_validacoes"`) precisa ser confirmado contra o nome real da task no Job do
Databricks (Campo e VSOL) — ver comentário no notebook; enquanto não confirmado,
`debugValue=0` evita que a leitura errada derrube o envio ao SharePoint, só deixa as contagens
zeradas naquela execução.

`execution_log` não usa `substituir_tabela_catalogo_por_arquivo` — continua um log histórico
(append simples, nunca apaga linha antiga), só passou a ter `CREATE TABLE ... USING DELTA
LOCATION` (uma vez, se ainda não existir) pra aparecer em `Databricks.Catalogs` como as demais.
**`data_source` nem sempre é o mesmo valor que as tabelas acima usam pra essa chave**: em
`01_extracao_api.ipynb`/`01_extracao_excel.ipynb` e `02_limpeza.ipynb`, que rodam antes de
`nome_excel_exportado` existir, é o nome da pasta do Bronze (`nome_pasta`/`output_filename`,
formato `apiCAMPO_..._.../vsolSITE_...`) — **não** o nome do Excel final
(`Dados_Tratados_*.xlsx`) usado a partir de `03_validacoes.ipynb` em diante. Pensado só pra
monitorar a saúde do pipeline (etapa por etapa, sucesso/aviso/erro), não pra cruzar com as
outras tabelas catalogadas pelo mesmo `data_source` — quem precisar disso tem que tratar as duas
"eras" de nome separadamente. Em `05_qaqc.ipynb`, que junta Campo + VSOL numa execução só,
`data_source` fica sempre nulo (só `Laboratorio`, a partir do widget `fonte` que disparou o Run).

Todas em `hive_metastore.<projeto>.<nome_da_tabela>`, armazenadas fisicamente em
`SILVER/power_bi/<nome_da_tabela>` — um caminho **estável**, sem subpasta nova a cada execução.
**Sem prefixo `api_`** (revisão 2026-12-17: removido a pedido do Sinderley — o dado vem tanto da
API da Campo quanto da VSOL, então esse prefixo não fazia sentido) e **fora de `SILVER/<nome>`
direto**, porque `resumo_amostra`, `metodo` e `holding` já são nomes usados pelas pastas por
execução (`SILVER/resumo_amostra/<output_filename>`, `SILVER/metodo/<output_filename>`,
`SILVER/holding/<output_filename>`, seção 8 acima) — usar o mesmo nome colidiria fisicamente com
elas. A subpasta `power_bi/` resolve isso sem precisar prefixar o nome da tabela.

**Revisão 2026-12-17 (correção de rota)**: a primeira versão criava uma tabela por fonte
(`api_validado_campo`/`api_validado_vsol` etc.). Reavaliado no mesmo dia — ficou ruim demais de
usar no Power BI (o dobro de consultas, uma por fonte x tabela x projeto, sem jeito simples de
comparar/filtrar as duas fontes lado a lado no mesmo visual). Trocado por **uma tabela só por
tipo**, com uma coluna `Laboratorio` (valores `"Campo"`/`"VSOL"`) adicionada à linha antes do
MERGE — no Power BI isso vira um segmentador de dados comum, em vez de duas consultas
separadas. `Laboratorio` entra na chave do MERGE (ver tabela acima) só pra garantir que uma
amostra da Campo nunca colida com uma da VSOL que tenha por coincidência o mesmo código.

**Correção 2026-12-18**: a tabela `validado` quebrava com `DELTA_MERGE_UNRESOLVED_EXPRESSION`
ao rodar a Campo depois de já ter rodado a VSOL (ou vice-versa) — `data_source` só existia em
`df_formatado_1` quando `fonte == "vsol"`, então o `whenMatchedUpdateAll()` não conseguia
resolver essa coluna quando faltava de um lado. Corrigido calculando o nome do Excel a ser
exportado (`nome_excel_exportado`) mais cedo no notebook e usando ele como `data_source` nas
duas fontes, sempre (ver seção 12). A pedido do Sinderley, `resumo_amostra` também passou a
levar `data_source` — mas só na cópia que vai pro Hive metastore (`df_resumo_amostra_catalogo`,
criada com `.withColumn` logo antes do MERGE); a aba "Resumo Amostra" do Excel final continua
usando `df_resumo_amostra` original, sem essa coluna. Como a tabela `resumo_amostra` já existia
sem `data_source`, o MERGE passou a rodar com
`spark.conf.set("spark.databricks.delta.schema.autoMerge.enabled", "true")` antes do
`.execute()`, pra deixar a coluna nova ser adicionada automaticamente ao schema da tabela (linhas
antigas ficam com `NULL` nela) em vez de quebrar. (Essa parte sobre `resumo_amostra` é só
histórico: em 2026-12-21 (3) essa tabela foi removida do Hive metastore — ver "Nova em
2026-12-21 (3)" acima —, então hoje `resumo_amostra` só existe como aba do Excel, sem
`data_source` nem MERGE.)

**Alimentação histórica até 2026-12-21 — MERGE (upsert), não overwrite nem append simples**: a
cada execução, a nova linha era comparada com a tabela pela chave. Se a combinação já existisse, a
linha era **substituída** pelo dado novo; se não, era **inserida**.

**Limitação conhecida, aceita pelo Sinderley em 2026-12-17, resolvida em 2026-12-21 (3)**: o MERGE
nunca **removia** uma linha — se um problema fosse corrigido numa execução futura e a linha
correspondente deixasse de aparecer no resultado daquela execução, a linha antiga **permanecia**
na tabela até a mesma chave aparecer de novo com dado atualizado. Essa era a razão de
`substituir_tabela_catalogo_por_arquivo` ter sido criada (ver acima) — e, com a consolidação de
2026-12-21 (3), nenhuma tabela catalogada usa mais MERGE por chave, então essa limitação não se
aplica a nenhuma delas hoje.

**Migração das tabelas antigas (`api_*_campo`/`api_*_vsol`, e depois `api_validado`/
`api_resumo_amostra`)**: cada revisão deixou um rastro de tabelas órfãs no Hive metastore —
primeiro as separadas por fonte (`api_validado_campo`/`api_validado_vsol` etc.), depois as
combinadas mas ainda com prefixo `api_` (`api_validado`, `api_resumo_amostra`), até chegar nos
nomes finais sem prefixo (`validado`, `resumo_amostra`, `metodo`, `holding`). Nenhuma é apagada
automaticamente — ficam paradas no Hive metastore até serem descartadas manualmente
(`DROP TABLE hive_metastore.PROJETO.NOME_ANTIGO` — substituindo `PROJETO` e `NOME_ANTIGO`),
depois que o dado relevante (se
precisar do histórico) for migrado pra tabela nova (`INSERT`/`UNION` com a coluna `Laboratorio`
adicionada manualmente). Quem já tinha consultas no Power BI apontando pros nomes antigos precisa
trocar o `Item=` pro nome novo (sem prefixo).

No Power BI, conector Databricks (`Get Data → Databricks`), o mesmo padrão M usado em outros
relatórios:

```text
Databricks.Catalogs(<Server Hostname>, <HTTP Path>, [Catalog="hive_metastore", Database="<projeto>", EnableAutomaticProxyDiscovery=null])
```

`Database` é a chave do projeto em `config/projetos.py`, em minúsculo (o Hive metastore sempre
minúsculiza nome de schema/tabela — ex.: `1233_IC_BA` vira `1233_ic_ba`), navegando até a tabela
desejada (`api_validado`, `api_resumo_amostra` etc.) e filtrando por `Laboratorio` dentro do
próprio Power BI.

## 9. Notebooks — novo vs reaproveitado

| Notebook | Situação |
|---|---|
| `01_extracao_api.ipynb` | **Inalterado.** Continua só Campo — diferença de fonte real demais pra unificar (HTTP+JSON vs Excel). |
| `01_extracao_excel.ipynb` | **Em desenvolvimento** (`notebooks/01_extracao_excel.ipynb`). Recebe `projeto`/`arquivo` como widget hoje; ganhando um terceiro widget `formato` (`"auto"`/`"site"`/`"email"`, default `"auto"` — detecta pelo nome das abas do arquivo baixado) pra decidir entre os dois branches de leitura. Branch SITE inalterado (aba única, filtra via `Proposta Comercial`, filtra pendentes `Situação == Recebida`, parseia qualificador). Branch E-MAIL novo: lê `SYS_Sample` + `SYS_SampleAnalysis`, faz o join, checa duplicidade amostra/parâmetro (seção 3.2), mapeia pro schema canônico (seção 4). Os dois branches convergem pro mesmo `df_bronze` antes da gravação — só a leitura/mapeamento muda. Não testado em Databricks real ainda (só validado localmente com pandas puro contra os 10 arquivos reais). |
| `02_limpeza.ipynb` | **Editado, não duplicado** — ganhou o widget `fonte` (`"api"`/`"vsol"`) que só escolhe 2 caminhos de pasta (Bronze lida, Silver gravada) e uma pequena melhoria (matriz case-insensitive) que serve pras duas fontes. Toda a lógica de join/de-para/conversão continua uma só, compartilhada. Diff pequeno (~15 linhas) — não testado com dado VSOL real ainda. |
| `03_validacoes.ipynb` | **Editado, não duplicado** — mesmo widget `fonte`, só nas 2 linhas que definiam o caminho de leitura do Silver/Bronze. Resto do notebook (validação de método/holding time/escopo) inalterado. Não testado com dado VSOL real ainda. |
| `04_envio_sharepoint.ipynb` | **Editado (2026-12-15)** — continua só varrendo `SILVER/export_continuo` pelo padrão do nome do arquivo (`Dados_Tratados_\d{8}\.xlsx` pra API, nome exato `Dados_Tratados_<arquivo_bruto>.xlsx` pra VSOL), mas o envio ao SharePoint agora escolhe a pasta pelo widget `fonte`: `sharepoint_envio_folder_api` (`EDDs/Campo`) ou `sharepoint_envio_folder_vsol` (`EDDs/VSOL/EDDs Tratados`), em vez da antiga `sharepoint_envio_folder` única. Ver seção 1/12. |

## 10. Orquestração / Jobs no Databricks

### 10.1 Job "Campo (API)" — inalterado

Continua exatamente como hoje: 1 definição de Job, widgets `projeto`/`inicio`/`fim`, **dois agendamentos
separados** (um fixando `projeto=1233_IC_BA`, outro `projeto=1233_IC_CDM`) — nunca os dois projetos juntos
no mesmo Run. Essa regra já existe hoje no `README.md` do repo por causa de como o `taskValues` funciona
(ver nota abaixo) — e essa regra não muda com a chegada da VSOL, é só reafirmada.

### 10.2 Job "VSOL (Excel)" — novo, mesmo padrão da Campo

Depois de pesar a opção de rodar BA e CDM como duas ramificações paralelas dentro de um único Job Run (o
que exigiria mudar como `02_limpeza`/`03_validacoes`/`04_envio_sharepoint` recebem `output_filename`),
decidimos **não fazer isso** — complexidade desnecessária pra um ganho pequeno. Em vez disso, o Job da
VSOL copia exatamente o modelo que a Campo já usa:

- **1 definição de Job**, com os widgets `projeto` (igual à Campo) **e** `arquivo` (caminho do Excel que
  disparou o run — novo, só existe na VSOL).
- Cada Run processa **um projeto só**, nunca os dois juntos — `01_extracao_excel` recebe `projeto` e
  `arquivo`, lê o Excel indicado, filtra internamente só as linhas daquele projeto (via `Proposta
  Comercial`) e ignora o resto. Isso é o mesmo princípio de hoje: `01_extracao_api` também busca tudo e
  filtra pela campanha do projeto antes de gravar.
- **Gatilho**: quando o Power Automate detecta o arquivo novo na pasta do SharePoint, ele chama o `Run
  Now` da API do Databricks **duas vezes** — uma com `projeto=1233_IC_BA`, outra com
  `projeto=1233_IC_CDM` — sempre passando o mesmo `arquivo`. Não é um file-arrival trigger nativo do
  Databricks (ele não observa bibliotecas do SharePoint diretamente); quem detecta o arquivo e decide
  disparar é o próprio Power Automate.
- Se o arquivo daquela vez só tinha amostra de um dos dois projetos, o outro Run simplesmente processa
  zero registros — idempotente, sem erro, custo desprezível (mesma lógica de "sempre rodar os dois,
  mesmo sem novidade" que já tínhamos decidido, só que agora como dois Runs em vez de duas branches).

**Por que isso resolve o problema do `taskValues` sem tocar em nenhum notebook compartilhado**: cada Run
da VSOL passa a ter a mesma "forma" de um Run da Campo — um projeto só, uma única task de extração por
Run. Como `taskValues` nunca precisa distinguir duas coisas dentro do mesmo Run (só existe uma extração
por vez), o mecanismo de hoje (`taskKey="fetch_from_aga_api"` fixo) continua funcionando sem qualquer
alteração em `02_limpeza.ipynb`, `03_validacoes.ipynb` ou `04_envio_sharepoint.ipynb`.

## 11. Power Automate

**Revisão 2026-12-07** — arquitetura trocada: a pasta de pouso deixou de ser compartilhada (seção 1) e
o roteamento por projeto passou a acontecer no próprio Power Automate, pelo assunto do e-mail, não mais
pelo conteúdo do Excel (`Proposta Comercial`). Três flows:

- **Flow 1 — "VSOL: recebimento e-mail"** (novo). Gatilho "Quando um novo e-mail chega (V3)" na caixa
  compartilhada `edds@waterservicestech.com` (não é a caixa pessoal do Sinderley — no trigger do Power
  Automate, usar a opção de caixa compartilhada/"shared mailbox", apontando pra esse endereço, e
  garantir que a conta usada na conexão do Outlook tem permissão de acesso a essa caixa). Filtro:
  remetente contém `vsolgroup.com` **e** tem anexo (não filtra por pessoa — a VSOL envia de
  remetentes diferentes). O assunto sempre traz o projeto por extenso (ex.: `Envio de EDD - Projeto -
  Projeto_1233_IC_BA`), confirmado em e-mails reais recebidos:
  - Assunto contém `Projeto_1233_IC_BA` → ação "Salvar anexo" na pasta BA (seção 1).
  - Assunto contém `Projeto_1233_IC_CDM` → ação "Salvar anexo" na pasta CDM (seção 1).
  - Não bate com nenhum dos dois → salva na pasta antiga (`dados_brutos_vsol`, agora o fallback "não
    identificado") e dispara um aviso simples no Teams (webhook próprio ou reaproveitando um dos
    webhooks já cadastrados) pra revisão manual. Não dispara nenhum Job.
  - Logo após salvar (projeto identificado), **sem esperar o Job rodar ou terminar**: cria um card no
    Microsoft Planner — plano `0010_BR_TC_WST_SUPORTE_DIGITAL`, atribuído a
    `sinderley.dias@waterservicestech.com`, título no estilo de tarefas já existentes no plano (ex.:
    "Importar EDD VSOL {projeto} - CAC {numero} no HGA"). Criado sempre, mesmo que o Job venha a falhar
    depois — a atividade de importar no HGA existe de qualquer forma assim que o e-mail chega (ver
    seção 13).
- **Flow 2a — "VSOL: disparar Job (BA)"**. Gatilho "Quando um arquivo é criado" na pasta BA → **uma**
  ação HTTP `POST /api/2.1/jobs/run-now` do Databricks, `job_id` do Job "VSOL (Excel)",
  `projeto=1233_IC_BA`, `arquivo` = nome do arquivo que disparou o gatilho.
- **Flow 2b — "VSOL: disparar Job (CDM)"**. Igual ao 2a, na pasta CDM, `projeto=1233_IC_CDM`.

Os Flows 2a/2b substituem o flow único que existia antes (arquivo criado em `dados_brutos_vsol` →
sempre as duas chamadas HTTP, uma por projeto). Como agora cada pasta é exclusiva de um projeto, só uma
chamada HTTP é necessária por disparo — e o mecanismo serve tanto pro arquivo que o Flow 1 salvou quanto
pra quando o Sinderley solta um arquivo manualmente na pasta do projeto certo.

O widget `formato` do `01_extracao_excel.ipynb` (seção 9) continua detectando sozinho se o arquivo
pousado é SITE ou E-MAIL — nenhum flow precisa saber ou informar o formato.

Autenticação da chamada ao Databricks (token/PAT) deve ser resolvida com o mesmo padrão de segredos já
usado no projeto (`config/secrets.py` para o lado do notebook; do lado do Power Automate, guardar como
conexão segura, não como texto no corpo do flow).

**Notificação pós-Job**: não há um quarto flow. Os dois cards ("resumo" e "técnico") que
`04_envio_sharepoint.ipynb` já dispara ao final do Job (via webhook, seção 12) ganharam os campos
`laboratorio` ("Campo"/"VSOL") e `status_importacao` ("Tratamento concluído — aguardando importação no
HGA") — valem pras **duas fontes**, já que o Excel da Campo também precisa ser importado manualmente no
HGA depois do envio, não só o da VSOL. A diferença entre as fontes fica só no `laboratorio` do card; só
a criação do card no **Planner** (seção acima) é exclusiva da VSOL, porque só ela passa pelo Flow 1
(e-mail) — a Campo roda por agendamento, sem gatilho de e-mail. O ajuste visual do cartão (Adaptive
Card) é feito direto no Power Automate.

## 12. Convenção de nome de arquivo / rastreabilidade da fonte

- Coluna `laboratorio` (já existe no schema canônico) carrega `"Campo"` ou `"VSOL"` por linha — não
  precisa de coluna nova, só garantir que não é descartada no tratamento.
- Nome do arquivo final exportado usa o prefixo comum `Dados_Tratados_` pras duas fontes:
  `Dados_Tratados_<AAAAMMDD>.xlsx` (API) ou `Dados_Tratados_<arquivo_bruto>.xlsx` (VSOL — sempre
  vem de um Excel bruto, então não há nome genérico de fallback; sem `arquivo_bruto` nos
  `taskValues`, o notebook falha em vez de gerar um nome sem sentido). Campo e VSOL gravam no
  mesmo `folder_silver_export`, então o `04_envio_sharepoint.ipynb` precisa diferenciar: pra API
  exige o padrão completo `Dados_Tratados_\d{8}\.xlsx` (regex), e pra VSOL busca pelo nome exato
  `Dados_Tratados_<arquivo_bruto>.xlsx` — um prefixo comum sozinho não bastaria pra não misturar
  as duas fontes na mesma pasta.
- **Revisão 2026-12-17**: nome do arquivo e das abas do Excel simplificados e padronizados entre
  Campo e VSOL pra ficar mais claro pro time de campo (era `export_df_<data>_<fonte>.xlsx` com
  abas como `api_validado`/`holding`; ver notebook `03_validacoes.ipynb`, célula de exportação).
- **Revisão 2026-12-17 (2)**: aba "Dados Originais", pra VSOL, deixou de ser o Bronze canônico
  (que já vem com colunas renomeadas pro schema interno e com de-para de matriz/parse de
  resultado aplicados) e passou a ser uma cópia integral do arquivo que a VSOL mandou, sem
  nenhum filtro ou transformação — mesmas colunas e valores do Excel original, pra quem recebe
  poder conferir 1:1 contra o que foi enviado. Gravada pelo `01_extracao_excel.ipynb` em
  `BRONZE/vsol_bruto/<output_filename>` (ver célula "Gravacao Bronze - Arquivo Original VSOL") e
  lida pelo `03_validacoes.ipynb` no lugar do `BRONZE/vsol/<output_filename>` só pra essa aba —
  o `02_limpeza.ipynb` continua lendo `vsol/` (canônico) normalmente. Pra Campo/API a aba não
  mudou: o Bronze já usa os nomes de campo originais da API, então já era "o arquivo de origem".
- **Correção 2026-12-18**: a gravação Delta da cópia integral (ponto acima) quebrava em
  produção com `DELTA_INVALID_CHARACTERS_IN_COLUMN_NAMES` — os cabeçalhos originais do Excel
  da VSOL têm espaço (ex.: `"Codigo da Amostra"`), que o Delta não aceita em nome de coluna.
  `01_extracao_excel.ipynb` passou a sanear esses nomes (mesma regra/caractere `§` já usada em
  `03_validacoes.ipynb`) antes de gravar; `03_validacoes.ipynb` desfaz a troca
  (`restaurar_nomes_colunas_originais`) só na hora de montar a aba "Dados Originais" do Excel
  final, pra quem recebe continuar vendo o cabeçalho original (`"Codigo da Amostra"`, não
  `"Codigo§da§Amostra"`). Sem efeito no lado Campo/API (colunas programáticas, sem espaço).
- **Revisão 2026-12-17 (3)**: `df_sem_match`, `df_metodo` e `df_holding_time` passaram a ter só um
  subconjunto enxuto de colunas (antes tinham as ~34 colunas de `df_formatado_1`), já com nomes
  amigáveis pro time de campo — vale tanto pra gravação no Silver (`SILVER/erro_sampleName`,
  `SILVER/metodo`, `SILVER/holding`) quanto pro Excel final ("Amostras Nao Cadastradas", "Metodo",
  "Holding Time Vencido"), já que é o mesmo dataframe (ver `03_validacoes.ipynb`, logo após cada
  filtro). "Amostras Nao Cadastradas" não traz `Station`, porque essa coluna só é preenchida quando
  a amostra existe no banco — exatamente o caso que essa aba não cobre. Colunas finais:
  - "Amostras Nao Cadastradas": Data da Amostra (`sample_date`), Codigo da Amostra (`sample_id`),
    Nome da Amostra (`sample_name`).
  - "Metodo": Parametro (`chemical_name`), Nome da Amostra (`sample_name`), Codigo da Amostra
    (`sample_id`), Metodo Realizado (`analysis_method`), Metodo Planejado (`metodo_planejado`).
  - "Holding Time Vencido": Parametro (`chemical_name`), Nome da Amostra (`sample_name`), Codigo
    da Amostra (`sample_id`), Holding Time Realizado (`holding_time_executado`), Holding Time
    Planejado (`hodlgin_time_planejado`).
- **Revisão 2026-12-17 (4)**: coluna `data_source` adicionada só nessas 3 gravações Delta
  (`SILVER/erro_sampleName`, `SILVER/metodo`, `SILVER/holding`) — `"API_CAMPO"` pra Campo, ou o
  nome do Excel bruto da VSOL (mesmo valor usado no nome do arquivo exportado e na aba "Dados
  Originais"). Calculada ali mesmo (`_data_source_atual`), sem alterar `df_formatado_1`, pra não
  afetar nenhuma outra aba/tabela que já não tinha essa coluna. No Excel final ela não aparece
  (`.drop("data_source")` ao montar o dicionário `sheets`) — é só pra rastreabilidade no Delta.
- **Correção 2026-12-18 (2)**: `df_parametro_fora_escopo` tinha ficado de fora da limpeza acima
  (revisão 2026-12-17 (3)) — a aba "Parametro Fora Escopo" ainda exibia as ~34 colunas de
  `df_formatado_1`. Aplicado o mesmo tratamento: `df_parametro_fora_escopo` agora traz só
  Parametro (`chemical_name`), Nome da Amostra (`sample_name`), Codigo da Amostra (`sample_id`),
  Resultado (`value`), Unidade (`unit`), mais `data_source` (mesmo padrão da (4), removida antes
  do Excel final). Vale tanto pra gravação Silver (`SILVER/parametro_extra`) quanto pra aba
  "Parametro Fora Escopo" do Excel.
- **Correção 2026-12-18 (3)**: a tabela catalogada `validado` (seção 8.1) quebrava com
  `DELTA_MERGE_UNRESOLVED_EXPRESSION` ao rodar a Campo depois de já ter rodado a VSOL (ou
  vice-versa). Causa: `df_formatado_1` só ganhava a coluna `data_source` quando `fonte == "vsol"`
  (ver código antes desta correção) — quando a VSOL rodava primeiro, a tabela `validado` era
  criada já com essa coluna no schema; quando a Campo rodava depois (sem a coluna), o
  `whenMatchedUpdateAll()` do MERGE não conseguia resolver de onde tirar o valor de
  `data_source` pra atualizar a linha. Corrigido: o nome do Excel que vai ser exportado
  (`nome_excel_exportado`, ex. `Dados_Tratados_20261218.xlsx` pra Campo, ou
  `Dados_Tratados_<arquivo_bruto>.xlsx` pra VSOL) passou a ser calculado logo na célula do
  `df_formatado_1` — antes só existia na célula de exportação, mais abaixo — e usado como
  `data_source` nas **duas** fontes, sem condicional. A célula de exportação (`cell-30`) passou
  a reaproveitar esse mesmo valor (`filename = nome_excel_exportado`) em vez de recalculá-lo,
  garantindo que o `data_source` gravado seja sempre exatamente o nome do arquivo que de fato
  sai pro SharePoint. Efeito colateral aceito: a checagem de `arquivo_bruto` ausente pra VSOL
  (`RuntimeError`) passou a acontecer mais cedo no notebook (na célula do `df_formatado_1`, não
  mais só na exportação) — falha mais rápido, sem processar validações à toa quando o nome do
  arquivo não pode ser resolvido.
- **Revisão 2026-12-15**: além do nome do arquivo, a fonte agora também separa a **pasta de destino**
  no SharePoint — `04_envio_sharepoint.ipynb` envia pra `sharepoint_envio_folder_api` (`EDDs/Campo`)
  quando `fonte == "api"`, ou `sharepoint_envio_folder_vsol` (`EDDs/VSOL/EDDs Tratados`) quando
  `fonte == "vsol"` — em vez da antiga pasta única `sharepoint_envio_folder` (ver seção 1).

## 13. Itens abertos / próximos passos

1. ~~E-mail (`SYS_Sample`/`SYS_SampleAnalysis`) — fora de escopo~~ — **resolvido, em desenvolvimento**: o
   laboratório confirmou o formato (seção 3.2), mapeamento pro canônico desenhado (seção 4), branch
   `formato=email` sendo implementado em `01_extracao_excel.ipynb`.
1a. ~~Bloqueante restante do e-mail: `Proposta Comercial` ainda não chegou em nenhum arquivo real~~ —
   **resolvido por fora (2026-12-07)**: deixou de ser bloqueante. O projeto agora é resolvido pelo
   Power Automate (pasta de pouso exclusiva por projeto, roteada pelo assunto do e-mail — seção 11)
   antes do arquivo chegar ao notebook. `01_extracao_excel.ipynb` passou a tratar a coluna como
   opcional: quando presente, ainda filtra por ela (checagem extra); quando ausente, confia no widget
   `projeto` e pula o filtro por linha, sem bloquear a carga.
1b. ~~Pedir à VSOL 3 colunas hoje ausentes no export do SITE~~ — **resolvido pelo formato e-mail**, ver
   seção 4. Não vale mais a pena pedir ao SITE.
1c. **Devolver pro laboratório o caso do `CAC4567_2026 REV.xlsx`** (seção 3.2) — 2 amostras
   (`SDI-123-FL-070726 - 0,8` e `SDI-123-FL-060726 - 0,6`) com o parâmetro `4-Bromofluorobenzeno (TPH)`
   reportado com valores diferentes entre dois códigos de lab da mesma amostra. Pedir confirmação de qual
   valor está correto antes de reprocessar esse arquivo especificamente (o pipeline já detecta e exclui
   esse caso automaticamente, mas os dados ficam de fora da carga até a VSOL responder).
2. Confirmar, célula a célula, o mapeamento completo SITE → canônico da seção 4 (especialmente os campos
   sem equivalente óbvio: `frequencia`, `acreditacao`, `legislacao`, `finalidade`, `qaqcFlag`,
   `reportavel`, bloco `CC_*`).
3. ~~Testar `02_limpeza.ipynb`~~ — feito o rascunho de `02_limpeza_vsol.ipynb` portando a lógica célula a
   célula (normalização de data/matriz, join de Station, de-para de amostra e parâmetro). Falta testar
   com dado real em Databricks — não rodou ainda em ambiente nenhum.
4. Definir a convenção exata de nome de pasta Bronze da VSOL — já esboçado como `vsolSITE_<timestamp>`
   (SITE) / `vsolEMAIL_<timestamp>` (e-mail) no rascunho de `01_extracao_excel.ipynb` — e o mecanismo de
   `processado/<data>/` no SharePoint (mover arquivo após sucesso, ainda não implementado no rascunho).
5. ~~Cadastrar `sharepoint_vsol_bruto_folder` em `config/projetos.py`~~ — **resolvido**, agora com valor
   **distinto** por projeto (`1233_IC_BA`/`1233_IC_CDM`), cada um apontando pra sua própria pasta
   (seção 1).
6. ~~Decidir como `03_validacoes.ipynb` vai ler o Silver da VSOL~~ — **resolvido**: widget `fonte`
   adicionado direto em `02_limpeza.ipynb` e `03_validacoes.ipynb` (ver seção 8), sem duplicar notebook.
   Falta só testar com dado real.
7. **Construir os 3 flows do Power Automate (seção 11)** — fora deste repositório: Flow 1 (e-mail →
   pasta por projeto + card no Planner), Flow 2a/2b (arquivo criado → `run-now` do projeto). Os dois
   últimos substituem o flow único de "arquivo criado → 2 HTTP" que já existia em produção.
8. **CDM — completar `config/projetos.py`** antes do Job VSOL de CDM rodar de ponta a ponta:
   `escopo_filename_vsol`, `sharepoint_escopo_folder`, `teams_webhook_resumo_secret`/
   `teams_webhook_tecnico_secret` (hoje `TODO`). Pré-requisito separado — não bloqueia construir as
   pastas/flows da seção 11 para os dois projetos desde já.

## 14. Estudo do arquivo real do SITE (referência)

Perfil feito em cima de `samples-10_09_2026 (1) (1).xlsx` (17.034 linhas, 97 amostras distintas, extraído
em 2026-09-10) — usar como referência ao construir `01_extracao_excel`/`02_limpeza_vsol`, não como
garantia definitiva (validar de novo com um arquivo mais recente antes de codar):

- **Campanha**: `Projeto_1233_IC_BA - BARRO ALTO` (9.092 linhas) e `Projeto_1233_IC_CDM_CODEMIN/GO`
  (7.942 linhas) — confirma a seção 5.
- **Colunas 100% vazias nesse arquivo**: `Parecer`, `Representante`, `Ponto de Coleta`. Não usar nenhuma
  delas como chave ou fonte de dado.
- **`Situação da Amostra`** tem 3 estados: `Publicada` (8.574), `Recebida` (5.914), `A Faturar` (2.546).
  As 5.914 linhas `Recebida` são exatamente as que vêm com `Resultado da Análise` e `Data de Publicação`
  nulos — amostra recebida no lab mas ainda sem resultado. **Filtrar/tratar essas linhas como pendentes**,
  não como erro nem como resultado zerado.
- **Qualificador embutido no resultado**: 9.434 de 11.120 resultados preenchidos (85%) vêm como texto com
  prefixo, ex. `"< 0,0030"`, `"< 0,01"`. É daqui que `qualifier` é derivado (seção 4). Os ~15% restantes
  são numéricos puros (ex. `"109,39"`), decimal com vírgula.
- **`Identificação`** é a chave de amostra: 0 nulos, 97 valores únicos, formato `SDN-83-SO-100826-0,5` —
  é o que se casa contra `SampleName` no join com `station`/`SYS_Sample` (seção 6). Repare que o prefixo
  varia (`SDN-`, `SDI-`) **dentro do mesmo arquivo/mesma campanha** — não usar prefixo como sinal de
  projeto, só `Proposta Comercial` mesmo.
- **226 parâmetros distintos** (`Identificação da Análise`) — dimensiona o esforço de acrescentar linhas
  no de-para universal.
- **Datas**: 100% no formato texto `dd/mm/yyyy hh:mm`, nenhuma variação encontrada nas 17.034 linhas.
- **Duplicidade**: zero linhas duplicadas exatas de (`Código da Amostra`, `Identificação da Análise`)
  dentro do arquivo.
- **Matriz**: só dois valores — `Solo` (16.678 linhas) e `Água subterrânea` (356 linhas).
