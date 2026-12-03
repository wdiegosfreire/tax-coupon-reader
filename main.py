import sys
from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException, TimeoutException, WebDriverException
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.common.by import By
from time import sleep
from datetime import datetime
from pathlib import Path

import json
import unicodedata

from src.validators.DataValidator import DataValidator
from src.utils.InputUtils import InputUtils
from src.utils.PageCaptureUtils import PageCaptureUtils
from src.parsers.NfceHtmlParser import NfceHtmlParser

dataValidator = DataValidator()
inputUtils = InputUtils()
pageCaptureUtils = PageCaptureUtils()
parser = NfceHtmlParser()

QRCODE_LENGTH = 44
CAPTCHA_LENGTH = 4
MAX_CAPTCHA_ATTEMPTS = 5
PAGE_LOAD_TIMEOUT = 120  # segundos de espera pela resposta do site apos clicar em "Consulta Completa"
RESULT_TABS_TIMEOUT = 30  # segundos de espera pelas abas da pagina de resultado

def isValidQrCode(text: str) -> bool:
    return text == "exit" or (len(text) == QRCODE_LENGTH and text.isascii() and text.isdigit())

def isValidCaptcha(text: str) -> bool:
    return len(text) == CAPTCHA_LENGTH

def normalizeText(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()

def getSiteMessage(driver) -> str:
    # Mensagens de validacao exibidas pelo site acima do formulario (ex.: "Chave de Acesso inexistente").
    elements = driver.find_elements(By.CSS_SELECTOR, "div.mensagensValidacao")
    return " ".join(e.text.strip() for e in elements if e.text.strip())

def isAccessKeyError(siteMessage: str) -> bool:
    return "chave de acesso" in normalizeText(siteMessage)

#------------------------------------------------------------------------------
# Global Methods
#------------------------------------------------------------------------------
def printRed(text):
    print(f"\033[31m{text}\033[0m")

def printGreen(text):
    print(f"\033[32m{text}\033[0m")

def printYellow(text):
    print(f"\033[33m{text}\033[0m")

def getStandarizedCompanyName(fileName: str, taxIdNumber: str) -> str:
    mapa = readCompanies()

    for chave, retorno in mapa.items():
        if chave in taxIdNumber:
            printGreen(f"\nA empresa '{fileName}' foi padronizada para '{retorno}'.")
            return retorno

    printRed(f"\nA empresa '{fileName}' nao possui padronizacao definida. Utilizando o nome original.")

    with open("companies.txt", "a", encoding="utf-8") as f:
        f.write(f"\n{taxIdNumber};{fileName} (nao padronizado)")

    return fileName

def readCompanies() -> dict:
    mapa = {}

    with open("companies.txt", "r", encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if not linha or ";" not in linha:
                continue

            chave, valor = linha.split(";", 1)
            mapa[chave.strip()] = valor.strip()

    return mapa


#------------------------------------------------------------------------------
# webdriver configuration
#------------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

BROWSERS = {
    "1": {
        "name": "Microsoft Edge",
        "driverFile": "msedgedriver.exe",
        "driverUrl": "https://developer.microsoft.com/en-us/microsoft-edge/tools/webdriver/",
    },
    "2": {
        "name": "Mozilla Firefox",
        "driverFile": "geckodriver.exe",
        "driverUrl": "https://github.com/mozilla/geckodriver/releases",
    },
}

def chooseBrowser() -> str:
    print("\nSelecione o navegador que sera utilizado:")
    for key, browser in BROWSERS.items():
        print(f"{key} - {browser['name']}")

    while True:
        option = input("").strip()
        if option in BROWSERS:
            return option
        printRed("Opcao invalida. Informe o numero de um dos navegadores listados:")

def createDriver(option: str):
    # Usa o driver da pasta "driver" quando existir; caso contrario, o Selenium Manager
    # localiza ou baixa automaticamente o driver compativel com o navegador instalado.
    driverPath = BASE_DIR / "driver" / BROWSERS[option]["driverFile"]
    executablePath = str(driverPath) if driverPath.exists() else None

    if option == "1":
        return webdriver.Edge(service=EdgeService(executable_path=executablePath), options=EdgeOptions())

    return webdriver.Firefox(service=FirefoxService(executable_path=executablePath), options=FirefoxOptions())

browserOption = chooseBrowser()
browser = BROWSERS[browserOption]

try:
    driver = createDriver(browserOption)
except Exception as e:
    print("")
    printRed(f"Não foi possivel iniciar o WebDriver do {browser['name']}.")
    print(f"Detalhes: {e}")
    print("Possivelmente o navegador nao esta instalado ou a versao do WebDriver não e compativel com a versão atual do navegador.")
    print(f"Acesse o site {browser['driverUrl']} para baixar a versao correta do WebDriver.")
    print(f"Apos baixar, coloque o arquivo {browser['driverFile']} na pasta driver deste projeto.")
    sys.exit(0)


#------------------------------------------------------------------------------
# Json Builder
#------------------------------------------------------------------------------

pendingMessage = None  # erro da consulta anterior, exibido junto com o pedido da proxima chave

while True:

    # qrcode = "23250933200056034710651410001085051507317009"
    print("\n\n\n\n\n\n\n\n\n\n")
    print("\nOla!")
    if pendingMessage:
        printRed(pendingMessage)
        pendingMessage = None
    print("Informe o QRCODE da NFC-e para iniciar o processamento ou 'exit' para finalizar o programa.")
    print(f"OBS.: O processamento sera feito pelo navegador {browser['name']}.")
    print("Pressione ENTER para continuar...")
    qrcode = inputUtils.readUntilValid(isValidQrCode, QRCODE_LENGTH)

    if qrcode == "exit":
        print("Encerrando o programa...")
        break  # Sai do loop e finaliza o script2

    driver.get('http://nfce.sefaz.ce.gov.br/pages/consultaNota.jsf')

    sleep(1)

    accessKey = driver.find_element(By.ID, "acompanhamentoForm:chaveAcesso")
    accessKey.send_keys(qrcode)

    tentativas = 0
    invalidAccessKey = False
    siteMessage = ""

    while True:
        try:
            accessCode = driver.find_element(By.ID, "acompanhamentoForm:codigoAcesso")
            accessCode.clear()

            # O campo do CAPTCHA continua na pagina: a tentativa anterior foi recusada.
            # Verificado aqui (e nao logo apos o clique) para que a ultima tentativa tambem seja avaliada.
            if tentativas >= MAX_CAPTCHA_ATTEMPTS:
                printRed("\nNumero maximo de tentativas de CAPTCHA atingido. Encerrando o programa.")
                sys.exit()

            if tentativas == 0:
                print("\nInforme o codigo CAPTCHA:")
            else:
                print("\nCodigo CAPTCHA incorreto. Tente novamente:")
                if siteMessage:
                    printYellow(f"Mensagem do site: {siteMessage}")

            accessCode.send_keys(inputUtils.readUntilValid(isValidCaptcha, CAPTCHA_LENGTH))

            consultaCompletaBtn = driver.find_element(By.NAME, "acompanhamentoForm:j_idt54")
            consultaCompletaBtn.click()

            tentativas += 1

            # O formulario faz um POST comum: a pagina sempre e recarregada (CAPTCHA certo ou errado).
            # Espera o campo antigo sair da pagina em vez de um tempo fixo, pois o site pode demorar.
            print("Aguardando a resposta do site...")
            try:
                WebDriverWait(driver, PAGE_LOAD_TIMEOUT).until(EC.staleness_of(accessCode))
                WebDriverWait(driver, PAGE_LOAD_TIMEOUT).until(
                    lambda d: d.execute_script("return document.readyState") == "complete")
            except TimeoutException:
                printRed(f"\nO site nao respondeu em {PAGE_LOAD_TIMEOUT} segundos. Encerrando o programa.")
                sys.exit()

            siteMessage = getSiteMessage(driver)
            if isAccessKeyError(siteMessage):
                invalidAccessKey = True
                break
        except NoSuchElementException:
            break

    if invalidAccessKey:
        pendingMessage = f"\nChave de acesso {qrcode} nao aceita pelo site: {siteMessage}\nInforme novamente o QRCODE."
        continue

    # As abas do resultado podem surgir um pouco depois do carregamento do documento,
    # e o site pode devolver outra pagina (erro, manutencao). Nesses casos grava a pagina
    # recebida para analise e volta a pedir a chave, em vez de encerrar o programa.
    try:
        WebDriverWait(driver, RESULT_TABS_TIMEOUT).until(
            EC.element_to_be_clickable((By.ID, PageCaptureUtils.FIRST_TAB_ID)))
        pageHtml = pageCaptureUtils.capture(driver, qrcode)
    except WebDriverException as e:
        unexpectedPage = f"target/{qrcode} (pagina inesperada).html"
        with open(unexpectedPage, "w", encoding="utf-8") as arquivo:
            arquivo.write(driver.page_source)
        siteMessage = getSiteMessage(driver)
        pendingMessage = (
            f"\nA pagina de resultado da chave {qrcode} nao exibiu as abas esperadas."
            + (f"\nMensagem do site: {siteMessage}" if siteMessage else "")
            + f"\nDetalhes: {type(e).__name__} {e.msg or ''}"
            + f"\nA pagina recebida foi gravada em \"{unexpectedPage}\" para analise."
        )
        continue

    # O site as vezes exibe uma nota diferente da chave consultada (ocorre tambem na consulta manual).
    # Nesse caso a extracao e interrompida e a chave e pedida novamente.
    mismatches = parser.accessKeyMismatches(pageHtml, qrcode)
    if mismatches:
        divergentPage = f"target/{qrcode} (chave divergente).html"
        with open(divergentPage, "w", encoding="utf-8") as arquivo:
            arquivo.write(pageHtml)
        pendingMessage = (
            f"\nA pagina da SEFAZ exibiu uma nota diferente da chave informada ({qrcode})."
            + "".join(f"\n  - {m}" for m in mismatches)
            + "\nEsse erro e do site da SEFAZ. Nenhum arquivo .json foi gerado."
            + f"\nA pagina recebida foi gravada em \"{divergentPage}\" para analise."
            + "\nInforme o QRCODE novamente para repetir a consulta."
        )
        continue

    try:
        json_list = parser.parse(pageHtml, qrcode)
    except Exception as e:
        with open("target/" + qrcode + ".html", "w", encoding="utf-8") as arquivo:
            arquivo.write(pageHtml)
        printRed(f"\nNao foi possivel ler os dados da nota: {e}")
        print(f"O HTML da pagina foi gravado em \"target/{qrcode}.html\" para analise.")
        sleep(2)
        continue

    for warning in parser.warnings:
        printYellow(f"Aviso do parser: {warning}")

    fileName = json_list["fantasyName"]

    if not fileName or not fileName.strip():
        fileName = json_list["companyName"]

    if not fileName or not fileName.strip():
        fileName = qrcode

    fileName = getStandarizedCompanyName(fileName, json_list["taxIdNumber"])

    fileDate = datetime.strptime(json_list["emissionDate"], "%d/%m/%Y %H:%M:%S")
    fileDate = fileDate.strftime("%Y-%m-%d %H%M")

    with open("target/" + fileDate + " " + fileName + ".html", "w", encoding="utf-8") as arquivo:
        arquivo.write(pageHtml)

    with open("target/" + fileDate + " " + fileName + ".json", "w", encoding="utf-8") as arquivo:
        json.dump(json_list, arquivo, indent=4, ensure_ascii=False)

    print("\nProcesso de captura finalizado.")
    print("O arquivo .json e o .html da pagina foram gravados na pasta \"target\" dentro deste projeto.")

    print("\nAgora vamos iniciar a validacao dos dados do arquivo json. Aguarde mais um pouco..." + "\n")

    printGreen("Validacao ROUND_UP iniciada!" + "\n")
    sleep(3)

    isValid = dataValidator.execute(json_list, "roundUp")

    if isValid:
        printGreen("Validacao ROUND_UP finalizada com SUCESSO!" + "\n")
        dataValidator.printItems(json_list, "roundUp")
    else:
        printRed("Validacao ROUND_UP finalizada com erro!" + "\n")

        sleep(1)
        printGreen("Validacao TRUNCATE iniciada!")
        sleep(3)

        isValid = dataValidator.execute(json_list, "trunc")

        if isValid:
            printGreen("Validacao TRUNCATE finalizada com SUCESSO!" + "\n")
            dataValidator.printItems(json_list, "trunc")
        else:
            printRed("Validacao TRUNCATE finalizada com erro!")

    sleep(2)
