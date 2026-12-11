"""Painel em tempo real (estilo terminal) da consulta de optantes — Simples / IBS / CBS.

Uso:  python painel.py ENTRADA SAIDA.csv [porta]
  ENTRADA: arquivo .txt/.csv/.xlsx ou "sqlite:banco.db|SELECT cnpj, nome FROM ..." (ver fonte_dados.py)
Abre http://localhost:8765 . O painel:
  1. valida os CNPJs e classifica todos pelos dados abertos do Simples (etapa 1) — e já grava;
  2. enfileira os optantes do Simples (um CNPJ por raiz de 8 dígitos) para a consulta de IBS/CBS no portal (etapa 2);
  3. mostra tudo ao vivo e grava cada resultado no CSV assim que chega.
A etapa 2 é alimentada por um "trabalhador" (userscript no Chrome do usuário, ou um agente) via
GET /api/proximo e POST /api/resultado. Se a SAIDA já existir, retoma de onde parou.
"""
import csv, io, json, os, queue, random, re, sys, threading, time, zipfile, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import classificar_simples as cs
import fonte_dados, portal
from cnpjval import valido, raiz, formatar

COLS = ["CNPJ", "Razão social", "Simples", "Data opção Simples", "Data exclusão Simples", "MEI",
        "Classificação", "Situação Simples (portal)", "Situação IBS (portal)", "Situação CBS (portal)",
        "Optou pelo regime regular do IBS?", "Opções anteriores IBS/CBS", "Eventos futuros IBS/CBS",
        "Data da consulta", "Origem", "Auditoria", "Status"]
EM_ABERTO = ("aguardando", "consultando", "auditoria")

lock = threading.RLock()
rows, ordem, fila, logs, ouvintes = {}, [], [], [], []
grupos = {}            # raiz -> CNPJs que aguardam o resultado do representante da raiz
auditar = set()        # CNPJs reenviados à fila como auditoria
estado = {"pausado": False}
SAIDA = None


def fmt(c): return formatar(c)


def emitir(texto, cls="", **extra):
    ev = {"t": time.strftime("%H:%M:%S"), "texto": texto, "cls": cls, **extra}
    with lock:
        logs.append(ev); del logs[:-800]
        for q in list(ouvintes): q.put(ev)


def stats():
    with lock:
        v = list(rows.values())
        return {"total": len(v),
                "regular": sum(r["Simples"] == "Não" and not r["Status"].startswith("inválido") for r in v),
                "simples": sum(r["Simples"] == "Sim" for r in v),
                "ibs_sim": sum(r["Optou pelo regime regular do IBS?"] == "Sim" for r in v),
                "ibs_nao": sum(r["Optou pelo regime regular do IBS?"] == "Não" for r in v),
                "pendentes": sum(r["Status"].startswith(EM_ABERTO) for r in v),
                "erros": sum(r["Status"].startswith("erro") for r in v),
                "invalidos": sum(r["Status"].startswith("inválido") for r in v),
                "divergencias": sum(r["Auditoria"].startswith("DIVERGENTE") for r in v),
                "feitos": sum(not r["Status"].startswith(EM_ABERTO) and not r["Status"].startswith("erro") for r in v),
                "pausado": estado["pausado"]}


def gravar():
    tmp = SAIDA + ".tmp"
    with lock, open(tmp, "w", newline="", encoding="utf-8-sig") as o:
        w = csv.DictWriter(o, fieldnames=COLS, delimiter=";"); w.writeheader()
        for c in ordem: w.writerow(rows[c])
    os.replace(tmp, SAIDA)


def push_stats():
    s = stats()
    with lock:
        for q in list(ouvintes): q.put({"stats": s})


def linha_vazia(cnpj, nome):
    r = {k: "" for k in COLS}; r["CNPJ"] = cnpj; r["Razão social"] = nome
    return r


# ----------------------------------------------------------------------------- etapa 1
def etapa1(entrada):
    try:
        _etapa1(entrada)
    except SystemExit as e:
        emitir(str(e), "err")
    except Exception as e:                      # mostra no painel em vez de morrer calado
        emitir(f"Falha na etapa 1: {type(e).__name__}: {e}", "err")


def _etapa1(entrada):
    lista = fonte_dados.carregar(entrada)
    emitir(f"Lendo {entrada[:70]}: {len(lista)} CNPJs", "dim")
    for a in fonte_dados.AVISOS[:20]:
        emitir("  ajuste: " + a, "warn")
    anteriores = {}
    if os.path.exists(SAIDA):
        for r in csv.DictReader(open(SAIDA, encoding="utf-8-sig"), delimiter=";"):
            anteriores[r["CNPJ"]] = r
        emitir(f"Retomando: {len(anteriores)} linhas já gravadas em {os.path.basename(SAIDA)}", "dim")
    emitir("Etapa 1: baixando/lendo dados abertos do Simples (pode demorar na 1ª vez)...", "dim")
    cs.baixar()
    basicos = {c[:8] for c, _ in lista}; achados = {}
    with zipfile.ZipFile(cs.CACHE) as z, z.open(z.namelist()[0]) as f:
        for row in csv.reader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";"):
            if row[0] in basicos: achados[row[0]] = row
    hoje = datetime.date.today(); d = lambda x: x.strftime("%d/%m/%Y") if x else ""
    inval = 0
    for cnpj, nome in lista:
        if cnpj in rows: continue
        ant = anteriores.get(cnpj)
        if ant and not ant["Status"].startswith(("erro", "aguardando", "consultando")):
            r = {k: ant.get(k, "") for k in COLS}
        elif not valido(cnpj):
            r = linha_vazia(cnpj, nome)
            r.update({"Simples": "", "Classificação": "CNPJ INVÁLIDO (dígito verificador)", "Status": "inválido",
                      "Optou pelo regime regular do IBS?": "—"})
            inval += 1
            emitir(f"{cnpj}  {nome[:40]:<40}  CNPJ inválido (dígito verificador) — ignorado", "err")
        else:
            a = achados.get(cnpj[:8]); op = ex = None; mei = optante = False
            if a:
                op, ex = cs.data(a[2]), cs.data(a[3]); mei = a[4] == "S"
                optante = a[1] == "S" and (not ex or ex > hoje)
            r = linha_vazia(cnpj, nome)
            r.update({"Simples": "Sim" if optante else "Não", "Data opção Simples": d(op),
                      "Data exclusão Simples": d(ex), "MEI": "Sim" if mei else "Não"})
            if optante:
                r.update({"Classificação": "SIMPLES NACIONAL (MEI)" if mei else "SIMPLES NACIONAL", "Status": "aguardando"})
            else:
                r.update({"Classificação": "REGIME REGULAR (Presumido/Real)", "Status": "concluído",
                          "Optou pelo regime regular do IBS?": "Regime regular (não é do Simples)", "Origem": "dados abertos"})
                emitir(f"{fmt(cnpj)}  {nome[:40]:<40}  não é do Simples -> REGIME REGULAR", "ok")
        with lock:
            rows[cnpj] = r; ordem.append(cnpj)
            st = r["Status"]
            if st == "auditoria":
                auditar.add(cnpj); fila.append(cnpj)
            elif st.startswith(("aguardando", "consultando", "erro")):
                r["Status"] = "aguardando"; enfileirar_por_raiz(cnpj)
    gravar(); push_stats()
    com_raiz = sum(len(v) for v in grupos.values())
    emitir(f"Etapa 1 concluída. {len(fila)} consultas no portal na fila"
           + (f" (+{com_raiz} CNPJs que herdam o resultado da mesma raiz)" if com_raiz else "")
           + (f"; {inval} CNPJs inválidos ignorados" if inval else "") + ".", "warn")


def enfileirar_por_raiz(cnpj):
    """Um representante por raiz entra na fila; os demais esperam e herdam o resultado (o portal responde pela matriz)."""
    rz = raiz(cnpj)
    rep = next((c for c in fila if raiz(c) == rz and c not in auditar), None)
    consultando = next((c for c, r in rows.items() if raiz(c) == rz and r["Status"] == "consultando"), None)
    if rep or consultando:
        grupos.setdefault(rz, []).append(cnpj)
        rows[cnpj]["Status"] = "aguardando"; rows[cnpj]["Origem"] = "mesma raiz"
    else:
        fila.append(cnpj)


# ----------------------------------------------------------------------------- resultados
def aplicar_portal(r, p):
    r["Situação Simples (portal)"] = p["simples"]
    r["Situação IBS (portal)"] = p["ibs"]
    r["Situação CBS (portal)"] = p["cbs"]
    r["Optou pelo regime regular do IBS?"] = portal.optou_ibs(p["ibs"])
    r["Opções anteriores IBS/CBS"] = "" if portal.sem_eventos(p.get("ibs_anteriores")) else p["ibs_anteriores"]
    r["Eventos futuros IBS/CBS"] = "" if portal.sem_eventos(p.get("ibs_eventos")) else p["ibs_eventos"]
    r["Data da consulta"] = p["data"]
    if p.get("nome") and not r["Razão social"]:
        r["Razão social"] = p["nome"]


def registrar_resultado(c, p):
    """Grava o resultado do portal para o CNPJ c. p = dict de portal.parse()."""
    with lock:
        r = rows[c]
        auditoria = c in auditar
        divergiu = False
        herdeiros = []
        if auditoria:
            portal_optante = portal.optante_simples(p["simples"])
            divergiu = portal_optante != (r["Simples"] == "Sim")
            r["Auditoria"] = f"DIVERGENTE (portal: {p['simples']})" if divergiu else "OK (confere com dados abertos)"
            auditar.discard(c)
            if divergiu:
                r["Simples"] = "Sim" if portal_optante else "Não"
                r["Classificação"] = "SIMPLES NACIONAL" if portal_optante else "REGIME REGULAR (Presumido/Real)"
            else:
                r["Status"] = "concluído"
        if not auditoria or divergiu:
            aplicar_portal(r, p)
            r["Origem"] = "portal (auditoria)" if auditoria else "portal"
            r["Status"] = "concluído"
            herdeiros = [h for h in grupos.pop(raiz(c), []) if rows[h]["Status"].startswith("aguardando")]
            for h in herdeiros:
                rh = rows[h]; aplicar_portal(rh, p)
                rh["Origem"] = f"mesma raiz de {fmt(c)}"; rh["Status"] = "concluído"
        gravar()
        for x in [c] + herdeiros:
            try: fonte_dados.ao_gravar(dict(rows[x]))
            except Exception as ex: print("ao_gravar falhou:", ex)
    emitir(f"  Razão social ..... {r['Razão social']}")
    emitir(f"  Simples Nacional . {p['simples']}")
    emitir(f"  Regime reg. IBS .. {p['ibs']}", "ok" if r["Optou pelo regime regular do IBS?"] == "Não" else "warn")
    emitir(f"  Regime reg. CBS .. {p['cbs']}")
    if r["Eventos futuros IBS/CBS"]:
        emitir(f"  Evento futuro .... {r['Eventos futuros IBS/CBS']}", "warn")
    if r["Opções anteriores IBS/CBS"]:
        emitir(f"  Opção anterior ... {r['Opções anteriores IBS/CBS']}", "warn")
    if auditoria:
        emitir("  AUDITORIA: " + r["Auditoria"], "err" if divergiu else "ok")
    if herdeiros:
        emitir(f"  ↳ {len(herdeiros)} CNPJ(s) da mesma raiz receberam este resultado sem nova consulta", "dim")
    emitir(f"  [OK] gravado em {os.path.basename(SAIDA)}  ->  Optou regime regular IBS: {r['Optou pelo regime regular do IBS?']}", "ok")
    emitir("", "fim", fim=c)
    push_stats()


def _liberar_grupo(c):
    for h in grupos.pop(raiz(c), []):
        if rows[h]["Status"].startswith("aguardando"):
            fila.append(h); rows[h]["Origem"] = ""


def marcar_invalido_portal(c):
    with lock:
        rows[c].update({"Classificação": "CNPJ INVÁLIDO (portal)", "Status": "inválido (portal)",
                        "Optou pelo regime regular do IBS?": "—", "Origem": "portal"})
        auditar.discard(c); _liberar_grupo(c); gravar()
    emitir(f"  [INVÁLIDO] o portal rejeitou {fmt(c)} (\"Informe um CNPJ válido\")", "err")
    emitir("", "fim", fim=c); push_stats()


def registrar_erro(c, msg):
    with lock:
        rows[c]["Status"] = "erro: " + msg[:80]
        auditar.discard(c); _liberar_grupo(c); gravar()
    emitir(f"  [ERRO] {fmt(c)}: {msg}", "err")
    emitir("", "fim", fim=c); push_stats()


def proximo():
    with lock:
        if estado["pausado"]: return {"pausado": True}
        if not fila: return {}
        c = fila.pop(0); aud = c in auditar
        rows[c]["Status"] = "consultando"
    emitir(f"> Consultando CNPJ {fmt(c)} ..." + ("  (auditoria)" if aud else ""), "cmd", cnpj=c)
    push_stats()
    return {"cnpj": c}


def refazer_erros():
    n = 0
    with lock:
        for c in ordem:
            if rows[c]["Status"].startswith("erro"):
                rows[c]["Status"] = "aguardando"; enfileirar_por_raiz(c); n += 1
        gravar()
    emitir(f"{n} CNPJ(s) com erro voltaram para a fila.", "warn"); push_stats()
    return n


def sortear_auditoria(n):
    with lock:
        cand = [c for c in ordem if rows[c]["Simples"] == "Não" and rows[c]["Status"] == "concluído"
                and rows[c]["Origem"] == "dados abertos" and not rows[c]["Auditoria"]]
        vistos, unicos = set(), []
        for c in cand:                                   # um por raiz
            if raiz(c) not in vistos: vistos.add(raiz(c)); unicos.append(c)
        escolhidos = random.sample(unicos, min(n, len(unicos)))
        for c in escolhidos:
            auditar.add(c); fila.append(c)
            rows[c]["Auditoria"] = "pendente"
        gravar()
    emitir(f"Auditoria: {len(escolhidos)} CNPJ(s) \"não Simples\" sorteados para reconsulta no portal.", "warn")
    push_stats()
    return len(escolhidos)


# ----------------------------------------------------------------------------- exportação / modelos
def _xlsx_bytes(cabecalho, linhas, cor_linha=None, resumo=None, larguras=None):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Resultado"
    ws.append(cabecalho)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F5C34")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for ln in linhas:
        ws.append(ln)
        cor = cor_linha(ln) if cor_linha else None
        for c in ws[ws.max_row]:
            if cor: c.fill = PatternFill("solid", fgColor=cor)
        ws.cell(row=ws.max_row, column=1).number_format = "@"
    ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
    for i, h in enumerate(cabecalho, 1):
        ws.column_dimensions[get_column_letter(i)].width = (larguras or {}).get(h, max(12, min(45, len(h) + 4)))
    if resumo:
        w2 = wb.create_sheet("Resumo")
        for k, v in resumo: w2.append([k, v])
        w2.column_dimensions["A"].width = 50; w2["A1"].font = Font(bold=True)
    b = io.BytesIO(); wb.save(b); return b.getvalue()


def resultado_xlsx():
    with lock:
        linhas = [[rows[c][k] for k in COLS] for c in ordem]; s = stats()
    iA, iO, iS = COLS.index("Auditoria"), COLS.index("Optou pelo regime regular do IBS?"), COLS.index("Status")

    def cor(ln):
        if ln[iS].startswith("erro"): return "FFD6D6"
        if ln[iS].startswith("inválido"): return "DDDDDD"
        if ln[iA].startswith("DIVERGENTE"): return "FFE5B4"
        if ln[iO] == "Sim": return "FFF2A8"
        if ln[iO] == "Não": return "D6F5DF"
        if ln[iO].startswith("Regime regular"): return "DCEBFA"
        return None
    resumo = [("Total de CNPJs", s["total"]), ("Regime regular (não é do Simples)", s["regular"]),
              ("Optantes do Simples", s["simples"]), ("Simples + optou pelo regime regular IBS: SIM", s["ibs_sim"]),
              ("Simples + optou pelo regime regular IBS: NÃO", s["ibs_nao"]), ("Pendentes", s["pendentes"]),
              ("Erros", s["erros"]), ("Inválidos", s["invalidos"]), ("Divergências na auditoria", s["divergencias"]),
              ("Gerado em", time.strftime("%d/%m/%Y %H:%M:%S"))]
    return _xlsx_bytes(COLS, linhas, cor, resumo, {"Razão social": 45, "Classificação": 34, "Optou pelo regime regular do IBS?": 34,
                                                   "Situação Simples (portal)": 40, "Auditoria": 34})


MODELO_LINHAS = [["00.000.011/0001-71", "KAWANISHI MANUTENCAO ELETRICA INDUSTRIAL S/C LTDA"],
                 ["00000040000133", "SILVA & LOPES AUTO MECANICA FUNILARIA E PINTURA S/C LTDA"],
                 ["00.000.103/0001-51", "CTB REMA ASSESSORIA CONTABIL LTDA"]]


def modelo_csv():
    return ("CNPJ;Razão social\r\n" + "".join(f"{a};{b}\r\n" for a, b in MODELO_LINHAS)).encode("utf-8-sig")


def modelo_xlsx():
    return _xlsx_bytes(["CNPJ", "Razão social"], MODELO_LINHAS, larguras={"CNPJ": 22, "Razão social": 60})


# ----------------------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _send(self, corpo, tipo, code=200, extra=None):
        self.send_response(code); self._cors()
        self.send_header("Content-Type", tipo); self.send_header("Content-Length", str(len(corpo)))
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(corpo)

    def _json(self, obj, code=200):
        self._send(json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", code)

    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/":
            self._send(open(os.path.join(AQUI, "painel.html"), encoding="utf-8").read().encode(), "text/html; charset=utf-8")
        elif p == "/eventos":
            self.send_response(200); self._cors()
            self.send_header("Content-Type", "text/event-stream"); self.send_header("Cache-Control", "no-cache"); self.end_headers()
            q = queue.Queue()
            with lock:
                for e in logs: q.put(e)
                q.put({"stats": stats()}); ouvintes.append(q)
            try:
                while True:
                    try: ev = q.get(timeout=15); self.wfile.write(b"data: " + json.dumps(ev, ensure_ascii=False).encode() + b"\n\n")
                    except queue.Empty: self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except Exception: pass
            finally:
                with lock:
                    if q in ouvintes: ouvintes.remove(q)
        elif p == "/api/proximo":
            self._json(proximo())
        elif p == "/api/status":
            self._json({**stats(), "fila": len(fila)})
        elif p == "/modelo.csv":
            self._send(modelo_csv(), "text/csv; charset=utf-8", extra={"Content-Disposition": 'attachment; filename="modelo_cnpjs.csv"'})
        elif p in ("/modelo.xlsx", "/resultado.xlsx"):
            try:
                corpo = modelo_xlsx() if p == "/modelo.xlsx" else resultado_xlsx()
            except ImportError:
                return self._json({"erro": "instale o openpyxl:  python -m pip install openpyxl"}, 501)
            self._send(corpo, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       extra={"Content-Disposition": f'attachment; filename="{p[1:]}"'})
        elif p == "/resultado.csv":
            with lock: gravar(); corpo = open(SAIDA, "rb").read()
            self._send(corpo, "text/csv; charset=utf-8", extra={"Content-Disposition": 'attachment; filename="resultado.csv"'})
        elif p == "/worker.user.js":
            self._send(open(os.path.join(AQUI, "worker.user.js"), encoding="utf-8").read().encode(), "text/javascript; charset=utf-8")
        else:
            self.send_error(404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n) or b"{}"
        try: d = json.loads(raw.decode("utf-8"))
        except UnicodeDecodeError: d = json.loads(raw.decode("cp1252"))
        p = self.path
        if p == "/api/limpar":
            with lock:
                logs.clear()
                for q in list(ouvintes): q.put({"limpar": True})
            return self._json({"ok": True})
        if p in ("/api/pausar", "/api/retomar"):
            estado["pausado"] = p.endswith("pausar")
            emitir("Fila PAUSADA." if estado["pausado"] else "Fila retomada.", "warn"); push_stats()
            return self._json({"ok": True, "pausado": estado["pausado"]})
        if p == "/api/refazer-erros":
            return self._json({"ok": True, "n": refazer_erros()})
        if p == "/api/auditar":
            return self._json({"ok": True, "n": sortear_auditoria(int(d.get("n", 30)))})
        c = re.sub(r"[^0-9A-Za-z]", "", d.get("cnpj", "")).upper()
        with lock: r = rows.get(c)
        if not r: return self._json({"erro": "cnpj desconhecido"}, 404)
        if p == "/api/resultado":
            if "texto" in d:                        # texto bruto da página: o servidor lê (fonte única das regras)
                dados = portal.parse(d["texto"])
                if dados is None:
                    registrar_erro(c, "página sem resultado reconhecível"); return self._json({"erro": "texto não reconhecido"}, 422)
            else:                                   # campos já separados (formato antigo)
                dados = {"invalido": False, "data": d.get("data", ""), "nome": d.get("nome", ""), "simples": d.get("simples", ""),
                         "ibs": d.get("ibs", ""), "cbs": d.get("cbs", ""), "ibs_anteriores": d.get("ibs_anteriores", ""),
                         "ibs_eventos": d.get("ibs_eventos", ""), "simples_eventos": ""}
            if dados.get("invalido"): marcar_invalido_portal(c)
            else: registrar_resultado(c, dados)
        elif p == "/api/erro":
            registrar_erro(c, d.get("msg", ""))
        else:
            return self._json({"erro": "rota desconhecida"}, 404)
        self._json({"ok": True})


def servidor(porta):
    srv = ThreadingHTTPServer(("127.0.0.1", porta), H); srv.daemon_threads = True
    return srv


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    entrada, SAIDA = sys.argv[1], os.path.abspath(sys.argv[2])
    porta = int(sys.argv[3]) if len(sys.argv) > 3 else 8765
    srv = servidor(porta)
    threading.Thread(target=etapa1, args=(entrada,), daemon=True).start()
    print(f"Painel: http://localhost:{porta}  (Ctrl+C para parar)")
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
