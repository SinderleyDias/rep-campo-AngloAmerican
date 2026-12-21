# Guia: adicionar uma nova tabela catalogada para o Power BI (Hive metastore)

Este guia é o passo a passo pra quando você quiser **adicionar uma nova análise/tabela** pra
alimentar o Power BI, seguindo o mesmo padrão já usado pelas tabelas `validado`,
`resumo_amostra`, `metodo` e `holding` (ver `docs/vsol-integracao.md`, seção 8.1, pra contexto
completo de como e por que isso foi implementado).

## 1. O que é esse padrão, resumido

Cada execução da Job grava a Silver numa pasta com nome que muda a cada rodada
(`SILVER/<algo>/<output_filename>/`) — ótimo pro histórico, mas ruim pro Power BI, porque o
caminho nunca é o mesmo duas vezes. Pra resolver isso, além da pasta por execução (que continua
existindo, sem mudar nada), o notebook também mantém uma **tabela única, com nome fixo,
registrada no Hive metastore** — e essa tabela vai sendo **atualizada por MERGE (upsert)** a
cada execução, nunca sobrescrita do zero. O Power BI aponta sempre pro mesmo nome e sempre pega
o dado mais atual.

Essa lógica já está pronta numa função reaproveitável: `merge_tabela_catalogo`, na célula
`03_validacoes.ipynb` logo após a gravação da Silver (identificada no notebook pelo comentário
"Merge Silver - Tabela catalogo (Power BI)").

## 2. A função que você vai chamar

```python
def merge_tabela_catalogo(df: DataFrame, nome_tabela: str, colunas_chave: list, etapa: str):
    ...
```

| Parâmetro | O que é |
|---|---|
| `df` | O DataFrame Spark com os dados que você quer disponibilizar no Power BI. |
| `nome_tabela` | Nome da tabela no Hive metastore — **sem** prefixo `api_`, `vsol_` etc. (ver seção 4). Vira o nome que aparece no Power Query (`Item=`). |
| `colunas_chave` | Lista de colunas que identificam uma linha de forma única (chave do MERGE). Ex.: `["sample_id", "chemical_name"]`. |
| `etapa` | Texto livre, só pro log de execução (`execucao_steps`) — aparece no sumário de execução/notificação. |

Internamente ela:
1. Sanitiza os nomes de coluna (mesma convenção já usada no resto do notebook).
2. Adiciona a coluna `Laboratorio` (`"Campo"` ou `"VSOL"`, conforme o widget `fonte`) e inclui
   ela na chave do MERGE — assim uma amostra da Campo nunca colide com uma da VSOL que tenha,
   por acaso, o mesmo código.
3. Se a tabela já existe: faz `MERGE` (upsert) — atualiza quem já existe, insere quem é novo.
4. Se não existe: cria na primeira vez (`saveAsTable`).
5. Registra o catálogo (`CREATE TABLE ... USING DELTA LOCATION ...`) se ainda não estiver
   registrado.
6. Se o `df` vier vazio, não faz nada (só loga um aviso) — não apaga nem sobrescreve a tabela
   existente.

## 3. Passo a passo pra adicionar uma tabela nova

1. **Monte o seu DataFrame** com o resultado da sua análise (ex.: `df_minha_analise`), já com
   as colunas que você quer expor — só com o que interessa pro Power BI, sem colunas técnicas
   de sanitização.
2. **Decida a chave do MERGE**: qual combinação de colunas identifica uma linha de forma única?
   (Ex.: `sample_id + chemical_name`, ou `Station + Matriz + Amostra`.) Pense em "se eu rodar a
   Job de novo, o que faz uma linha ser 'a mesma de antes' pra ser atualizada, e não duplicada?"
3. **Escolha o nome da tabela** (ver regras na seção 4).
4. **Chame a função**, na mesma célula onde as outras chamadas já estão (`46b2c8be`), logo
   depois da gravação da Silver dessa análise:

   ```python
   merge_tabela_catalogo(
       df_minha_analise, "nome_da_tabela", ["coluna_chave_1", "coluna_chave_2"],
       "Merge Silver - Tabela catalogo (Power BI) - Minha Analise"
   )
   ```

5. **Rode a Job** (ou repare a partir do `03_validacoes`).
6. **Confirme que a tabela foi criada**, no Databricks:
   ```sql
   SHOW TABLES IN hive_metastore.`<projeto>`
   ```
   (o nome do projeto vem em minúsculo — o Hive metastore sempre minúscula nome de schema,
   ex.: `1233_IC_BA` vira `1233_ic_ba`).
7. **Monte a query no Power BI** (Power Query / M), trocando só o `Item=` pro nome novo:
   ```text
   let
       Fonte = Databricks.Catalogs("<Server Hostname>", "<HTTP Path>", [Catalog="hive_metastore", Database="<projeto_minusculo>", EnableAutomaticProxyDiscovery=null]),
       Dados = Fonte{[Schema="<projeto_minusculo>",Item="nome_da_tabela"]}[Data]
   in
       Dados
   ```
   Host, HTTP Path e autenticação (Token de Acesso Pessoal) são os mesmos já usados nas outras
   queries — não precisa reconfigurar nada disso.
8. Se a tabela não aparecer na lista do Power BI mesmo já existindo no Databricks, é cache do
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
- Se a nova tabela **não** tiver distinção Campo/VSOL (por exemplo, uma análise que só existe
  pra um dos dois), a coluna `Laboratorio` ainda vai ser adicionada do mesmo jeito (faz parte da
  função) — só vai sempre ter um valor só. Não atrapalha, só filtre ou ignore essa coluna no
  Power BI se não fizer sentido pro seu caso.

## 5. Coisas pra não esquecer

- **MERGE não remove linhas**: se uma condição que gerava uma linha antes deixa de ocorrer
  numa execução futura (ex.: um dado que estava "fora do escopo" e depois foi corrigido), a
  linha antiga **não desaparece sozinha** da tabela catalogada — ela só é sobrescrita se a
  mesma chave aparecer de novo. Se isso for um problema pro seu caso de uso, pense numa
  estratégia de limpeza (fora do escopo deste guia — fale com quem já mexeu nisso antes de
  implementar).
- **Projetos sem VSOL** (ex.: `1233_BKG_CDM`) usam `Laboratorio = "Campo"` sempre, já que o
  valor vem do widget `fonte` do Job, não da análise em si.
- Dê um nome de `etapa` descritivo — ele aparece no sumário de execução (`execucao_steps`) que
  alimenta as notificações (e-mail/Teams), então ajuda a identificar rapidamente o que rodou.
- Depois de adicionar, **documente a nova tabela** na tabela de referência da seção 8.1 de
  `docs/vsol-integracao.md` (nome, chave do MERGE, de onde vem o dado) — mantém esse histórico
  centralizado num lugar só.
