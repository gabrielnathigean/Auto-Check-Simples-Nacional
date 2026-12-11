"""Validação de CNPJ (numérico e o novo alfanumérico, em vigor a partir de 2026)."""
import re

PESOS = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]


def limpar(c):
    return re.sub(r"[^0-9A-Za-z]", "", str(c or "")).upper()


def _dv(base):
    """Dígito verificador de uma base (12 ou 13 caracteres). Valor de cada caractere = ord(ch) - 48."""
    pesos = PESOS[-len(base):]
    r = sum((ord(ch) - 48) * p for ch, p in zip(base, pesos)) % 11
    return "0" if r < 2 else str(11 - r)


def calcular_dvs(base12):
    d1 = _dv(base12)
    return d1 + _dv(base12 + d1)


def valido(c):
    c = limpar(c)
    if not re.fullmatch(r"[0-9A-Z]{12}\d{2}", c):
        return False
    if c.isdigit() and len(set(c)) == 1:      # 00000000000000, 11111111111111...
        return False
    return calcular_dvs(c[:12]) == c[12:]


def raiz(c):
    return limpar(c)[:8]


def formatar(c):
    c = limpar(c)
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}" if len(c) == 14 else c
