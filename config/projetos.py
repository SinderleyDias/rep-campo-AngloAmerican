"""
Cadastro dos projetos (campanhas) atendidos por este pipeline.

Adicionar um novo projeto = adicionar uma nova entrada neste dicionário — os 4
notebooks não precisam mudar. A chave do dicionário é o valor que vai no widget
`projeto` do Job e também nomeia a pasta do projeto no data lake
(`/mnt/wst/<chave>/...`).

Segredos (token da API Campo, credenciais do SQL Server, URLs de webhook do
Teams) NÃO ficam aqui — isso é config versionada em git. Eles são resolvidos em
tempo de execução via config/secrets.py (Databricks Secrets / .env). Aqui só
guardamos: nomes de chave de segredo, caminhos, filtros e nomes de arquivo.
"""

PROJETOS = {
    "1233_IC_BA": {
        # Nome de exibição usado nos cartões do Teams
        "nome_exibicao": "AA - Investigação Confirmatória (Barro Alto)",

        # Filtro aplicado sobre a coluna `campanha` retornada pela API Campo Análises
        "campanha_api": "Projeto_1233_IC_BA",
        # Numeros de proposta comercial da VSOL (coluna "Proposta Comercial" pode vir como nome OU numero)
        "propostas_vsol": ["PC1365/2026", "PC1572/2026"],

        # Filtro aplicado na query JDBC contra a tabela `station` (SQL Server)
        "source_project_sql": "AA Barro Alto - Investigacao Confirmatoria",

        # De-para de Sample Name / Parâmetros (notebook 02) -- pasta unica, compartilhada por
        # todos os projetos (deixou de ficar dentro da pasta de cada projeto)
        "sharepoint_depara_folder": "General/06 - Análise de dados/Suporte Digital/Depara",
        "depara_filename": "Depara_1233_IC_BA.xlsx",

        # Pasta onde o Power Automate pousa o Excel bruto da VSOL (notebook 01_extracao_excel).
        # Pasta exclusiva deste projeto -- o Power Automate ja resolve BA x CDM pelo assunto do
        # e-mail (ou por onde o arquivo foi colocado manualmente) antes de salvar aqui, entao esta
        # pasta so recebe arquivo da BA. Ver docs/vsol-integracao.md.
        "sharepoint_vsol_bruto_folder": (
            "General/06 - Análise de dados/Suporte Digital/Barro Alto/"
            "Investigação Confirmatória/EDDs/VSOL/EDDs Brutos Recebidos"
        ),

        # Escopo contratado / planejamento de amostragem (notebook 03)
        "sharepoint_escopo_folder": (
            "General/06 - Análise de dados/Suporte Digital/Barro Alto/"
            "Investigação Confirmatória/Escopo Contrato"
        ),
        # Dois arquivos separados por fonte (Campo API x VSOL), mesma pasta acima
        "escopo_filename_api": "AA_BA_IC_Plano de Amostragem_Campo.xlsx",
        "escopo_filename_vsol": "AA_BA_IC_Plano de Amostragem_VSOL.xlsx",
        "escopo_sheet_names": {
            "escopo": "Escopo",
            "pontos": "Pontos",
        },

        # Entrega final (notebook 04) -- pasta separada por fonte dentro de EDDs/
        "sharepoint_envio_folder_api": (
            "General/06 - Análise de dados/Suporte Digital/Barro Alto/"
            "Investigação Confirmatória/EDDs/Campo"
        ),
        "sharepoint_envio_folder_vsol": (
            "General/06 - Análise de dados/Suporte Digital/Barro Alto/"
            "Investigação Confirmatória/EDDs/VSOL/EDDs Tratados"
        ),

        # QAQC global (notebook 05) -- Excel consolidado de todas as checagens, roda com o dado
        # mais atual das duas fontes (Campo + VSOL) sempre que qualquer uma das duas Jobs terminar.
        "sharepoint_qaqc_folder": (
            "General/06 - Análise de dados/Suporte Digital/Barro Alto/"
            "Investigação Confirmatória/QAQC"
        ),
        # Amostras com duplicidade conhecida na fonte -- excluídas das checagens de Total/Dissolvido
        # e Cromo (ver notebook 05_qaqc.ipynb)
        "qaqc_amostras_excluir": ["1233-AA-BA-05-ASUB-230726", "1233-AA-BA-06-ASUB-230726"],

        "link_base_teams": (
            "https://waterltda.sharepoint.com/:f:/r/sites/1233_BR_SE_AA_PGRH_GAC_BACKGROUND/"
            "Documentos%20Compartilhados/General/06%20-%20An%C3%A1lise%20de%20dados/"
            "Suporte%20Digital/Barro%20Alto/Investiga%C3%A7%C3%A3o%20Confirmat%C3%B3ria/"
            "Edds%20Semanais?d=w15161ccaebb94acf8c679a92a92c38c9&csf=1&web=1&e=hNWl3A"
        ),

        # Chaves de segredo (não os valores!) resolvidas via config/secrets.py
        "teams_webhook_resumo_secret": "teams-webhook-resumo-ba",
        "teams_webhook_tecnico_secret": "teams-webhook-tecnico-ba",
    },

    "1233_IC_CDM": {
        # TODO(Sinderley): preencher com os valores reais do projeto CDM antes
        # de agendar o Job para esta campanha. Os campos abaixo são só os
        # nomes das chaves — nenhum notebook vai rodar corretamente pra CDM
        # enquanto isso não for preenchido.
        "nome_exibicao": "AA - Investigação Confirmatória (CDM)",
        "campanha_api": "Projeto_1233_IC_CDM",
        # Numeros de proposta comercial da VSOL (coluna "Proposta Comercial" pode vir como nome OU numero)
        "propostas_vsol": ["PC1421/2026"],
        # TEMPORARIO: amostras da propriedade CDM que o laboratorio classificou sob
        # a campanha "Projeto_1233_BR_SE_AA" por engano. Ja foi pedida a
        # reclassificacao ao lab -- remover esta chave quando as amostras voltarem
        # como Projeto_1233_IC_CDM. Confirmar o valor EXATO da coluna `campanha` na
        # API antes de rodar (ver df_final.select("campanha").distinct() no nb1).
        "campanhas_api_extra": ["Projeto 1233_BR_SE_AA"],
        "source_project_sql": 'AA Codemin - Investigacao Confirmatoria',
        # De-para unico, compartilhado por todos os projetos (ver nota equivalente na entrada de 1233_IC_BA)
        "sharepoint_depara_folder": "General/06 - Análise de dados/Suporte Digital/Depara",
        "depara_filename": "Depara_1233_IC_BA.xlsx",

        # Pasta onde o Power Automate pousa o Excel bruto da VSOL (notebook 01_extracao_excel).
        # Pasta exclusiva deste projeto -- ver nota equivalente na entrada de 1233_IC_BA.
        "sharepoint_vsol_bruto_folder": (
            "General/06 - Análise de dados/Suporte Digital/CODEMIN/"
            "Investigação Confirmatória/EDDs/VSOL/EDDs Brutos Recebidos"
        ),

        "sharepoint_escopo_folder": None, #("General/06 - Análise de dados/Suporte Digital/Barro Alto/Investigação Confirmatória/Escopo Contrato") ,

        "escopo_filename_api": None,  # TODO
        "escopo_filename_vsol": None,  # TODO
        "escopo_sheet_names": {
            "escopo": "Escopo",  # TODO: confirmar se o nome da aba é o mesmo
            "pontos": "Pontos",
        },

        # Entrega final (notebook 04) -- pasta separada por fonte dentro de EDDs/
        "sharepoint_envio_folder_api": (
            "General/06 - Análise de dados/Suporte Digital/CODEMIN/"
            "Investigação Confirmatória/EDDs/Campo"
        ),
        "sharepoint_envio_folder_vsol": (
            "General/06 - Análise de dados/Suporte Digital/CODEMIN/"
            "Investigação Confirmatória/EDDs/VSOL/EDDs Tratados"
        ),

        # QAQC global (notebook 05) -- ver comentário equivalente na entrada de 1233_IC_BA
        "sharepoint_qaqc_folder": (
            "General/06 - Análise de dados/Suporte Digital/CODEMIN/"
            "Investigação Confirmatória/QAQC"
        ),

        "link_base_teams": 'https://waterltda.sharepoint.com/sites/1233_BR_SE_AA_PGRH_GAC_BACKGROUND/Documentos%20Compartilhados/Forms/AllItems.aspx?id=%2Fsites%2F1233%5FBR%5FSE%5FAA%5FPGRH%5FGAC%5FBACKGROUND%2FDocumentos%20Compartilhados%2FGeneral%2F06%20%2D%20An%C3%A1lise%20de%20dados%2FSuporte%20Digital%2FCODEMIN%2FInvestiga%C3%A7%C3%A3o%20Confirmat%C3%B3ria%2FEdds%20Semanais&viewid=51929565%2D9b45%2D4604%2D8c4a%2D2709e1fed868&d=w72e083cf0abf4e4eb5fcd64877e4033c&csf=1&ovuser=fea66664%2D4a84%2D4539%2D8269%2Dee79f745a3f4%2Csinderley%2Edias%40waterservicestech%2Ecom&TeamsCID=6983c005%2Df47e%2D47e3%2D9cba%2Dacfb6f461ac1&OR=Teams%2DHL&CT=1785848429880&clickparams=eyJBcHBOYW1lIjoiVGVhbXMtRGVza3RvcCIsIkFwcFZlcnNpb24iOiI0OS8yNjA3MDIxNTcxMSIsIkhhc0ZlZGVyYXRlZFVzZXIiOmZhbHNlfQ%3D%3D&CID=95f02da2%2Da081%2Da000%2D372a%2Dc66a954ee782&cidOR=SPO&FolderCTID=0x012000FAC4A9334C5EFD4CB04E39C937A3EDB5',

        "teams_webhook_resumo_secret": "teams-webhook-resumo-cdm",  # TODO: criar o fluxo no Power Automate
        "teams_webhook_tecnico_secret": "teams-webhook-tecnico-cdm",
    },

    "1233_BKG_CDM": {
        # Background CDM: recebe so dados da API Campo (sem VSOL, sem escopo, sem QAQC).
        # Nao agendar os notebooks 01_extracao_excel, 03_validacoes e 05_qaqc pra este projeto.
        "nome_exibicao": "AA - Background (CDM)",
        "campanha_api": "Projeto_1233_BKG_CDM",
        "source_project_sql": "AA Codemin - Background",

        # De-para unico, compartilhado por todos os projetos
        "sharepoint_depara_folder": "General/06 - Análise de dados/Suporte Digital/Depara",
        "depara_filename": "Depara_1233_IC_BA.xlsx",

        # Sem VSOL neste projeto
        "sharepoint_vsol_bruto_folder": None,

        # Sem planilha de escopo (notebook 03 nao roda)
        "sharepoint_escopo_folder": None,
        "escopo_filename_api": None,
        "escopo_filename_vsol": None,
        "escopo_sheet_names": {},

        # Sem VSOL neste projeto (so Campo) -- mesma pasta de sempre, so renomeada a chave pra
        # ficar no mesmo formato dos projetos de IC (ver sharepoint_envio_folder_api/_vsol acima).
        "sharepoint_envio_folder_api": (
            "General/06 - Análise de dados/Suporte Digital/CODEMIN/Background/Edds Semanais"
        ),
        "sharepoint_envio_folder_vsol": None,

        # Sem QAQC (notebook 05 nao roda)
        "sharepoint_qaqc_folder": None,

        "link_base_teams": (
            "https://waterltda.sharepoint.com/sites/1233_BR_SE_AA_PGRH_GAC_BACKGROUND/"
            "Documentos%20Compartilhados/Forms/AllItems.aspx?id=%2Fsites%2F1233%5FBR%5FSE%5FAA%5FPGRH%5FGAC%5FBACKGROUND"
            "%2FDocumentos%20Compartilhados%2FGeneral%2F06%20%2D%20An%C3%A1lise%20de%20dados%2FSuporte%20Digital"
            "%2FCODEMIN%2FBackground%2FEdds%20Semanais&viewid=51929565%2D9b45%2D4604%2D8c4a%2D2709e1fed868"
            "&d=w27f6b4af9c774918a55d1e8910ede5b5&csf=1&CID=69b3b615%2D86dc%2D44d7%2D870b%2D61c306540b17"
            "&FolderCTID=0x012000FAC4A9334C5EFD4CB04E39C937A3EDB5"
        ),

        "teams_webhook_resumo_secret": "teams-webhook-resumo-bkg-cdm",  # TODO: criar o fluxo no Power Automate
        "teams_webhook_tecnico_secret": "teams-webhook-tecnico-bkg-cdm",
    },
}
