"""Leitura do texto da página de resultado do portal Consulta Optantes (fonte única da regra de negócio).

Texto de exemplo (já com o botão "Mais informações" clicado):

    Data da consulta: 10/12/2026 23:23:46
    CNPJ: 00.000.108/0001-84
    Nome Empresarial: NEUMAN'S CONSULTORIA ...
    Situação Atual
    Situação no Simples Nacional: Optante pelo Simples Nacional desde 01/01/2015      (ou: NÃO optante pelo Simples Nacional)
    Situação no SIMEI: NÃO enquadrado no SIMEI
    Situação no Regime Regular do IBS: Não optante
    Situação no Regime Regular da CBS: Não optante
    Mais informações
    Opções pelo Regime Regular IBS/CBS em Períodos Anteriores: Não Existem
    Eventos Futuros (Regime Regular IBS/CBS)
    Não Existem
"""
import re

NAO_EXISTEM = "não existem"


def _campo(texto, rotulo):
    m = re.search(rotulo + r"\s*:\s*(.+)", texto, re.I)
    return m.group(1).strip() if m else ""


def _bloco(texto, titulo):
    """Linhas logo após um título (até o próximo título conhecido)."""
    m = re.search(re.escape(titulo) + r"\s*\n(.+)", texto)
    return m.group(1).strip() if m else ""


def parse(texto):
    """Devolve dict com os campos, ou {"invalido": True} se o portal rejeitou o CNPJ, ou None se não é página de resultado."""
    if re.search(r"Informe um CNPJ v[áa]lido", texto, re.I) and "Situação Atual" not in texto:
        return {"invalido": True}
    if "Situação Atual" not in texto and "Regime Regular do IBS" not in texto:
        return None
    return {
        "invalido": False,
        "data": _campo(texto, r"Data da consulta"),
        "nome": _campo(texto, r"Nome Empresarial"),
        "simples": _campo(texto, r"Situação no Simples Nacional"),
        "simei": _campo(texto, r"Situação no SIMEI"),
        "ibs": _campo(texto, r"Situação no Regime Regular do IBS"),
        "cbs": _campo(texto, r"Situação no Regime Regular da CBS"),
        "ibs_anteriores": _campo(texto, r"Opções pelo Regime Regular IBS/CBS em Períodos Anteriores"),
        "ibs_eventos": _bloco(texto, "Eventos Futuros (Regime Regular IBS/CBS)"),
        "simples_eventos": _bloco(texto, "Eventos Futuros (Simples Nacional)"),
    }


def optante_simples(txt):
    """'Optante pelo Simples Nacional desde ...' -> True ; 'NÃO optante pelo Simples Nacional' -> False."""
    return (txt or "").strip().lower().startswith("optante")


def optou_ibs(txt):
    """Coluna final. ATENÇÃO: o texto do caso positivo nunca foi observado; qualquer coisa que não seja
    'Não optante' é tratada como 'Sim' (suposição — validar com um caso real e ajustar aqui)."""
    t = (txt or "").strip().lower()
    if not t:
        return "NÃO ENCONTRADO"
    return "Não" if t.startswith(("não optante", "nao optante")) else "Sim"


def sem_eventos(txt):
    return (not txt) or txt.strip().lower().startswith(NAO_EXISTEM)
