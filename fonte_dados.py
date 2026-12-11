"""Fonte de dados do painel: de onde vêm os CNPJs e (opcionalmente) para onde voltam os resultados.

O painel só conhece duas funções daqui:
    carregar(entrada)  -> lista de (cnpj_14_caracteres, nome), sem duplicados
    ao_gravar(linha)   -> chamado a cada resultado gravado (dict com as colunas do CSV)

Formatos de `entrada` aceitos:
    arquivo.txt / arquivo.csv           um CNPJ por linha (com ou sem pontuação) + nome opcional
    arquivo.xlsx                        1ª aba; coluna do CNPJ achada pelo cabeçalho ("CNPJ"); nome em "Razão social"/"Nome"/"Cliente"
    sqlite:CAMINHO.db|SELECT ...        consulta que devolve 2 colunas: cnpj, nome   (exemplo funcional)

PARA USAR O BANCO DE DADOS DA EMPRESA: implemente a leitura com o driver do seu banco e passe o cursor para
`_de_cursor` (aceita qualquer cursor DB-API). Exemplos no README. `ao_gravar` serve para devolver o resultado ao banco.
"""
import os, re, sqlite3
import classificar_simples as cs
from cnpjval import limpar

AVISOS = []          # mensagens sobre ajustes feitos na carga (ex.: zeros à esquerda recolocados); o painel as mostra


def _normaliza(c):
    c = limpar(c)
    if c.isdigit() and 12 <= len(c) < 14:      # Excel costuma comer os zeros à esquerda
        AVISOS.append(f"{c} -> {c.zfill(14)} (zeros à esquerda recolocados)")
        c = c.zfill(14)
    return c


def carregar(entrada):
    AVISOS.clear()
    if entrada.lower().startswith("sqlite:"):
        caminho, _, sql = entrada[7:].partition("|")
        con = sqlite3.connect(caminho)
        try:
            return _de_cursor(con.execute(sql))
        finally:
            con.close()
    if entrada.lower().endswith((".xlsx", ".xlsm")):
        return _de_xlsx(entrada)
    return _dedup(cs.ler_entrada(entrada))


def _dedup(pares):
    vistos, out = set(), []
    for c, nome in pares:
        c = _normaliza(c)
        if len(c) == 14 and c not in vistos:
            vistos.add(c); out.append((c, nome))
    return out


def _de_cursor(cur):
    """Aceita qualquer cursor DB-API (sqlite3, psycopg2, pyodbc, mysql...) com colunas (cnpj, nome)."""
    return _dedup([(lin[0], str(lin[1] or "").strip() if len(lin) > 1 else "") for lin in cur.fetchall()])


def _de_xlsx(caminho):
    try:
        import openpyxl
    except ImportError:
        raise SystemExit("Para ler .xlsx instale: python -m pip install openpyxl")
    wb = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
    try:
        linhas = list(wb.worksheets[0].iter_rows(values_only=True))
    finally:
        wb.close()                                  # no Windows o arquivo ficaria travado
    if not linhas:
        return []
    cab = [str(x or "").strip().lower() for x in linhas[0]]
    ic = next((i for i, h in enumerate(cab) if "cnpj" in h), 0)
    inome = next((i for i, h in enumerate(cab) if re.search(r"raz|nome|cliente|fantasia", h)), 1 if len(cab) > 1 else None)
    tem_cab = any("cnpj" in h for h in cab)
    pares = []
    for lin in linhas[1 if tem_cab else 0:]:
        if not lin or lin[ic] is None:
            continue
        v = lin[ic]
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        nome = str(lin[inome] or "").strip() if inome is not None and inome < len(lin) else ""
        pares.append((str(v), nome))
    return _dedup(pares)


def ao_gravar(linha):
    """Gancho chamado depois de cada resultado gravado no CSV. Por padrão não faz nada.
    Ex.: UPDATE clientes SET regime_ibs = :optou, consultado_em = :data WHERE cnpj = :cnpj"""
    return None
