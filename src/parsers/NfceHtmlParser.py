import unicodedata
from decimal import Decimal

from bs4 import BeautifulSoup

from src.utils.ConverterUtils import ConverterUtils

converter = ConverterUtils()


def normalize(text) -> str:
    """Remove acentos, ':' final e espacos extras, e passa para minusculas."""
    text = "".join(c for c in unicodedata.normalize("NFD", text or "") if unicodedata.category(c) != "Mn")
    return " ".join(text.split()).rstrip(":").strip().lower()


def textOf(element) -> str:
    """Texto do elemento com os espacos colapsados (equivalente ao .text do Selenium)."""
    if element is None:
        return ""
    return " ".join(element.get_text().split())


def nth(element, tag, index):
    """Equivalente a element.find_elements(By.TAG_NAME, tag)[index]; None quando nao existe."""
    if element is None:
        return None
    found = element.find_all(tag)
    return found[index] if -len(found) <= index < len(found) else None


class NfceHtmlParser:
    """Le o HTML salvo da pagina de resultado da NFC-e e monta o dicionario que o main.py grava como JSON.

    Os campos sao localizados pelo texto do rotulo (<label>) da celula. Quando o rotulo nao e
    encontrado, usa uma posicao fixa (tr[n] / td[n]) e registra um aviso em self.warnings,
    para que o rotulo possa ser corrigido a partir do HTML salvo."""

    def __init__(self):
        self.warnings = []

    #--------------------------------------------------------------------------
    # Entrada
    #--------------------------------------------------------------------------
    def parse(self, html: str, accessKey: str = None) -> dict:
        self.warnings = []
        soup = BeautifulSoup(html, "html.parser")

        if accessKey is None:
            meta = soup.find("meta", attrs={"name": "access-key"})
            accessKey = meta["content"] if meta else ""

        self.nfe = soup.find(id="NFe")
        self.emitente = soup.find(id="Emitente")
        self.prod = soup.find(id="Prod")
        self.totais = soup.find(id="Totais")
        self.cobranca = soup.find(id="Cobranca")
        self.inf = soup.find(id="Inf")

        for name in ("nfe", "emitente", "prod", "totais", "cobranca", "inf"):
            if getattr(self, name) is None:
                self.warnings.append(f"secao '{name}' nao encontrada no HTML")

        payments = self.getPayments()
        total = self.getTotal()
        customerTaxId = self.getCustomerTaxIdNumber()
        mfe = {"serialNumber": accessKey[22:31]}

        return {
            "cfeKey": accessKey,
            "mfe": mfe,
            "customer": {},
            "taxIdNumber": accessKey[6:20],
            "stateRegistration": self.getStateRegistration(),
            "extractNumber": accessKey[31:37],
            "costumerTaxIdNumber": customerTaxId,
            "costumerTaxIdNumberFormatted": customerTaxId,
            "taxpayerObservation": "",
            "companyName": self.getCompanyName(),
            "fantasyName": self.getFantasyName(),
            "address": self.getAddress(),
            "items": self.getItems(),
            "payments": payments,
            "subTotal": total["total"],
            "discount": total["subtotalDiscount"],
            "increase": 0,
            "emissionDate": self.getEmissionDate(),
            "barcode": accessKey,
            "qrCode": self.getQrCode(),
            "logoURL": "",
            "satNumber": mfe["serialNumber"],
            "totalTaxes": "",
            "total": total,
            "couponType": "",
            "saleCanceled": False,
            "cancellationCouponData": {},
            "paymentMethod": payments[-1]["method"] if payments else "",
            "paymentValue": payments[-1]["value"] if payments else 0,
            "paymentChange": self.getPaymentChange(),
            "obsFiscoList": [],
        }

    #--------------------------------------------------------------------------
    # Conferencia da chave de acesso
    #--------------------------------------------------------------------------
    def accessKeyMismatches(self, html: str, accessKey: str) -> list:
        """Compara a chave digitada com a nota exibida pela pagina e devolve as divergencias.

        O site da SEFAZ as vezes exibe uma nota diferente da chave consultada. A chave carrega
        CNPJ do emitente [6:20], modelo [20:22], serie [22:25] e numero [25:34]; cada um e
        comparado com o valor da aba NFe. Campos ausentes na pagina nao sao comparados."""
        soup = BeautifulSoup(html, "html.parser")
        nfe = soup.find(id="NFe")
        dados = nth(nfe, "fieldset", 0)
        emitente = nth(nfe, "fieldset", 1)

        def digits(value):
            return "".join(c for c in value or "" if c.isdigit())

        checks = [
            ("CNPJ do emitente", accessKey[6:20], self.labelValue(emitente, ["CNPJ"])),
            ("Modelo", accessKey[20:22], self.labelValue(dados, ["Modelo"])),
            ("Serie", accessKey[22:25], self.labelValue(dados, ["Série"])),
            ("Numero", accessKey[25:34], self.labelValue(dados, ["Número"])),
        ]

        mismatches = []
        for name, expected, shown in checks:
            shown = digits(shown)
            if shown and shown.lstrip("0") != expected.lstrip("0"):
                mismatches.append(f"{name}: chave informada {expected}, pagina exibiu {shown}")
        return mismatches

    #--------------------------------------------------------------------------
    # Localizacao de campos
    #--------------------------------------------------------------------------
    def labelValue(self, scope, labels):
        """Texto do <span> da primeira celula cujo <label> bate com um dos rotulos; None se nenhuma bater."""
        if scope is None:
            return None

        wanted = {normalize(label) for label in labels}
        for cell in scope.find_all("td"):
            label = cell.find("label")
            if label is not None and normalize(label.get_text()) in wanted:
                return textOf(cell.find("span"))

        return None

    @staticmethod
    def productCode(value):
        """Codigo do produto da loja sem zeros a esquerda ("000123" -> "123").
        Um codigo so de zeros vira "0"; quando o campo nao existe, 0 (como antes)."""
        if value is None:
            return 0
        return value.lstrip("0") or ("0" if value else value)

    @staticmethod
    def ean(value):
        """Codigo de barras (GTIN) do item como texto, mantendo zeros a esquerda.
        None para "SEM GTIN" (produto sem codigo de barras) ou quando o campo nao existe."""
        if value is None:
            return None
        value = value.replace(" ", "")
        return value if value.isdigit() else None

    def field(self, name, scope, labels, fallback):
        """Busca pelo rotulo; se nao achar, usa a posicao fixa (fallback) e registra um aviso."""
        value = self.labelValue(scope, labels)
        if value is not None:
            return value

        try:
            element = fallback()
        except Exception:
            element = None

        if element is None:
            self.warnings.append(f"{name}: rotulo '{labels[0]}' e posicao fixa nao encontrados")
            return ""

        self.warnings.append(f"{name}: rotulo '{labels[0]}' nao encontrado, usando a posicao fixa")
        return textOf(element)

    def fieldsetWithLegend(self, fieldsets, legend):
        for fieldset in fieldsets:
            found = fieldset.find("legend")
            if found is not None and normalize(found.get_text()) == normalize(legend):
                return fieldset
        return None

    #--------------------------------------------------------------------------
    # Aba NFe
    #--------------------------------------------------------------------------
    def getEmissionDate(self):
        scope = nth(self.nfe, "fieldset", 0)
        value = self.field("emissionDate", scope, ["Data de Emissão"],
                           lambda: nth(nth(scope, "td", 3), "span", 0))
        return value[0:19]

    def getCompanyName(self):
        scope = nth(self.nfe, "fieldset", 1)
        return self.field("companyName", scope, ["Nome / Razão Social", "Razão Social"],
                          lambda: nth(nth(scope, "td", 1), "span", 0))

    def getStateRegistration(self):
        scope = nth(self.nfe, "fieldset", 1)
        return self.field("stateRegistration", scope, ["Inscrição Estadual"],
                          lambda: nth(nth(scope, "td", 2), "span", 0))

    def getCustomerTaxIdNumber(self):
        if self.nfe is None:
            return ""

        fieldset = self.fieldsetWithLegend(self.nfe.find_all("fieldset"), "Destinatário")
        if fieldset is None:
            return ""

        return textOf(nth(nth(fieldset, "td", 0), "span", 0)).replace(".", "").replace("-", "")

    #--------------------------------------------------------------------------
    # Aba Emitente
    #--------------------------------------------------------------------------
    def emitenteCell(self, row, column):
        return lambda: nth(nth(nth(nth(self.emitente, "fieldset", 0), "tr", row), "td", column), "span", 0)

    def getFantasyName(self):
        return self.field("fantasyName", self.emitente, ["Nome Fantasia"], self.emitenteCell(0, 1))

    def getAddress(self):
        return {
            "street": self.field("address.street", self.emitente, ["Endereço"], self.emitenteCell(1, 1)),
            "number": "",
            "neighborhood": self.field("address.neighborhood", self.emitente, ["Bairro / Distrito", "Bairro"], self.emitenteCell(2, 0)),
            "zipCode": self.field("address.zipCode", self.emitente, ["CEP"], self.emitenteCell(2, 1)),
            "city": {
                "name": self.field("address.city.name", self.emitente, ["Município"], self.emitenteCell(3, 0)),
            },
        }

    #--------------------------------------------------------------------------
    # Aba Produtos e Servicos
    #--------------------------------------------------------------------------
    def getItems(self):
        container = nth(nth(self.prod, "fieldset", 0), "div", 0)
        if container is None:
            return []

        summaries = container.select("table.toggle.box")
        details = container.select(":scope > table.toggable.box")

        items = []
        for summary, detail in zip(summaries, details):
            cells = summary.find_all("td")
            detailTd = detail.find("td")
            table0 = nth(detailTd, "table", 0)
            table1 = nth(detailTd, "table", 1)

            def detailValue(table, label):
                value = self.labelValue(table, [label])
                return 0 if value is None else value

            items.append({
                "item": converter.toInt(textOf(cells[0]) if cells else ""),
                "code": self.productCode(self.labelValue(table0, ["Código do Produto"])),
                "codeTrafic": self.productCode(self.labelValue(table0, ["Código do Produto"])),
                "codeEan": self.ean(self.labelValue(table1,["Código EAN Comercial"])),
                "description": textOf(nth(summary, "td", 1)),
                "amount": converter.toDecimal(textOf(nth(summary, "td", 2))),
                "price": self.decimal(detailValue(table1, "Valor Unitário de Comercialização")),
                "un": textOf(nth(summary, "td", 3)),
                "valueOfTaxes": self.decimal(detailValue(table1, "Valor Aproximado dos Tributos")),
                "register": {
                    # Frete e seguro tambem compoem o total da nota; somados as outras despesas como acrescimo do item.
                    "addition": self.sumOf(detailValue(table0, "Outras Despesas Acessórias"),
                                           detailValue(table0, "Valor Total do Frete"),
                                           detailValue(table0, "Valor do Seguro")),
                    "additionApportionment": 0,
                    "discount": self.decimal(detailValue(table0, "Valor do Desconto")),
                    "discountApportionment": 0,
                },
            })

        return items

    #--------------------------------------------------------------------------
    # Aba Totais
    #--------------------------------------------------------------------------
    def getTotal(self):
        def cell(row, column):
            return lambda: nth(nth(nth(self.totais, "tr", row), "td", column), "span", 0)

        return {
            "gross": self.decimal(self.field("total.gross", self.totais,
                                             ["Valor Total dos Produtos", "Valor dos Produtos"], cell(6, 0))),
            "totalDiscountAddition": 0,
            "subtotalDiscount": self.decimal(self.field("total.subtotalDiscount", self.totais,
                                                        ["Valor Total dos Descontos", "Valor dos Descontos", "Valor do Desconto"], cell(6, 3))),
            # Acrescimos = outras despesas + frete + seguro (mesma composicao do "addition" dos itens).
            "subtotalAddition": self.sumOf(self.field("total.subtotalAddition", self.totais,
                                                      ["Outras Despesas Acessórias", "Valor Total de Outras Despesas Acessórias"], cell(8, 1)),
                                           self.labelValue(self.totais, ["Valor do Frete", "Valor Total do Frete"]),
                                           self.labelValue(self.totais, ["Valor do Seguro", "Valor Total do Seguro"])),
            "total": self.decimal(self.field("total.total", self.totais,
                                             ["Valor Total da NFe", "Valor Total da NFC-e", "Valor Total da Nota"], cell(8, 2))),
        }

    #--------------------------------------------------------------------------
    # Aba Cobranca (pagamentos)
    #--------------------------------------------------------------------------
    def getPayments(self):
        fieldset = nth(self.cobranca, "fieldset", 0)
        if fieldset is None:
            return []

        summaries = fieldset.select("table.toggle.box")
        details = fieldset.select("table.toggable.box")

        payments = []
        for summary, detail in zip(summaries, details):
            methodText = textOf(nth(summary, "td", 1))
            parts = methodText.split(" - ", 1)

            value = self.field("payments.value", detail, ["Valor do Pagamento", "Valor Pago"],
                               lambda: nth(nth(nth(detail, "table", 0), "tr", 1), "td", 0))

            payments.append({
                "method": parts[1] if len(parts) > 1 else methodText,
                "value": self.decimal(value),
            })

        return payments

    def getPaymentChange(self):
        fieldset = nth(self.cobranca, "fieldset", 0)
        details = fieldset.select("table.toggable.box") if fieldset is not None else []
        detail = details[0] if details else None

        value = self.field("paymentChange", detail, ["Troco", "Valor do Troco"],
                           lambda: nth(nth(nth(nth(detail, "table", 0), "tr", 9), "td", 0), "span", 0))
        return self.decimal(value)

    #--------------------------------------------------------------------------
    # Aba Informacoes Adicionais
    #--------------------------------------------------------------------------
    def getQrCode(self):
        outer = nth(self.inf, "fieldset", 0)
        if outer is None:
            return ""

        fieldset = self.fieldsetWithLegend(outer.find_all("fieldset"), "Informações Suplementares")
        if fieldset is None:
            return ""

        return textOf(nth(nth(fieldset, "td", 0), "span", 0))

    #--------------------------------------------------------------------------
    # Conversao
    #--------------------------------------------------------------------------
    def decimal(self, value):
        return converter.toDecimal(value) if isinstance(value, str) else value

    def sumOf(self, *values):
        """Soma valores no formato brasileiro (None/vazio contam como 0) sem erro de ponto flutuante."""
        total = sum(Decimal(str(self.decimal(value or 0))) for value in values)
        return float(total)
