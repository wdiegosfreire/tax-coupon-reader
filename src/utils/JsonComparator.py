class JsonComparator:

    def differences(self, expected, actual, path="") -> list:
        """Lista as diferencas entre dois valores JSON, no formato 'caminho: esperado != obtido'."""
        if isinstance(expected, dict) and isinstance(actual, dict):
            result = []
            for key in list(expected) + [k for k in actual if k not in expected]:
                childPath = f"{path}.{key}" if path else key
                if key not in actual:
                    result.append(f"{childPath}: ausente no parser")
                elif key not in expected:
                    result.append(f"{childPath}: ausente nos readers")
                else:
                    result += self.differences(expected[key], actual[key], childPath)
            return result

        if isinstance(expected, list) and isinstance(actual, list):
            result = []
            if len(expected) != len(actual):
                result.append(f"{path}: {len(expected)} elemento(s) nos readers != {len(actual)} no parser")
            for index, (e, a) in enumerate(zip(expected, actual)):
                result += self.differences(e, a, f"{path}[{index}]")
            return result

        # O parser remove espacos repetidos e das pontas (decisao aceita); isso nao conta como diferenca.
        if isinstance(expected, str) and isinstance(actual, str):
            if " ".join(expected.split()) == " ".join(actual.split()):
                return []

        if expected != actual:
            return [f"{path}: {expected!r} != {actual!r}"]

        return []
