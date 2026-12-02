import argparse
import logging
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

logger = logging.getLogger("ifdata_extrator_exato")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    logger.addHandler(handler)

URL_IFDATA = "https://www3.bcb.gov.br/ifdata/"

# [ANONIMIZADO - Caminho corporativo/usuário substituído por diretório relativo genérico]
PASTA_DESTINO = Path(os.getenv("IFDATA_OUTPUT_DIR", "./data/raw/ifdata"))

TIPO_INSTITUICAO_PADRAO = "Conglomerados Prudenciais e Instituições Independentes"

TODOS_RELATORIOS = [
    "Resumo",
    "Ativo",
    "Passivo",
    "Demonstração de Resultado",
    "Informações de Capital",
    "Carteira de crédito ativa Pessoa Física - modalidade e prazo de vencimento",
    "Carteira de crédito ativa Pessoa Jurídica - modalidade e prazo de vencimento",
    "Carteira de crédito ativa Pessoa Jurídica - por atividade econômica (CNAE)",
    "Carteira de crédito ativa Pessoa Jurídica - por porte do tomador",
    "Carteira de crédito ativa - quantidade de clientes e de operações",
    "Carteira de crédito ativa - por carteiras de instrumentos financeiros",
    "Carteira de crédito ativa - por indexador",
    "Carteira de crédito ativa - por região geográfica",
    "Segmentação",
]


def sanitizar_nome_pasta_exato(nome_relatorio: str) -> str:
    """Mantém o nome exato do relatório, removendo apenas caracteres inválidos no Windows."""
    limpo = re.sub(r'[\\/:*?"<>|]', "-", nome_relatorio.strip())
    return re.sub(r"\s+", " ", limpo)


def formatar_nome_arquivo_mm_aaaa(data_base: str) -> str:
    """Converte '06/2026' -> '06-2026.csv'."""
    limpo = data_base.strip()
    m = re.match(r"^(\d{1,2})[/-](\d{4})$", limpo)
    if m:
        mes, ano = m.groups()
        return f"{mes.zfill(2)}-{ano}.csv"
    m_inv = re.match(r"^(\d{4})[/-](\d{1,2})$", limpo)
    if m_inv:
        ano, mes = m_inv.groups()
        return f"{mes.zfill(2)}-{ano}.csv"
    sanitizado = re.sub(r"[^0-9A-Za-z_-]", "-", limpo)
    return f"{sanitizado}.csv"


def _selecionar_item_dropdown(
    driver,
    wait: WebDriverWait,
    id_botao: str,
    seletor_itens: str,
    texto_alvo: str,
) -> None:
    botao = wait.until(EC.element_to_be_clickable((By.ID, id_botao)))
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", botao)
    botao.click()
    time.sleep(0.7)

    itens = wait.until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, seletor_itens)))
    alvo_cmp = re.sub(r"\s+", " ", texto_alvo.strip()).lower()

    for item in itens:
        txt = (item.text or "").strip()
        txt_cmp = re.sub(r"\s+", " ", txt).lower()
        if txt and txt_cmp == alvo_cmp:
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", item)
            time.sleep(0.2)
            item.click()
            time.sleep(0.8)
            return

    opcoes = [i.text.strip() for i in itens if (i.text or "").strip()]
    raise ValueError(f"Opção '{texto_alvo}' não encontrada em {seletor_itens}. Disponíveis: {opcoes}")


def _aguardar_download_csv(pasta_temp: Path, timeout_seg: int = 90) -> Path:
    limite = time.time() + timeout_seg
    while time.time() < limite:
        parciais = list(pasta_temp.glob("*.crdownload")) + list(pasta_temp.glob("*.tmp"))
        csvs = list(pasta_temp.glob("*.csv"))
        if csvs and not parciais:
            arq = max(csvs, key=lambda p: p.stat().st_mtime)
            if arq.stat().st_size > 0:
                return arq
        time.sleep(0.5)
    raise TimeoutError("Tempo esgotado aguardando o arquivo .csv concluir o download.")


def baixar_arquivo_ifdata(
    data_base: str,
    tipo_relatorio: str,
    tipo_instituicao: str = TIPO_INSTITUICAO_PADRAO,
    pasta_raiz: Path = PASTA_DESTINO,
    headless: bool = False,
    espera_grade_seg: float = 5.0,
    max_tentativas: int = 3,
    sobrescrever: bool = True,
) -> Path:
    nome_pasta = sanitizar_nome_pasta_exato(tipo_relatorio)
    subpasta = pasta_raiz / nome_pasta
    subpasta.mkdir(parents=True, exist_ok=True)
    destino_final = subpasta / formatar_nome_arquivo_mm_aaaa(data_base)

    if destino_final.exists() and not sobrescrever:
        logger.info("⏭ Já existe (ignorado): %s", destino_final)
        return destino_final

    ultimo_erro: Exception | None = None
    for tentativa in range(1, max_tentativas + 1):
        pasta_temp = Path(tempfile.mkdtemp(prefix="ifdata_edge_"))
        options = webdriver.EdgeOptions()
        if headless:
            options.add_argument("--headless=new")
        options.add_experimental_option(
            "prefs",
            {
                "download.default_directory": str(pasta_temp),
                "download.prompt_for_download": False,
                "safebrowsing.enabled": True,
            },
        )

        driver = webdriver.Edge(options=options)
        try:
            logger.info(
                "[%s | %s] Tentativa %d/%d",
                data_base,
                tipo_relatorio,
                tentativa,
                max_tentativas,
            )
            wait = WebDriverWait(driver, 35)
            driver.get(URL_IFDATA)
            wait.until(EC.element_to_be_clickable((By.ID, "btnDataBase")))
            time.sleep(1.0)

            _selecionar_item_dropdown(driver, wait, "btnDataBase", "#ulDataBase li", data_base)
            _selecionar_item_dropdown(driver, wait, "btnTipoInst", "#ulTipoInst li", tipo_instituicao)
            _selecionar_item_dropdown(driver, wait, "btnRelatorio", "#ulRelatorio li", tipo_relatorio)

            time.sleep(espera_grade_seg)

            a_csv = wait.until(EC.presence_of_element_located((By.ID, "aExportCsv")))
            if a_csv.is_displayed():
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", a_csv)
                a_csv.click()
            else:
                driver.execute_script(
                    "if (typeof downloadCsv === 'function') { downloadCsv(); } else { arguments[0].click(); }",
                    a_csv,
                )

            baixado = _aguardar_download_csv(pasta_temp, timeout_seg=90)
            shutil.move(str(baixado), str(destino_final))
            logger.info("✔ Salvo em: %s", destino_final)
            return destino_final

        except Exception as exc:
            ultimo_erro = exc
            logger.warning("Falha na tentativa %d/%d (%s): %s", tentativa, max_tentativas, tipo_relatorio, exc)
            if tentativa < max_tentativas:
                time.sleep(2.5 * tentativa)
        finally:
            driver.quit()
            shutil.rmtree(pasta_temp, ignore_errors=True)

    raise RuntimeError(f"Falha ao baixar '{tipo_relatorio}' ({data_base}).") from ultimo_erro


def baixar_todos_arquivos_ifdata(
    datas_base: list[str],
    relatorios: list[str] = TODOS_RELATORIOS,
    tipo_instituicao: str = TIPO_INSTITUICAO_PADRAO,
    pasta_raiz: Path = PASTA_DESTINO,
    headless: bool = False,
    espera_grade_seg: float = 5.0,
    pausa_entre_arquivos: float = 2.0,
    sobrescrever: bool = True,
) -> dict[str, list]:
    resumo = {"sucesso": [], "falha": []}

    for db in datas_base:
        for rel in relatorios:
            try:
                caminho = baixar_arquivo_ifdata(
                    data_base=db,
                    tipo_relatorio=rel,
                    tipo_instituicao=tipo_instituicao,
                    pasta_raiz=pasta_raiz,
                    headless=headless,
                    espera_grade_seg=espera_grade_seg,
                    sobrescrever=sobrescrever,
                )
                resumo["sucesso"].append(str(caminho))
            except Exception as exc:
                logger.error("Erro definitivo em '%s' (%s): %s", rel, db, exc)
                resumo["falha"].append({"data_base": db, "relatorio": rel, "erro": str(exc)})
            time.sleep(pausa_entre_arquivos)

    return resumo


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extrator automatizado de relatórios do IF.data (BCB).")
    parser.add_argument(
        "--datas-base",
        nargs="+",
        default=["06/2026", "03/2026", "12/2025", "09/2025", "06/2025", "03/2025"],
        help="Lista de datas-base no formato MM/AAAA (ex: 06/2026 03/2026).",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Executa o Microsoft Edge em modo headless.",
    )
    parser.add_argument(
        "--no-overwrite",
        action="store_true",
        help="Não baixa novamente arquivos já existentes na pasta de destino.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    resultado = baixar_todos_arquivos_ifdata(
        datas_base=args.datas_base,
        relatorios=TODOS_RELATORIOS,
        tipo_instituicao=TIPO_INSTITUICAO_PADRAO,
        pasta_raiz=PASTA_DESTINO,
        headless=args.headless,
        espera_grade_seg=5.0,
        pausa_entre_arquivos=2.0,
        sobrescrever=not args.no_overwrite,
    )

    print(f"Total baixados com sucesso: {len(resultado['sucesso'])}")
    print(f"Total com falha: {len(resultado['falha'])}")
    if resultado["falha"]:
        for f in resultado["falha"]:
            print(" - Falha:", f)
