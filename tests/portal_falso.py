"""Portal FALSO para testar o trabalhador (worker.user.js) sem tocar na Receita e sem captcha.

    python tests/portal_falso.py            # http://localhost:8766/consultaoptantes
    (com o painel rodando em :8765, abra a URL acima: a página já carrega o trabalhador em modo de teste)

Imita o formato do portal real: formulário (#Cnpj, button.h-captcha), página de resultado com o botão
"Mais informações", e a mensagem "Informe um CNPJ válido." Raízes que começam com 00000103 respondem
IBS = "Optante" (caso positivo hipotético) para exercitar a regra "Sim".
"""
import re, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

FORM = """<!doctype html><meta charset=utf-8><title>Consulta Optantes (FALSO)</title>
<body style="font-family:sans-serif"><h4>Consulta Optantes (portal FALSO de teste)</h4>
<input id=Cnpj maxlength=14 pattern="[A-Za-z0-9]{14}"> <span id=msg style="color:red"></span><br>
<button class="btn h-captcha" onclick="go()">Consultar</button>
<script>
function go(){const v=document.getElementById('Cnpj').value;
 if(!/^[A-Za-z0-9]{14}$/.test(v)||/^(.)\\1+$/.test(v)){document.getElementById('msg').textContent='Informe um CNPJ válido.';return}
 location.href='/consultaoptantes/Home/ConsultarCnpj?vc='+v}
window.CO_TESTE=true;
</script><script src="http://localhost:8765/worker.user.js"></script>"""

RESULT = """<!doctype html><meta charset=utf-8><title>Consulta Optantes (FALSO)</title><body style="font-family:sans-serif">
<h4>Consulta Optantes</h4>
<div>Data da consulta: 10/12/2026 12:00:00</div><h5>Identificação do Contribuinte - CNPJ Matriz</h5>
<div>CNPJ: {cnpj}</div><div>Nome Empresarial: EMPRESA FALSA {cnpj}</div>
<h5>Situação Atual</h5>
<div>Situação no Simples Nacional: Optante pelo Simples Nacional desde 01/07/2007</div>
<div>Situação no SIMEI: NÃO enquadrado no SIMEI</div>
<div>Situação no Regime Regular do IBS: {ibs}</div>
<div>Situação no Regime Regular da CBS: {ibs}</div>
<button id=mais onclick="document.getElementById('extra').style.display='block'">Mais informações</button>
<div id=extra style="display:none">Períodos Anteriores<br>Opções pelo Regime Regular IBS/CBS em Períodos Anteriores: Não Existem<br>
Eventos Futuros (Regime Regular IBS/CBS)<br>Não Existem<br>Eventos Futuros (Simples Nacional)<br>Não Existem</div>
<a href="/consultaoptantes">Voltar</a>
<script>window.CO_TESTE=true;</script><script src="http://localhost:8765/worker.user.js"></script>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/consultaoptantes":
            corpo = FORM
        elif u.path.endswith("/ConsultarCnpj"):
            c = parse_qs(u.query).get("vc", [""])[0]
            corpo = RESULT.format(cnpj=c, ibs="Optante" if c.startswith("00000103") else "Não optante")
        else:
            self.send_error(404); return
        b = corpo.encode("utf-8")
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)


if __name__ == "__main__":
    porta = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    print(f"Portal falso: http://localhost:{porta}/consultaoptantes")
    ThreadingHTTPServer(("127.0.0.1", porta), H).serve_forever()
