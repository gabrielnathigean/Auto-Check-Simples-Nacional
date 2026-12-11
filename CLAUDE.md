# CLAUDE.md — instruções para quem for evoluir este projeto

Leia primeiro o `README.md` (arquitetura, API do painel, decisões, armadilhas, o que falta). O passo a passo para o usuário final está no `TUTORIAL.md` — mantenha-o em sincronia quando mudar botões, comandos ou fluxo.

## Objetivo
Classificar CNPJs: não-Simples ⇒ regime regular; Simples ⇒ consultar no portal da Receita se **optou pelo regime
regular do IBS/CBS** (Sim/Não). Saída em CSV/Excel, com painel web ao vivo estilo terminal.

## Regras que não podem ser quebradas
- **Nunca burlar o hCaptcha** do portal (sem serviços de quebra, sem chamar `hcaptcha.execute()`/postar o form por
  script, sem fingir ser humano). Se aparecer desafio visual, pare e peça ao usuário para resolver.
- Consultar o portal **somente pelo fluxo normal da tela** (preencher `#Cnpj`, clicar `button.h-captcha`) e com ritmo
  humano (≥ 6 s por CNPJ). Não paralelizar contra o portal.
- Não inventar o texto do caso **"Sim"** do IBS: nunca foi observado. No primeiro caso real, ajuste `portal.optou_ibs`,
  acrescente teste em `tests/test_tudo.py` e registre o texto real no README.
- `cnpjs.txt` e `resultado.csv` têm CNPJs reais de clientes do usuário: não publique nem envie a serviços externos.
- Não commitar `Simples.zip` (~300 MB, gerado sozinho).

## Mapa do código
- `portal.py` — **fonte única das regras do portal** (parser do texto + decisão Sim/Não). Mexeu no formato do portal? É aqui.
- `painel.py` — servidor/API/fila/etapa 1/gravação/Excel. `painel.html` — a tela.
- `fonte_dados.py` — entrada (txt/csv/xlsx/banco) e gancho `ao_gravar` (devolver resultado ao banco).
- `cnpjval.py` — dígito verificador (numérico e alfanumérico), raiz.
- `worker.user.js` — trabalhador (Tampermonkey). `tests/portal_falso.py` — portal de mentira para testá-lo.

## Como rodar / testar
```powershell
python -m unittest discover -s tests -v            # 17 testes, sem internet (rode sempre antes de entregar)
python painel.py exemplo_cnpjs.txt saida.csv 8765   # painel em http://localhost:8765
python tests/portal_falso.py                        # portal falso em :8766 para testar o trabalhador
```
Rode de dentro desta pasta. `openpyxl` é opcional (xlsx). Para testar a API à mão use Python `urllib`, não `curl` no Git Bash
(acentos/aspas). Após mudar `painel.py`, reinicie o painel (o `worker.user.js` e o `painel.html` são lidos do disco a cada requisição).

## Pendências em ordem de valor
1. (feito com 5 CNPJs) Rodada completa dos ~4 mil acompanhando o hCaptcha em volume; medir divergência com **Auditar amostra**.
2. Validar a decisão de ritmo (6–10 s) se o portal começar a pedir desafios.
3. Validar o caso "Sim" do IBS. 4. Implementar leitura/gravação do banco real em `fonte_dados.py`.
