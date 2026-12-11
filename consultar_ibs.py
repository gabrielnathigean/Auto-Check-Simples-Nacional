"""Etapa 2: para os optantes do Simples (resultado.csv da etapa 1), consulta no portal da Receita
se optaram pelo regime regular do IBS/CBS. Semi-automático: abre o Chrome; se o hCaptcha pedir
um desafio, o script espera e você resolve na janela. Retoma de onde parou se for interrompido.

Uso:  python consultar_ibs.py resultado.csv resultado_final.csv
"""
import csv, os, re, sys, time, random
from playwright.sync_api import sync_playwright

URL = "https://consopt.www8.receita.fazenda.gov.br/consultaoptantes"
PERFIL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chrome_perfil")
CAMPOS = ["IBS - situação (texto do portal)", "CBS - situação (texto do portal)", "Optou pelo regime regular do IBS?"]

def extrair(texto):
    def pega(rotulo):
        m = re.search(rotulo + r"\s*:?\s*(.+)", texto)
        return m.group(1).strip() if m else ""
    return pega(r"Situação no Regime Regular do IBS"), pega(r"Situação no Regime Regular da CBS")

def sim_nao(ibs):
    if not ibs: return "NÃO ENCONTRADO"
    return "Não" if ibs.lower().startswith("não optante") else "Sim"

def consultar(page, cnpj, espera_humana=300):
    page.goto(URL, wait_until="domcontentloaded")
    page.fill("#Cnpj", cnpj)
    page.click("button.h-captcha")
    avisou = False
    fim = time.time() + espera_humana
    while time.time() < fim:
        corpo = page.inner_text("body")
        if "Situação Atual" in corpo or "Regime Regular do IBS" in corpo:
            return extrair(corpo)
        if re.search(r"não encontrad|inválid|não consta", corpo, re.I) and "Consulta Optantes" in corpo and "Digite" not in corpo:
            return ("", "")
        if not avisou and time.time() > fim - espera_humana + 6:
            print("   >> Resolva o captcha na janela do Chrome (o script continua sozinho depois)...")
            avisou = True
        page.wait_for_timeout(1000)
    raise TimeoutError("sem resposta")

def main(entrada, saida):
    linhas = list(csv.DictReader(open(entrada, encoding="utf-8-sig"), delimiter=";"))
    feitos = {}
    if os.path.exists(saida):
        for r in csv.DictReader(open(saida, encoding="utf-8-sig"), delimiter=";"):
            if r.get(CAMPOS[2]) and not r[CAMPOS[2]].startswith("ERRO"): feitos[r["CNPJ"]] = r
    campos = list(linhas[0].keys()) + CAMPOS
    alvo = [l for l in linhas if l["Simples"] == "Sim"]
    print(f"{len(alvo)} optantes do Simples para consultar ({len([l for l in alvo if l['CNPJ'] in feitos])} já feitos).")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PERFIL, channel="chrome", headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        for i, l in enumerate(alvo, 1):
            if l["CNPJ"] in feitos: continue
            try:
                ibs, cbs = consultar(page, l["CNPJ"])
                l[CAMPOS[0]], l[CAMPOS[1]], l[CAMPOS[2]] = ibs, cbs, sim_nao(ibs)
            except Exception as e:
                l[CAMPOS[0]] = l[CAMPOS[1]] = ""; l[CAMPOS[2]] = f"ERRO: {e}"
            feitos[l["CNPJ"]] = l
            print(f"[{i}/{len(alvo)}] {l['CNPJ']} -> {l[CAMPOS[2]]}  ({l[CAMPOS[0]]})")
            salvar(linhas, feitos, saida, campos)
            time.sleep(random.uniform(1.5, 3.5))
        ctx.close()
    salvar(linhas, feitos, saida, campos)
    print("Pronto:", saida)

def salvar(linhas, feitos, saida, campos):
    with open(saida, "w", newline="", encoding="utf-8-sig") as o:
        w = csv.DictWriter(o, fieldnames=campos, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for l in linhas:
            r = feitos.get(l["CNPJ"], l)
            if l["Simples"] != "Sim":
                r = dict(l); r[CAMPOS[2]] = "Regime regular (não é do Simples)"
            w.writerow(r)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
