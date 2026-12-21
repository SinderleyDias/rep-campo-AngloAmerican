# Guia: adicionar uma nova tabela catalogada para o Power BI (Hive metastore)

Este guia é o passo a passo pra quando você quiser **adicionar uma nova análise/tabela** pra
alimentar o Power BI, seguindo o mesmo padrão já usado por todas as tabelas catalogadas hoje
(`validado`, `metodo`, `holding`, `amostra_nao_cadastrada`, `parametro_fora_escopo`,
`parametro_sem_mapeamento`, `qaqc_surrogate`, `qaqc_totais_dissolvidos`, `qaqc_dbo_dqo`,
`qaqc_cromo` — ver `docs/vsol-integracao.md`, seção 8.1, pra contexto completo de como e por que
isso foi implementado).

> **Atualizado em 2026-12-21.** Até então o padrão era `merge_tabela_catalogo` (MERGE por chave).
> Essa função foi removida dos dois notebooks — nenhuma tabela catalogada usa mais MERGE. O
> padrão único hoje é `substituir_tabela_catalogo_por_arquivo` (seção 2), porque MERGE nunca
> remove linha (seção 5) e o uso real dessas tabelas é justamente servir de "validado ao vivo" do
> arquivo que acabou de ser processado — se algo some ao corrigir e reprocessar, isso precisa
> desaparecer do Power BI também.

## 1. O que é esse padrão, resumido

Cada execução da Job grava a Silver numa pasta com nome que muda a cada rodada
(`SILVER/<algo>/<output_filename>/`) — ótimo pro histórico, mas ruim pro Power BI, porque o
caminho nunca é o mesmo duas vezes. Pra resolver isso, além da pasta por execução (que continua
existindo, sem mudar nada), o notebook também mantém uma **tabela única, com nome fixo,
registrada no Hive metastore**. O Power BI aponta sempre pro mesmo nome e sempre pega o dado
mais atual daquele arquivo.

Em vez de MERGE por chave, a tabela é mantida por **substituição por arquivo**: a cada execução,
apaga-se da tabela toda linha que pertencia ao mesmo `data_source` (+ `Laboratorio`) que está
sendo processado agora, e insere-se o resultado atual no lugar. Isso cobre tanto o caso "linha
nova" quanto o caso "linha que sumiu porque o problema foi corrigido" — os dois efeitos que uma
tabela de validação/QAQC precisa ter.

Essa lógica está pronta numa função reaproveitável: `substituir_tabela_catalogo_por_arquivo`, na
célula de cada notebook logo após a gravação da Silver (identificada pelo comentário "Substitui
Silver - Tabela catalogo (Power BI)").

## 2. A função que você vai chamar

```python
def substituir_tabela_catalogo_por_arquivo(df: DataFrame, nome_tabela: str, combinacoes_para_substituir: list, etapa: str):
    ...
```

| Parâmetro | O que é |
|---|---|
| `df` | O DataFrame Spark com os dados que você quer disponibilizar no Power BI. **Precisa já conter** as colunas `data_source` e `Laboratorio` — a função não adiciona nenhuma das duas sozinha. |
| `nome_tabela` | Nome da tabela no Hive metastore — **sem** prefixo `api_`, `vsol_` etc. (ver seção 4). Vira o nome que aparece no Power Query (`Item=`). |
| `combinacoes_para_substituir` | Lista de tuplas `(data_source, Laboratorio)` — tudo o que vai ser **apagado** da tabela antes de inserir o `df` atual. Normalmente é só o arquivo desta execução (ver seção 3), mas pode ter mais de um par (caso de `05_qaqc.ipynb`, que processa Campo e VSOL juntos numa mesma rodada). |
| `etapa` | Texto livre, só pro log de execução (`execucao_steps`) — aparece no sumário de execução/notificação. |

Internamente ela:

1. Sanitiza os nomes de coluna (mesma convenção já usada no resto do notebook) e remove
   duplicatas (`dropDuplicates()`), pra não duplicar linha quando o mesmo problema aparece em
   mais de uma linha bruta do resultado.
2. Se a tabela já existe: para cada par em `combinacoes_para_substituir`, apaga (`DeltaTable
   .delete(...)`) toda linha com aquele `data_source` + `Laboratorio`; depois insere
   (`append`) o `df` atual (se não vier vazio).
3. Se não existe: cria na primeira vez (`saveAsTable`, `mode("overwrite")`).
4. Registra o catálogo (`CREATE TABLE ... USING DELTA LOCATION ...`) se ainda não estiver
   registrado.
5. Se o `df` vier vazio mas a tabela ainda não existe, não cria nada (só loga um aviso).

## 3. Passo a passo pra adicionar uma tabela nova

1. **Monte o seu DataFrame** com o resultado da sua análise (ex.: `df_minha_analise`), já com
   as colunas que você quer expor — só com o que interessa pro Power BI, sem colunas técnicas
   de sanitização.
2. **Garanta as colunas `data_source` e `Laboratorio`** no seu DataFrame antes de chamar a
   função — ex.: `df_minha_analise.withColumn("Laboratorio", F.lit(laboratorio_atual))`, usando
   a mesma variável de `Laboratorio` já calculada no notebook (`laboratorio_atual` em
   `03_validacoes.ipynb`; a coluna `Laboratorio` já vem por linha em `df_api`, derivada de
   `fonte_qaqc`, em `05_qaqc.ipynb` — nunca derive de um widget quando o DataFrame já une
   Campo+VSOL, senão todo mundo vira só uma fonte).
3. **Escolha o nome da tabela** (ver regras na seção 4).
4. **Monte `combinacoes_para_substituir`** a partir do dado **completo** da execução, não do
   DataFrame já filtrado pelos casos com problema — assim, mesmo numa rodada com zero problemas,
   o apagar ainda roda e limpa a tabela antiga. Em `03_validacoes.ipynb` isso é só
   `[(nome_excel_exportado, laboratorio_atual)]`; em `05_qaqc.ipynb`, que pode ter os dois
   laboratórios na mesma rodada, é a lista de pares distintos de `data_source`/`Laboratorio`
   vistos em `df_api`.
5. **Chame a função**, na mesma célula onde as outras chamadas já estão, logo depois da
   gravação da Silver dessa análise:

   ```python
   substituir_tabela_catalogo_por_arquivo(
       df_minha_analise, "nome_da_tabela", combinacoes_para_substituir,
       "Substitui Silver - Tabela catalogo (Power BI) - Minha Analise"
   )
   ```

6. **Rode a Job** (ou repare a partir do `03_validacoes`/`05_qaqc`).
7. **Confirme que a tabela foi criada**, no Databricks:

   ```sql
   SHOW TABLES IN hive_metastore.`<projeto>`
   ```

   (o nome do projeto vem em minúsculo — o Hive metastore sempre minúscula nome de schema,
   ex.: `1233_IC_BA` vira `1233_ic_ba`).
8. **Monte a query no Power BI** (Power Query / M), trocando só o `Item=` pro nome novo:

   ```text
   let
       Fonte = Databricks.Catalogs("<Server Hostname>", "<HTTP Path>", [Catalog="hive_metastore", Database="<projeto_minusculo>", EnableAutomaticProxyDiscovery=null]),
       Dados = Fonte{[Schema="<projeto_minusculo>",Item="nome_da_tabela"]}[Data]
   in
       Dados
   ```

   Host, HTTP Path e autenticação (Token de Acesso Pessoal) são os mesmos já usados nas outras
   queries — não precisa reconfigurar nada disso.
9. Se a tabela não aparecer na lista do Power BI mesmo já existindo no Databricks, é cache do
   Power Query — feche o Power BI Desktop por completo (verifique no Gerenciador de Tarefas que
   não ficou nenhum processo tipo `PBIDesktop.exe` ou `Microsoft.Mashup.Container...` rodando)
   e abra de novo.

## 4. Regras pro nome da tabela (`nome_tabela`)

- **Sem prefixo** `api_`, `vsol_`, `campo_` etc. — o dado dessa tabela pode vir de qualquer
  fonte (ou de nenhuma fonte específica, se for uma análise nova que não depende de
  Campo/VSOL); o nome deve descrever o **conteúdo**, não a origem.
- Use `snake_case`, minúsculo, sem espaço (ex.: `qaqc_resumo`, não `QAQC Resumo`).
- **Confira que o nome não colide** com uma pasta por execução já existente em
  `SILVER/<nome>/<output_filename>/`. Se colidir, isso é resolvido automaticamente: a tabela
  catalogada grava fisicamente em `SILVER/power_bi/<nome_tabela>/`, uma subpasta separada — não
  precisa fazer nada extra, só saber que é por isso que existe essa subpasta `power_bi/`.
- A coluna `Laboratorio` **não** é adicionada automaticamente pela função — é responsabilidade
  de quem monta o `df` (ver seção 3, passo 2). Se a nova tabela não tiver distinção Campo/VSOL
  (por exemplo, uma análise que só existe pra um dos dois), adicione a coluna do mesmo jeito,
  só que sempre com o mesmo valor — não atrapalha, só filtre ou ignore essa coluna no Power BI
  se não fizer sentido pro seu caso.

## 5. Coisas pra não esquecer

- **O apagar é sempre por `data_source` + `Laboratorio`**, nunca por chave de linha — não existe
  mais "chave do MERGE" pra decidir. Isso cobre tanto o caso de uma linha nova aparecer quanto o
  de uma linha antiga sumir (porque o problema foi corrigido e o mesmo EDD foi reprocessado):
  nos dois casos, a tabela acaba só com o que é válido pro arquivo mais recente. Reprocessar um
  EDD **diferente** nunca mexe nas linhas de outros arquivos — o delete é sempre restrito aos
  pares de `combinacoes_para_substituir` da execução atual.
- **Monte `combinacoes_para_substituir` a partir do dado completo da execução**, não do `df`
  já filtrado pelos casos com problema (ver seção 3, passo 4) — senão uma rodada com zero
  problemas não teria como saber que precisa apagar a linha antiga.
- **Projetos sem VSOL** (ex.: `1233_BKG_CDM`) usam `Laboratorio = "Campo"` sempre, já que o
  valor vem do widget `fonte` do Job, não da análise em si.
- Dê um nome de `etapa` descritivo — ele aparece no sumário de execução (`execucao_steps`) que
  alimenta as notificações (e-mail/Teams), então ajuda a identificar rapidamente o que rodou.
- Depois de adicionar, **documente a nova tabela** na tabela de referência da seção 8.1 de
  `docs/vsol-integracao.md` (nome, colunas, de onde vem o dado) — mantém esse histórico
  centralizado num lugar só.
