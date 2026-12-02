import html

from datetime import datetime
from selenium.webdriver.common.by import By

# Abas da pagina de resultado e o id da secao que cada uma exibe.
SECTIONS = [
    ("tab_0", "NFe"),
    ("tab_1", "Emitente"),
    ("tab_3", "Prod"),
    ("tab_4", "Totais"),
    ("tab_6", "Cobranca"),
    ("tab_7", "Inf"),
]

class PageCaptureUtils:

    FIRST_TAB_ID = SECTIONS[0][0]

    def capture(self, driver, accessKey: str) -> str:
        """Clica em cada aba da pagina de resultado e junta o HTML das secoes num unico documento.
        Capturar aba por aba funciona tanto se o conteudo ja estiver na pagina quanto se for
        carregado ao clicar. A chave de acesso fica gravada numa <meta> para o parser."""

        parts = []
        for tabId, sectionId in SECTIONS:
            driver.find_element(By.ID, tabId).click()
            parts.append(driver.find_element(By.ID, sectionId).get_attribute("outerHTML"))

        return (
            "<!DOCTYPE html>\n<html>\n<head>\n"
            '<meta charset="utf-8">\n'
            f'<meta name="access-key" content="{html.escape(accessKey)}">\n'
            f'<meta name="captured-at" content="{datetime.now().isoformat(timespec="seconds")}">\n'
            "</head>\n<body>\n"
            + "\n".join(parts)
            + "\n</body>\n</html>\n"
        )
