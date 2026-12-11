"""Etapa 1: classifica CNPJs pelos dados abertos da Receita (Simples.zip), sem captcha.

Uso:  python classificar_simples.py cnpjs.txt resultado.csv
Entrada: .txt/.csv (um CNPJ por linha, com ou sem pontuação; o resto da linha é a razão social).
Saída:  CSV (;) com a classificação. Quem for optante do Simples fica marcado para a etapa 2 (IBS).
"""
import csv, io, re, sys, urllib.request, zipfile, base64, datetime, os, xml.etree.ElementTree as ET

BASE = "https://arquivos.receitafederal.gov.br/public.php/webdav/"
AUTH = "Basic " + base64.b64encode(b"YggdBLfdninEJX9:").decode()
CACHE = "Simples.zip"

def req(url, method="GET", headers=None):
    r = urllib.request.Request(url, method=method, headers={"Authorization": AUTH, **(headers or {})})
    return urllib.request.urlopen(r, timeout=120)

def ultimo_mes():
    body = req(BASE, "PROPFIND", {"Depth": "1"}).read()
    meses = re.findall(r"/webdav/(\d{4}-\d{2})/", body.decode())
    return max(meses)

def baixar():
    if os.path.exists(CACHE) and (datetime.date.today() - datetime.date.fromtimestamp(os.path.getmtime(CACHE))).days < 30:
        return
    mes = ultimo_mes()
    print(f"Baixando Simples.zip de {mes} (~300 MB)...")
    with req(f"{BASE}{mes}/Simples.zip") as r, open(CACHE, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)

def so_digitos(s): return re.sub(r"\W", "", s).upper()

def ler_entrada(path):
    out = []
    for linha in open(path, encoding="utf-8-sig"):
        m = re.match(r"\s*([0-9A-Za-z]{2}\.?[0-9A-Za-z]{3}\.?[0-9A-Za-z]{3}/?[0-9A-Za-z]{4}-?\d{2})\s*[;,\t ]?\s*(.*)", linha)
        if m:
            out.append((so_digitos(m.group(1)), m.group(2).strip()))
    return out

def data(s):
    return None if not s or s == "00000000" else datetime.datetime.strptime(s, "%Y%m%d").date()

def main(entrada, saida):
    lista = ler_entrada(entrada)
    basicos = {c[:8] for c, _ in lista}
    baixar()
    achados = {}
    with zipfile.ZipFile(CACHE) as z:
        nome = z.namelist()[0]
        with z.open(nome) as f:
            for row in csv.reader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";"):
                if row[0] in basicos:
                    achados[row[0]] = row
    hoje = datetime.date.today()
    with open(saida, "w", newline="", encoding="utf-8-sig") as o:
        w = csv.writer(o, delimiter=";")
        w.writerow(["CNPJ", "Razão social", "Simples", "Data opção Simples", "Data exclusão Simples", "MEI", "Classificação", "Próximo passo"])
        for cnpj, nome in lista:
            r = achados.get(cnpj[:8])
            optante = exclusao = opcao = mei = None
            if r:
                opcao, exclusao = data(r[2]), data(r[3])
                optante = r[1] == "S" and (not exclusao or exclusao > hoje)
                mei = r[4] == "S"
            if optante:
                cls, prox = ("SIMPLES NACIONAL (MEI)" if mei else "SIMPLES NACIONAL"), "Consultar IBS/CBS (etapa 2)"
            else:
                cls, prox = "REGIME REGULAR (Presumido/Real)", "Nada - não é do Simples"
            fmt = lambda d: d.strftime("%d/%m/%Y") if d else ""
            w.writerow([cnpj, nome, "Sim" if optante else "Não", fmt(opcao), fmt(exclusao), "Sim" if mei else "Não", cls, prox])
    print(f"{len(lista)} CNPJs -> {saida}")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
