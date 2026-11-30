from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

class DataValidator:

    def execute(self, jsonList, roundMethod):
        totalItens = Decimal(str(0.0))

        for item in jsonList["items"]:
            if (roundMethod == "roundUp"):
                totalItens = totalItens + self.roundUp(item["amount"], item["price"], item["register"]["discount"], item["register"]["addition"])
            elif (roundMethod == "trunc"):
                totalItens = totalItens + self.truncate(item["amount"], item["price"], item["register"]["discount"], item["register"]["addition"])

        totalItens = round(totalItens, 2)

        totalBruto = self.toStandards(jsonList["total"]["gross"])
        totalPago = self.toStandards(jsonList["total"]["total"])
        totalAddition = self.toStandards(jsonList["total"]["subtotalAddition"])
        totalDiscount = self.toStandards(jsonList["total"]["subtotalDiscount"])

        print("-------------------------------------")

        print("Items Amount: " + str(len(jsonList["items"])))
        print("Total Gross: " + str(totalBruto))
        print("Total Additions: " + str(totalAddition))
        print("Total Discounts: " + str(totalDiscount))
        print("Total pago com descontos/acrescimos: " + str(totalPago))
        print("Total calculado a partir dos itens com descontos/acrescimos: " + str(totalItens))

        print("-------------------------------------" + "\n")

        if totalItens == totalPago:
            return True

        return False

    def roundUp(self, amount, price, discount, addition):
        amount = Decimal(str(amount))
        price = Decimal(str(price))
        discount = Decimal(str(discount))
        addition = Decimal(str(addition))

        total = (amount * price) - discount + addition
        return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def truncate(self, amount, price, discount, addition):
        amount = Decimal(str(amount))
        price = Decimal(str(price))
        discount = Decimal(str(discount))
        addition = Decimal(str(addition))

        total = (amount * price) - discount + addition
        return total.quantize(Decimal("0.00"), rounding=ROUND_DOWN)

    def printItems(self, jsonList, roundMethod, limit=5):
        # Lista os primeiros itens para conferencia com o cupom. O valor total do item
        # (quantidade x valor unitario) usa a mesma regra de arredondamento da validacao.
        items = jsonList["items"][:limit]
        if not items:
            return

        codeWidth = max(len("Codigo"), max(len(str(item["code"])) for item in items))
        descWidth = min(40, max(len(str(item["description"])) for item in items))

        print(f"Primeiros {len(items)} itens da nota (de {len(jsonList['items'])}):")
        print(f"{'Codigo':<{codeWidth}} | {'Descricao':<{descWidth}} | {'Qtd':>9} | {'Vl. Unit.':>10} | {'Vl. Total':>10}")

        for item in items:
            if roundMethod == "roundUp":
                total = self.roundUp(item["amount"], item["price"], 0, 0)
            else:
                total = self.truncate(item["amount"], item["price"], 0, 0)

            description = str(item["description"])[:descWidth]
            line = (f"{str(item['code']):<{codeWidth}} | {description:<{descWidth}} | {self.toBrazilian(item['amount'], 0):>9} | "
                    f"{self.toBrazilian(item['price'], 2):>10} | {self.toBrazilian(total, 2):>10}")

            discount = Decimal(str(item["register"]["discount"]))
            addition = Decimal(str(item["register"]["addition"]))
            if discount:
                line += f" | Desc. -{self.toBrazilian(discount, 2)}"
            if addition:
                line += f" | Acresc. +{self.toBrazilian(addition, 2)}"

            print(line)

        print("")

    def toBrazilian(self, value, minDecimals):
        # 1234.5 -> "1.234,50" (minDecimals=2); 2.0 -> "2" e 0.355 -> "0,355" (minDecimals=0)
        decimalValue = Decimal(str(value)).normalize()
        decimals = max(minDecimals, -decimalValue.as_tuple().exponent)
        text = f"{decimalValue:,.{decimals}f}"
        return text.replace(",", "_").replace(".", ",").replace("_", ".")

    def toStandards(self, value):
        decimalValue = Decimal(str(value))
        return decimalValue.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
