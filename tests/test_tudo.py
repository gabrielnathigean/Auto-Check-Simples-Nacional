"""Testes automatizados (somente biblioteca padrão; o teste de .xlsx é pulado sem openpyxl).

Rodar, de dentro da pasta do projeto:   python -m unittest discover -s tests -v
"""
import csv, json, os, sys, tempfile, threading, unittest, urllib.request, zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import cnpjval, portal, fonte_dados, painel
import classificar_simples as cs

PAGINA_SIMPLES = """Consulta Optantes
Data da consulta: 10/12/2026 23:23:46
Identificação do Contribuinte - CNPJ Matriz
CNPJ: 00.000.108/0001-84
Nome Empresarial: NEUMAN'S CONSULTORIA EM COMERCIO EXTERIOR LTDA
Situação Atual
Situação no Simples Nacional: Optante pelo Simples Nacional desde 01/01/2015
Situação no SIMEI: NÃO enquadrado no SIMEI
Situação no Regime Regular do IBS: {ibs}
Situação no Regime Regular da CBS: {cbs}
Mais informações
Períodos Anteriores
Opções pelo Simples Nacional em Períodos Anteriores: Não Existem
Opções pelo Regime Regular IBS/CBS em Períodos Anteriores: Não Existem
Eventos Futuros (Regime Regular IBS/CBS)
{evento}
Eventos Futuros (Simples Nacional)
Não Existem
"""
PAGINA_NAO_SIMPLES = PAGINA_SIMPLES.replace("Optante pelo Simples Nacional desde 01/01/2015", "NÃO optante pelo Simples Nacional")


def pagina(ibs="Não optante", cbs="Não optante", evento="Não Existem"):
    return PAGINA_SIMPLES.format(ibs=ibs, cbs=cbs, evento=evento)


def cnpj(raiz8, filial="0001"):
    base = raiz8 + filial
    return base + cnpjval.calcular_dvs(base)


class TestCnpj(unittest.TestCase):
    def test_numerico(self):
        self.assertTrue(cnpjval.valido("00000011000171"))
        self.assertTrue(cnpjval.valido("00.000.040/0001-33"))
        self.assertFalse(cnpjval.valido("00000011000172"))
        self.assertFalse(cnpjval.valido("11111111111111"))
        self.assertFalse(cnpjval.valido("123"))

    def test_alfanumerico_exemplo_oficial(self):
        self.assertEqual(cnpjval.calcular_dvs("12ABC34501DE"), "35")
        self.assertTrue(cnpjval.valido("12.ABC.345/01DE-35"))
        self.assertFalse(cnpjval.valido("12ABC34501DE36"))

    def test_raiz_e_formato(self):
        self.assertEqual(cnpjval.raiz("00.000.011/0001-71"), "00000011")
        self.assertEqual(cnpjval.formatar("00000011000171"), "00.000.011/0001-71")


class TestPortal(unittest.TestCase):
    def test_optante_nao_optou(self):
        p = portal.parse(pagina())
        self.assertEqual(p["ibs"], "Não optante")
        self.assertTrue(portal.optante_simples(p["simples"]))
        self.assertEqual(portal.optou_ibs(p["ibs"]), "Não")
        self.assertTrue(portal.sem_eventos(p["ibs_eventos"]))
        self.assertEqual(p["data"], "10/12/2026 23:23:46")

    def test_nao_optante_do_simples(self):
        p = portal.parse(PAGINA_NAO_SIMPLES.format(ibs="Não optante", cbs="Não optante", evento="Não Existem"))
        self.assertFalse(portal.optante_simples(p["simples"]))

    def test_caso_positivo_hipotetico_e_evento_futuro(self):
        p = portal.parse(pagina(ibs="Optante desde 01/01/2027", evento="Opção a partir de 01/01/2027"))
        self.assertEqual(portal.optou_ibs(p["ibs"]), "Sim")
        self.assertFalse(portal.sem_eventos(p["ibs_eventos"]))

    def test_invalido_e_lixo(self):
        self.assertEqual(portal.parse("CNPJ\nInforme um CNPJ válido.\nConsultar"), {"invalido": True})
        self.assertIsNone(portal.parse("página qualquer"))
        self.assertEqual(portal.optou_ibs(""), "NÃO ENCONTRADO")


class TestFonteDados(unittest.TestCase):
    def test_txt_dedup_e_zeros(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "a.txt")
            open(f, "w", encoding="utf-8").write("00.000.011/0001-71 A\n00000011000171 duplicado\n11.222.333/0001-81 B\n")
            r = fonte_dados.carregar(f)
            self.assertEqual([c for c, _ in r], ["00000011000171", "11222333000181"])

    def test_sqlite(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "x.db"); con = sqlite3.connect(db)
            con.execute("create table c(cnpj, nome)")
            con.executemany("insert into c values(?,?)", [("00.000.011/0001-71", "A"), ("123", "curto"), ("00000011000171", "dup")])
            con.commit(); con.close()
            r = fonte_dados.carregar(f"sqlite:{db}|SELECT cnpj, nome FROM c")
            self.assertEqual(r, [("00000011000171", "A")])

    def test_zeros_a_esquerda(self):
        r = fonte_dados._dedup([("11222333000181", "x"), ("1222333000181", "y")])   # o 2º tem 13 dígitos
        self.assertEqual(r[1][0], "01222333000181"); self.assertTrue(fonte_dados.AVISOS)

    def test_xlsx(self):
        try:
            import openpyxl
        except ImportError:
            self.skipTest("sem openpyxl")
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "a.xlsx"); wb = openpyxl.Workbook(); ws = wb.active
            ws.append(["Cliente", "CNPJ"]); ws.append(["Fulano", "00.000.011/0001-71"]); ws.append(["Beltrano", 11222333000181])
            wb.save(f)
            self.assertEqual(fonte_dados.carregar(f), [("00000011000171", "Fulano"), ("11222333000181", "Beltrano")])


class TestPainel(unittest.TestCase):
    """Painel de ponta a ponta: servidor real, Simples.zip falso, trabalhador simulado via HTTP."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.A, cls.B = cnpj("11222333", "0001"), cnpj("11222333", "0002")     # mesma raiz, optante
        cls.C, cls.D = cnpj("44555666"), cnpj("77888999")                      # C: optante; D: fora do Simples
        cls.INV = "11111111111111"
        # layout do Simples.zip: basico;opcao;data_opcao;data_exclusao;mei;...
        z = os.path.join(cls.tmp.name, "Simples.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("SIMPLES.CSV", '"11222333";"S";"20150101";"00000000";"N";"00000000";"00000000"\n'
                                       '"44555666";"S";"20180101";"00000000";"N";"00000000";"00000000"\n')
        cs.CACHE = z
        ent = os.path.join(cls.tmp.name, "in.txt")
        open(ent, "w", encoding="utf-8").write("\n".join(f"{c} Empresa {i}" for i, c in enumerate([cls.A, cls.B, cls.C, cls.D, cls.INV])))
        painel.SAIDA = os.path.join(cls.tmp.name, "out.csv")
        painel.etapa1(ent)
        cls.srv = painel.servidor(0); cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.tmp.cleanup()

    def http(self, metodo, caminho, corpo=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{caminho}", method=metodo,
                                     data=json.dumps(corpo).encode() if corpo is not None else None,
                                     headers={"Content-Type": "application/json"})
        try:
            return json.loads(urllib.request.urlopen(req).read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return json.loads(e.read().decode("utf-8"))

    def linha(self, c): return painel.rows[c]

    def test_1_etapa1_classifica(self):
        self.assertEqual(self.linha(self.D)["Classificação"], "REGIME REGULAR (Presumido/Real)")
        self.assertEqual(self.linha(self.INV)["Status"], "inválido")
        self.assertEqual(self.linha(self.A)["Status"], "aguardando")
        # raiz: A e C entram na fila; B espera A
        self.assertEqual(sorted(painel.fila), sorted([self.A, self.C]))
        self.assertEqual(painel.grupos["11222333"], [self.B])

    def test_2_pausa_e_resultado_com_raiz(self):
        self.http("POST", "/api/pausar")
        self.assertEqual(self.http("GET", "/api/proximo"), {"pausado": True})
        self.http("POST", "/api/retomar")
        r = self.http("GET", "/api/proximo"); self.assertEqual(r["cnpj"], self.A)
        self.http("POST", "/api/resultado", {"cnpj": self.A, "texto": pagina()})
        self.assertEqual(self.linha(self.A)["Optou pelo regime regular do IBS?"], "Não")
        self.assertEqual(self.linha(self.B)["Status"], "concluído")           # herdou sem consulta
        self.assertTrue(self.linha(self.B)["Origem"].startswith("mesma raiz"))

    def test_3_erro_e_refazer(self):
        r = self.http("GET", "/api/proximo"); self.assertEqual(r["cnpj"], self.C)
        self.http("POST", "/api/erro", {"cnpj": self.C, "msg": "timeout"})
        self.assertTrue(self.linha(self.C)["Status"].startswith("erro"))
        self.assertEqual(self.http("POST", "/api/refazer-erros")["n"], 1)
        r = self.http("GET", "/api/proximo"); self.assertEqual(r["cnpj"], self.C)
        self.http("POST", "/api/resultado", {"cnpj": self.C, "texto": pagina(ibs="Optante", evento="Opção a partir de 01/01/2027")})
        self.assertEqual(self.linha(self.C)["Optou pelo regime regular do IBS?"], "Sim")
        self.assertIn("2027", self.linha(self.C)["Eventos futuros IBS/CBS"])

    def test_4_auditoria_com_divergencia(self):
        self.assertEqual(self.http("POST", "/api/auditar", {"n": 5})["n"], 1)        # só D é "não Simples" elegível
        r = self.http("GET", "/api/proximo"); self.assertEqual(r["cnpj"], self.D)
        # o portal diz que D é optante: dados abertos estavam defasados
        self.http("POST", "/api/resultado", {"cnpj": self.D, "texto": pagina()})
        self.assertTrue(self.linha(self.D)["Auditoria"].startswith("DIVERGENTE"))
        self.assertEqual(self.linha(self.D)["Simples"], "Sim")
        self.assertEqual(painel.stats()["divergencias"], 1)

    def test_5_invalido_no_portal_e_texto_ruim(self):
        e = self.http("POST", "/api/resultado", {"cnpj": self.A, "texto": "página qualquer"})
        self.assertIn("erro", e)
        self.http("POST", "/api/resultado", {"cnpj": self.A, "texto": "CNPJ\nInforme um CNPJ válido.\nConsultar"})
        self.assertEqual(self.linha(self.A)["Status"], "inválido (portal)")
        self.assertEqual(self.http("POST", "/api/resultado", {"cnpj": "99999999999999", "texto": "x"}).get("erro"), "cnpj desconhecido")

    def test_6_csv_gravado_e_downloads(self):
        painel.gravar()
        linhas = list(csv.DictReader(open(painel.SAIDA, encoding="utf-8-sig"), delimiter=";"))
        self.assertEqual(len(linhas), 5)
        self.assertEqual(list(linhas[0].keys()), painel.COLS)
        self.assertTrue(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/modelo.csv").read().startswith(b"\xef\xbb\xbfCNPJ"))
        self.assertIn(b"GM_xmlhttpRequest", urllib.request.urlopen(f"http://127.0.0.1:{self.port}/worker.user.js").read())
        try:
            import openpyxl, io
            x = urllib.request.urlopen(f"http://127.0.0.1:{self.port}/resultado.xlsx").read()
            wb = openpyxl.load_workbook(io.BytesIO(x)); self.assertEqual(wb.sheetnames, ["Resultado", "Resumo"])
        except ImportError:
            pass


if __name__ == "__main__":
    unittest.main()
