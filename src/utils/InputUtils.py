import sys

try:
    import msvcrt
except ImportError:
    msvcrt = None

class InputUtils:

    def readUntilValid(self, isValid, maxLength=None):
        """Le o texto digitado e so aceita o ENTER quando isValid(texto) for verdadeiro.
        Espacos sao ignorados, permitindo colar a chave de acesso no formato agrupado.
        Quando maxLength e informado, teclas alem desse limite sao ignoradas."""

        if msvcrt is None or not sys.stdin.isatty():
            # Sem console interativo (ex.: entrada redirecionada): repete a leitura ate ser valida.
            while True:
                text = input("").replace(" ", "")
                if isValid(text):
                    return text

        text = ""
        while True:
            char = msvcrt.getwch()

            if char in ("\x00", "\xe0"):
                msvcrt.getwch()  # descarta o segundo codigo de teclas especiais (setas, F1...)
                continue

            if char == "\x03":
                raise KeyboardInterrupt

            if char == "\r":
                if isValid(text):
                    sys.stdout.write("\n")
                    sys.stdout.flush()
                    return text
                continue

            if char == "\b":
                if text:
                    text = text[:-1]
                    sys.stdout.write("\b \b")
                    sys.stdout.flush()
                continue

            if maxLength is not None and len(text) >= maxLength:
                continue

            if char.isprintable() and not char.isspace():
                text += char
                sys.stdout.write(char)
                sys.stdout.flush()
