import glob
import logging
import os
import re
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()

# ==============================================================================
# CONFIGURAÇÃO DE LOGS
# ==============================================================================
logging.basicConfig(
    level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s'
)

# ==============================================================================
# [SEGURANÇA] CONEXÃO COM O BANCO MYSQL VIA VARIÁVEIS DE AMBIENTE (.env)
# ==============================================================================
DB_USER = os.getenv('DB_USER', 'seu_usuario')
DB_PASS = os.getenv('DB_PASS', '')
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '3306')
DB_NAME = os.getenv('DB_NAME', 'if_data')

DB_URL = f'mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}'
engine = create_engine(DB_URL)

# [SEGURANÇA] Caminhos de Origem e Destino via variáveis de ambiente (.env)
PASTA_RAIZ = os.getenv('IFDATA_INPUT_DIR', './data/raw/ifdata')
PASTA_DESTINO_SHAREPOINT = os.getenv('IFDATA_OUTPUT_DIR', './data/processed/ifdata')

# ==============================================================================
# MAPEAMENTO EXPLICÍTO DE PASTAS, TABELAS E QTD DE LINHAS DE CABEÇALHO
# ==============================================================================
LAYOUT_CONFIG = {
    'ativo': {'tabela': 'stg_ifdata_ativo', 'linhas_cabecalho': 2},
    'passivo': {'tabela': 'stg_ifdata_passivo', 'linhas_cabecalho': 3},
    'resumo': {'tabela': 'stg_ifdata_resumo', 'linhas_cabecalho': 1},
    'informações de capital': {
        'tabela': 'stg_ifdata_informacoes_de_capital',
        'linhas_cabecalho': 3,
    },
    'informacoes de capital': {
        'tabela': 'stg_ifdata_informacoes_de_capital',
        'linhas_cabecalho': 3,
    },
    'demonstração de resultado': {
        'tabela': 'stg_ifdata_demonstracao_de_resultado',
        'linhas_cabecalho': 3,
    },
    'demonstracao de resultado': {
        'tabela': 'stg_ifdata_demonstracao_de_resultado',
        'linhas_cabecalho': 3,
    },
    'carteira de crédito ativa pessoa jurídica - por porte do tomador': {
        'tabela': 'stg_ifdata_carteira_porte',
        'linhas_cabecalho': 1,
    },
    'carteira de credito ativa pessoa juridica - por porte do tomador': {
        'tabela': 'stg_ifdata_carteira_porte',
        'linhas_cabecalho': 1,
    },
    'carteira de crédito ativa - por carteiras de instrumentos financeiros': {
        'tabela': 'stg_ifdata_carteira_instrumentos',
        'linhas_cabecalho': 2,
    },
    'carteira de credito ativa - por carteiras de instrumentos financeiros': {
        'tabela': 'stg_ifdata_carteira_instrumentos',
        'linhas_cabecalho': 2,
    },
    'carteira de crédito ativa - por indexador': {
        'tabela': 'stg_ifdata_carteira_indexador',
        'linhas_cabecalho': 1,
    },
    'carteira de credito ativa - por indexador': {
        'tabela': 'stg_ifdata_carteira_indexador',
        'linhas_cabecalho': 1,
    },
    'carteira de crédito ativa - por região geográfica': {
        'tabela': 'stg_ifdata_carteira_regiao',
        'linhas_cabecalho': 1,
    },
    'carteira de credito ativa - por regiao geografica': {
        'tabela': 'stg_ifdata_carteira_regiao',
        'linhas_cabecalho': 1,
    },
    'carteira de crédito ativa - quantidade de clientes e de operações': {
        'tabela': 'stg_ifdata_carteira_clientes_operacoes',
        'linhas_cabecalho': 1,
    },
    'carteira de credito ativa - quantidade de clientes e de operacoes': {
        'tabela': 'stg_ifdata_carteira_clientes_operacoes',
        'linhas_cabecalho': 1,
    },
    (
        'carteira de crédito ativa pessoa física - modalidade e prazo de'
        ' vencimento'
    ): {
        'tabela': 'stg_ifdata_carteira_pf_modalidade_vencimento',
        'linhas_cabecalho': 2,
    },
    (
        'carteira de credito ativa pessoa fisica - modalidade e prazo de'
        ' vencimento'
    ): {
        'tabela': 'stg_ifdata_carteira_pf_modalidade_vencimento',
        'linhas_cabecalho': 2,
    },
    (
        'carteira de crédito ativa pessoa jurídica - modalidade e prazo de'
        ' vencimento'
    ): {
        'tabela': 'stg_ifdata_carteira_pj_modalidade_vencimento',
        'linhas_cabecalho': 2,
    },
    (
        'carteira de credito ativa pessoa juridica - modalidade e prazo de'
        ' vencimento'
    ): {
        'tabela': 'stg_ifdata_carteira_pj_modalidade_vencimento',
        'linhas_cabecalho': 2,
    },
    'carteira de crédito ativa pessoa jurídica - por atividade econômica (cnae)': {
        'tabela': 'stg_ifdata_carteira_cnae',
        'linhas_cabecalho': 2,
    },
    'carteira de credito ativa pessoa juridica - por atividade economica (cnae)': {
        'tabela': 'stg_ifdata_carteira_cnae',
        'linhas_cabecalho': 2,
    },
    'segmentação': {'tabela': 'stg_ifdata_segmentacao', 'linhas_cabecalho': 1},
    'segmentacao': {'tabela': 'stg_ifdata_segmentacao', 'linhas_cabecalho': 1},
}


def extrair_data_base_do_nome(nome_arquivo):
  """Extrai a data-base MM-AAAA ou AAAAMM do nome do arquivo."""
  match = re.search(r'(\d{2})[-_]?(\d{4})', nome_arquivo)
  if match:
    mes, ano = match.groups()
    return f'{ano}-{mes}'

  match_inv = re.search(r'(\d{4})[-_]?(\d{2})', nome_arquivo)
  if match_inv:
    ano, mes = match_inv.groups()
    return f'{ano}-{mes}'

  return None


def ler_e_combinar_cabecalhos(
    caminho_arquivo, qtd_linhas_cabecalho, nome_tabela=None
):
  """Lê a quantidade exata de linhas de cabeçalho configurada (1, 2 ou 3).

  Para 'stg_ifdata_demonstracao_de_resultado', aplica tratamento ffill nas
  linhas superiores e preserva marcadores de conta/linha ex: (a), (a1) para
  evitar colisão de nomes. Para as demais tabelas, mantém o comportamento
  original exato.
  """
  try:
    try:
      df_header = pd.read_csv(
          caminho_arquivo,
          sep=';',
          encoding='utf-8',
          nrows=qtd_linhas_cabecalho,
          header=None,
          dtype=str,
          engine='python',
      )
    except Exception:
      df_header = pd.read_csv(
          caminho_arquivo,
          sep=None,
          encoding='latin1',
          nrows=qtd_linhas_cabecalho,
          header=None,
          dtype=str,
          engine='python',
      )

    novas_colunas = []
    num_colunas = df_header.shape[1]

    # ADAPTAÇÃO DIRECIONADA: Demonstração de Resultado
    if nome_tabela == 'stg_ifdata_demonstracao_de_resultado':
      # Aplica ffill horizontal para preencher células mescladas nas linhas superiores
      df_header_ffill = df_header.ffill(axis=1)

      for col_idx in range(num_colunas):
        partes = []
        for lin_idx in range(qtd_linhas_cabecalho):
          txt_original = str(df_header.iloc[lin_idx, col_idx]).strip()
          txt_ffill = str(df_header_ffill.iloc[lin_idx, col_idx]).strip()

          txt = (
              txt_original
              if txt_original and txt_original.lower() != 'nan'
              else txt_ffill
          )
          txt_clean = (
              txt if ('unnamed' not in txt.lower() and txt.lower() != 'nan') else ''
          )

          if txt_clean and (
              not partes or txt_clean.lower() != partes[-1].lower()
          ):
            partes.append(txt_clean)

        col_comb = '_'.join(partes) if partes else f'coluna_{col_idx}'
        novas_colunas.append(col_comb)

    # COMPORTAMENTO PADRÃO ORIGINAL (Para todas as outras tabelas)
    else:
      niveis_processados = []
      for idx in range(qtd_linhas_cabecalho):
        if idx == 0:
          nivel = (
              df_header.iloc[idx]
              .ffill()
              .fillna('')
              .astype(str)
              .str.strip()
          )
        else:
          nivel = df_header.iloc[idx].fillna('').astype(str).str.strip()

        niveis_processados.append(nivel)

      for col_idx in range(num_colunas):
        partes = []
        for lin_idx in range(qtd_linhas_cabecalho):
          txt = niveis_processados[lin_idx][col_idx]
          txt_clean = txt if 'unnamed' not in txt.lower() else ''

          if txt_clean and (
              not partes or txt_clean.lower() != partes[-1].lower()
          ):
            partes.append(txt_clean)

        col_comb = '_'.join(partes) if partes else f'coluna_{col_idx}'
        novas_colunas.append(col_comb)

    # Leitura do corpo de dados
    try:
      df_dados = pd.read_csv(
          caminho_arquivo,
          sep=';',
          encoding='utf-8',
          skiprows=qtd_linhas_cabecalho,
          header=None,
          dtype=str,
          on_bad_lines='skip',
          engine='python',
      )
    except Exception:
      df_dados = pd.read_csv(
          caminho_arquivo,
          sep=None,
          encoding='latin1',
          skiprows=qtd_linhas_cabecalho,
          header=None,
          dtype=str,
          on_bad_lines='skip',
          engine='python',
      )

    df_dados = df_dados.iloc[:, : len(novas_colunas)]
    df_dados.columns = novas_colunas[: df_dados.shape[1]]

    return df_dados

  except Exception as e:
    logging.error(f'Erro na leitura do cabeçalho de {caminho_arquivo}: {e}')
    return None


def formatar_nomes_colunas(df, nome_tabela=None):
  """Padroniza os nomes para Snake_Case compatível com SQL e IA."""
  colunas_limpas = []
  vistos = {}

  for col in df.columns:
    col_str = str(col).strip()

    # Tratamento customizado exclusivamente para a Demonstração de Resultado
    if nome_tabela == 'stg_ifdata_demonstracao_de_resultado':
      # Extrai marcadores do tipo (a), (a1), (b), etc.
      marcador = re.search(r'\(([a-z0-9]+)\)$', col_str, re.IGNORECASE)
      sufixo_marcador = f'_{marcador.group(1).lower()}' if marcador else ''

      col_clean = (
          col_str.lower()
          .replace('ç', 'c')
          .replace('ã', 'a')
          .replace('á', 'a')
          .replace('â', 'a')
          .replace('é', 'e')
          .replace('ê', 'e')
          .replace('í', 'i')
          .replace('ó', 'o')
          .replace('õ', 'o')
          .replace('ô', 'o')
          .replace('ú', 'u')
          .replace('/', '_')
          .replace('-', '_')
          .replace('.', '')
          .replace('(', '')
          .replace(')', '')
          .replace(' ', '_')
      )
      col_clean = re.sub(r'_+', '_', col_clean).strip('_')

      # Trunca mantendo espaço para garantir a inclusão do marcador da conta
      tamanho_limite = 64 - len(sufixo_marcador)
      base_col = col_clean[:tamanho_limite].strip('_')
      col_final = f'{base_col}{sufixo_marcador}'

      # Desempate caso duas colunas ainda fiquem com o mesmo nome exato
      if col_final in vistos:
        vistos[col_final] += 1
        col_final = f'{col_final[:61]}_{vistos[col_final]}'
      else:
        vistos[col_final] = 0

      colunas_limpas.append(col_final)

    # Tratamento original exato para todas as outras tabelas
    else:
      col_clean = (
          col_str.lower()
          .replace('ç', 'c')
          .replace('ã', 'a')
          .replace('á', 'a')
          .replace('â', 'a')
          .replace('é', 'e')
          .replace('ê', 'e')
          .replace('í', 'i')
          .replace('ó', 'o')
          .replace('õ', 'o')
          .replace('ô', 'o')
          .replace('ú', 'u')
          .replace('/', '_')
          .replace('-', '_')
          .replace('.', '')
          .replace('(', '')
          .replace(')', '')
          .replace(' ', '_')
      )
      col_clean = re.sub(r'_+', '_', col_clean)
      colunas_limpas.append(col_clean[:64].strip('_'))

  df.columns = colunas_limpas
  return df


def sanitizar_valores_e_cnpjs(df):
  """Maneja tratamento de CNPJs (14 dígitos) e converte valores numéricos PT-BR para float."""
  if df is None or df.empty:
    return df

  df = df.loc[:, ~df.columns.duplicated()].copy()

  colunas_preservadas = [
      'instituicao',
      'cnpj',
      'codigo',
      'segmento',
      'tc',
      'td',
      'tcb',
      'sr',
      'arquivo_origem',
      'data_base',
  ]

  if 'cnpj' in df.columns:
    df['cnpj'] = (
        df['cnpj'].astype(str).str.replace(r'\D', '', regex=True).str.zfill(14)
    )

  for col in df.columns:
    if col in colunas_preservadas:
      continue

    serie_col = df[col]
    if isinstance(serie_col, pd.DataFrame):
      serie_col = serie_col.iloc[:, 0]

    s = serie_col.astype(str).str.replace('%', '', regex=False).str.strip()
    s_clean = s.str.replace('.', '', regex=False).str.replace(
        ',', '.', regex=False
    )

    s_numeric = pd.to_numeric(s_clean, errors='coerce')
    if s_numeric.notna().sum() > 0:
      df[col] = s_numeric.fillna(0.0)

  return df


def gerar_tabela_dim_instituicao(dfs_consolidados):
  """Consolida atributos únicos de instituições de todas as tabelas staging e

  gera a dimensão 'dim_instituicao' garantindo CHAVE ÚNICA (sem duplicatas por
  código/trimestre).
  """
  logging.info(
      "\n--- Gerando Tabela Dimensão: 'dim_instituicao' (Deduplicada por Código)"
      ' ---'
  )

  colunas_dim = [
      'codigo',
      'cnpj',
      'instituicao',
      'segmento',
      'tcb',
      'sr',
      'tc',
      'td',
      'data_base',
  ]
  registros_dim = []

  for tabela, lista_dfs in dfs_consolidados.items():
    for df in lista_dfs:
      cols_presentes = [c for c in colunas_dim if c in df.columns]
      if 'instituicao' in cols_presentes or 'codigo' in cols_presentes:
        df_sub = df[cols_presentes].copy()
        registros_dim.append(df_sub)

  if not registros_dim:
    logging.warning(
        '⚠️ Nenhum dado de instituição encontrado para gerar a dimensão.'
    )
    return

  df_dim = pd.concat(registros_dim, ignore_index=True)

  # Se a coluna 'codigo' não existir, assume 'instituicao' como identificador
  if 'codigo' not in df_dim.columns:
    if 'instituicao' in df_dim.columns:
      df_dim['codigo'] = df_dim['instituicao']
    else:
      logging.error(
          "❌ Não foi possível identificar 'codigo' nem 'instituicao' para a"
          ' dimensão.'
      )
      return

  # Garante a existência das colunas essenciais
  for col_essencial in ['cnpj', 'instituicao', 'data_base']:
    if col_essencial not in df_dim.columns:
      df_dim[col_essencial] = None

  # Remove registros com 'codigo' ou 'instituicao' nulos
  df_dim = df_dim.dropna(subset=['codigo'])
  df_dim['codigo'] = df_dim['codigo'].astype(str).str.strip()

  # Ordena pelo trimestre mais recente (data_base) para manter os metadados mais atualizados da instituição
  if 'data_base' in df_dim.columns:
    df_dim = df_dim.sort_values(
        by=['data_base'], ascending=False, na_position='last'
    )

  # DEDUPLICAÇÃO ESTRITA: Garante APENAS 1 LINHA por 'codigo'
  df_dim = df_dim.groupby('codigo', as_index=False).first()

  # Classificação de Conglomerado vs Singular
  def classificar_tipo_instituicao(row):
    inst = str(row.get('instituicao', '')).upper()
    tcb = str(row.get('tcb', '')).upper()
    tc = str(row.get('tc', '')).upper()

    if 'CONGLOMERADO' in inst or 'CONGLOMERADO' in tcb or 'CONGLOMERADO' in tc:
      return 'Conglomerado'
    elif (
        'COOPERATIVA' in inst or 'COOPERATIVA' in tcb or 'SINGULAR' in inst
    ):
      return 'Cooperativa Singular / Independente'
    else:
      return 'Instituição Individual / Singular'

  df_dim['tipo_instituicao'] = df_dim.apply(
      classificar_tipo_instituicao, axis=1
  )

  # Remove a coluna auxiliar 'data_base' da dimensão (para manter a dimensão atemporal)
  if 'data_base' in df_dim.columns:
    df_dim = df_dim.drop(columns=['data_base'])

  # Reordena colunas principais de forma segura
  ordem_desejada = ['codigo', 'cnpj', 'instituicao', 'tipo_instituicao']
  cols_ordenadas = [c for c in ordem_desejada if c in df_dim.columns] + [
      c for c in df_dim.columns if c not in ordem_desejada
  ]

  df_dim = df_dim[cols_ordenadas]

  # Ingestão no MySQL
  try:
    df_dim.to_sql(
        name='dim_instituicao', con=engine, if_exists='replace', index=False
    )
    logging.info(
        "✔ MySQL: 'dim_instituicao' salva com sucesso"
        f' ({len(df_dim)} instituições únicas).'
    )
  except Exception as e:
    logging.error(f"❌ Erro ao salvar 'dim_instituicao' no MySQL: {e}")

  # Exportação para o diretório de saída
  caminho_csv_dim = os.path.join(PASTA_DESTINO_SHAREPOINT, 'dim_instituicao.csv')
  try:
    df_dim.to_csv(caminho_csv_dim, index=False, encoding='utf-8-sig')
    logging.info(
        '📁 Saída CSV: dim_instituicao.csv gerado com sucesso'
        f' ({len(df_dim)} registros únicos).'
    )
  except PermissionError:
    logging.warning(
        "⚠️ Não foi possível salvar 'dim_instituicao.csv'. Verifique se o"
        ' arquivo está aberto.'
    )


def testar_importacao_pastas():
  if not os.path.exists(PASTA_DESTINO_SHAREPOINT):
    os.makedirs(PASTA_DESTINO_SHAREPOINT)

  tabelas_processadas = set()
  dfs_consolidados = {}

  for pasta_alvo, config in LAYOUT_CONFIG.items():
    nome_tabela = config['tabela']
    qtd_linhas_cab = config['linhas_cabecalho']

    caminho_pasta = os.path.join(PASTA_RAIZ, pasta_alvo)
    arquivos_csv = glob.glob(os.path.join(caminho_pasta, '*.csv'))

    if not arquivos_csv:
      continue

    logging.info(
        f"\n--- Processando pasta: '{pasta_alvo}' ({qtd_linhas_cab} linha(s) de"
        f" cabeçalho) -> Tabela SQL: '{nome_tabela}' ---"
    )

    for caminho_csv in arquivos_csv:
      nome_arquivo = os.path.basename(caminho_csv)
      logging.info(f"Lendo e sanitizando: '{nome_arquivo}'")

      # Passa o nome da tabela como parâmetro para ativar a lógica especial apenas na DRE
      df = ler_e_combinar_cabecalhos(
          caminho_csv, qtd_linhas_cab, nome_tabela=nome_tabela
      )
      if df is not None and not df.empty:
        df = formatar_nomes_colunas(df, nome_tabela=nome_tabela)
        df['arquivo_origem'] = nome_arquivo
        df['data_base'] = extrair_data_base_do_nome(nome_arquivo)

        df = sanitizar_valores_e_cnpjs(df)

        if nome_tabela not in dfs_consolidados:
          dfs_consolidados[nome_tabela] = []
        dfs_consolidados[nome_tabela].append(df)

        modo_ingestao = (
            'replace' if nome_tabela not in tabelas_processadas else 'append'
        )

        try:
          df.to_sql(
              name=nome_tabela,
              con=engine,
              if_exists=modo_ingestao,
              index=False,
          )
          tabelas_processadas.add(nome_tabela)
          logging.info(
              f"✔ MySQL: {len(df)} linhas em '{nome_tabela}' ({modo_ingestao})."
          )
        except Exception as e:
          logging.error(f"❌ Erro no MySQL para '{nome_tabela}': {e}")

  # ==============================================================================
  # CRIAÇÃO DA TABELA DIMENSÃO INSTITUIÇÃO
  # ==============================================================================
  gerar_tabela_dim_instituicao(dfs_consolidados)

  # ==============================================================================
  # EXPORTAÇÃO DOS ARQUIVOS LIMPOS (.csv)
  # ==============================================================================
  logging.info(
      '\n--- Exportando planilhas otimizadas (.csv) ---'
  )
  for tabela, lista_dfs in dfs_consolidados.items():
    df_final = pd.concat(lista_dfs, ignore_index=True)

    caminho_csv = os.path.join(PASTA_DESTINO_SHAREPOINT, f'{tabela}.csv')
    try:
      df_final.to_csv(caminho_csv, index=False, encoding='utf-8-sig')
      logging.info(
          f'📁 Saída CSV: {tabela}.csv gerado ({len(df_final)} linhas)'
      )
    except PermissionError:
      logging.warning(
          f"⚠️ Não foi possível salvar '{tabela}.csv'. Verifique se o arquivo"
          ' está aberto.'
      )


if __name__ == '__main__':
  testar_importacao_pastas()
