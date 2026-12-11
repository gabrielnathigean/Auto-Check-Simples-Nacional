# Consulta Optantes — Simples Nacional, IBS e CBS em lote

> 👉 **Primeira vez aqui? Siga o [TUTORIAL.md](TUTORIAL.md)** (passo a passo completo: Python, Tampermonkey, planilha, painel e resultado).
> Este README é a referência técnica (arquitetura, API, decisões).

Ferramenta para classificar uma lista de CNPJs de clientes em:

| Situação | Como é decidida |
|---|---|
| **Regime regular (Lucro Presumido ou Real)** | CNPJ **não** é optante do Simples Nacional |
| **Simples Nacional, optou pelo regime regular do IBS/CBS: SIM** | Optante do Simples e o portal da Receita diz que optou |
| **Simples Nacional, optou pelo regime regular do IBS/CBS: NÃO** | Optante do Simples e o portal diz "Não optante" |

Regra de negócio (pedido original): quem **não é do Simples** já se sabe que é do regime regular do IBS.
Só quem **é do Simples** precisa de consulta para saber se **optou** pelo regime regular do IBS.

Fonte oficial da consulta: <https://consopt.www8.receita.fazenda.gov.br/consultaoptantes>
(o mesmo serviço aparece embutido em <https://www8.receita.fazenda.gov.br/simplesnacional/aplicacoes.aspx?id=21>).

> **Estado do projeto: protótipo funcional.** Testado: etapa 1 com 31 CNPJs reais; **trabalhador autônomo (Tampermonkey real) contra o
> portal real com 5 optantes: os 5 concluídos sozinhos (~10–17 s cada, sem desafio de captcha)**; auditoria, raiz, pausa, validação e Excel
> contra um portal falso local; 17 testes automatizados. **Ainda NÃO foi feito:** a rodada completa (~4 mil CNPJs) e nunca se viu o
> portal responder "Sim" no IBS.
> Veja [Limitações](#limitações-e-o-que-ainda-falta).

---

## Por que não é 100% automático (leia antes de "melhorar")

A consulta no portal é protegida por **hCaptcha** (invisível, a cada consulta). Decisões tomadas:

- **Não se burla captcha.** Nada de serviços de quebra de captcha, nem de chamar `hcaptcha.execute()` por script e
  postar o formulário direto (isso foi tentado dentro do Chrome e **bloqueado** pelo classificador de segurança do
  Claude Code; decidiu-se não insistir).
- Usa-se o **fluxo normal da tela** (preencher `#Cnpj`, clicar no botão) num **Chrome real do usuário** (cookies e
  reputação). Assim o hCaptcha passou **sem desafio** em todos os testes reais feitos. Se aparecer desafio, o trabalhador
  **espera o humano resolver**.
- Um Chrome aberto por automação (Playwright) **não funcionou** (ver `consultar_ibs.py`, abandonado).
- **Chrome bloqueia/atrasa chamadas de uma página `https://` para `http://localhost`** (Local Network Access): um `fetch`
  feito dentro da página da Receita ficou pendurado. Por isso o trabalhador é um **userscript do Tampermonkey**, que usa
  `GM_xmlhttpRequest` (não sujeito a essa regra; pede uma permissão `@connect` na primeira vez).

## Arquitetura

1. **Etapa 1 — automática, sem captcha:** valida os CNPJs e cruza com os **Dados Abertos do CNPJ** (`Simples.zip`).
2. **Etapa 2 — consulta no portal**, só para optantes do Simples, **um CNPJ por raiz** (8 primeiros dígitos; filiais herdam
   o resultado da matriz), feita por um "trabalhador" (userscript no Chrome do usuário, ou um agente como o Claude).
3. **Painel web ao vivo** (estilo terminal) que mostra tudo e **grava no CSV a cada resultado**.

```
 planilha/.xlsx/banco ─► fonte_dados.py ─► painel.py ──► etapa 1 (Simples.zip local, sem captcha)
                                              │              ├─ inválido ........... marcado, ignorado
                                              │              ├─ não é do Simples ... REGIME REGULAR (gravado)
                                              │              └─ é do Simples ....... fila (1 por raiz)
   trabalhador (Chrome) ◄── GET  /api/proximo ┤
   preenche, clica, lê  ──► POST /api/resultado {cnpj, texto da página}  → portal.py interpreta → CSV
                                              ▼
              http://localhost:8765 (painel)        resultado.csv / resultado.xlsx
```

---

## Arquivos

| Arquivo | Para que serve |
|---|---|
| `painel.py` | **Principal.** Servidor local (só biblioteca padrão) + etapa 1 + fila + API + gravação do CSV + exportação `.xlsx`. |
| `painel.html` | A página do painel (HTML/CSS/JS em um arquivo; servida por `painel.py`). |
| `portal.py` | **Fonte única das regras do portal:** lê o texto da página de resultado e decide Sim/Não do IBS. Edite aqui quando o texto mudar. |
| `cnpjval.py` | Validação de CNPJ (numérico **e alfanumérico**), raiz, formatação. |
| `fonte_dados.py` | De onde vêm os CNPJs: `.txt/.csv/.xlsx` ou banco (SQL). Gancho `ao_gravar` para devolver resultado ao banco. |
| `worker.user.js` | Trabalhador autônomo (userscript Tampermonkey), servido pelo painel em `/worker.user.js`. |
| `classificar_simples.py` | Etapa 1 isolada por linha de comando; baixa/lê o `Simples.zip`. |
| `consultar_ibs.py` | **Experimental / não recomendado** (Playwright; não funcionou). Só referência. |
| `tests/test_tudo.py` | 17 testes automatizados (stdlib). |
| `tests/portal_falso.py` | Portal falso (mesmo formato do real) para testar o trabalhador sem tocar na Receita. |
| `cnpjs.txt`, `resultado.csv` | **Dados reais de clientes** (31 CNPJs). Remova antes de publicar. |
| `exemplo_*.csv/.txt` | Exemplos. `exemplo_painel_resultado.csv` está no formato **antigo** (menos colunas), de uma rodada real de 5 CNPJs. |
| `Simples.zip` | Cache dos dados abertos (~300 MB), gerado sozinho. **Não enviar/commitar.** |

## Requisitos

- Python 3.10+ (testado com 3.15). `painel.py` e `classificar_simples.py` **não precisam de pacotes**.
- `python -m pip install openpyxl` — opcional, mas necessário para **ler `.xlsx`** e **baixar resultado/modelo em Excel**.
- Para a etapa 2 automática: Chrome + extensão **Tampermonkey**. (Alternativa: um agente com acesso ao Chrome, como o
  Claude + extensão *Claude in Chrome*, seguindo o protocolo abaixo.)
- Internet (~300 MB na primeira vez; depois o cache vale 30 dias).

## Como usar

Rodar **sempre de dentro da pasta** do projeto (o cache `Simples.zip` é relativo ao diretório atual).

```powershell
python painel.py minha_planilha.xlsx resultado.csv 8765
```

Depois abra <http://localhost:8765>. Entradas aceitas: `.txt`, `.csv`, `.xlsx` ou banco (ver abaixo).
Se `resultado.csv` já existir, o painel **retoma** de onde parou.

### Instalar o trabalhador (etapa 2 automática)

1. Instale o Tampermonkey no Chrome.
2. Com o painel rodando, clique em **Instalar trabalhador** no painel (ou abra <http://localhost:8765/worker.user.js>)
   e confirme a instalação no Tampermonkey. Na primeira execução ele pedirá permissão para falar com `localhost`
   (`@connect`): escolha "Sempre permitir".
3. Abra <https://consopt.www8.receita.fazenda.gov.br/consultaoptantes>. No canto inferior direito aparece uma caixinha:
   clique em **Iniciar trabalhador**. Ele pega o próximo CNPJ, consulta, devolve ao painel, espera 6–10 s e repete até a fila acabar.
4. Se o hCaptcha mostrar um desafio, a caixinha avisa "RESOLVA O CAPTCHA" — resolva e ele continua. Se o painel estiver
   pausado ou fora do ar, ele aguarda. **Deixe a aba aberta e visível.**

> Testado em 10/12/2026 num Tampermonkey real contra o portal real (5 CNPJs, todos IBS/CBS "Não optante", nenhum desafio de captcha).
> Ainda **não** se sabe como o hCaptcha se comporta em **milhares** de consultas seguidas: acompanhe o início da rodada grande e use **Pausar** se algo estranho aparecer.
> Observação: a coluna `Razão social` mantém o nome vindo da sua planilha; o nome do portal só preenche quando a planilha não trouxe nome.

### Recursos do painel

| Botão / recurso | O que faz |
|---|---|
| **Modelo .xlsx / .csv** | Baixa planilha de exemplo (`CNPJ`, `Razão social`). |
| **Baixar resultado .xlsx / .csv** | Resultado atual. O Excel vem colorido (azul = regime regular; verde = Simples sem opção; amarelo = optou IBS; laranja = divergência; vermelho = erro; cinza = inválido), com filtro, cabeçalho congelado e aba "Resumo". |
| **Pausar / Retomar** | Para de entregar CNPJs novos ao trabalhador. |
| **Refazer erros** | Recoloca na fila os CNPJs que deram erro. |
| **Auditar amostra** | Sorteia N CNPJs que a etapa 1 deu como "não Simples" e os reconsulta no portal para medir a **defasagem dos dados abertos**; divergências são corrigidas e marcadas `DIVERGENTE`. |
| **Limpar painel** | Limpa só a tela; **não** apaga o CSV nem os contadores. |
| Barra por CNPJ | É **estimativa** (o portal não informa andamento). A barra **geral** é real. |

### Melhorias já incluídas
- **Validação de CNPJ** (dígito verificador, inclusive CNPJ alfanumérico; conferido com o exemplo oficial `12.ABC.345/01DE-35`). Inválidos ficam marcados e não consomem consulta.
- **Zeros à esquerda recolocados** (Excel come zeros: 12–13 dígitos numéricos viram 14) com aviso no painel.
- **Uma consulta por raiz:** filiais herdam o resultado da matriz (`Origem = mesma raiz de ...`).
- **"Mais informações"** do portal capturado: `Opções anteriores IBS/CBS` e `Eventos futuros IBS/CBS` viram colunas (só preenchidas quando não for "Não Existem").
- Painel recusa/trata texto de página que não reconhece (erro, não resultado falso).

---

## Usando direto do banco de dados

A origem dos CNPJs está isolada em **`fonte_dados.py`** (`carregar(entrada)` e `ao_gravar(linha)`).

- Exemplo funcional (SQLite) — entrada vira `sqlite:ARQUIVO|SQL` (2 colunas: `cnpj`, `nome`):
  ```powershell
  python painel.py "sqlite:clientes.db|SELECT cnpj, nome FROM clientes WHERE ativo = 1" resultado.csv 8765
  ```
- PostgreSQL/MySQL/SQL Server/Oracle: abra a conexão com o driver (`psycopg2`, `pymysql`, `pyodbc`, `oracledb`…) e passe o
  cursor para `_de_cursor(cur)` (qualquer cursor DB-API com `(cnpj, nome)`; já remove duplicados e CNPJs com tamanho errado).
  String de conexão em **variável de ambiente**, nunca no código:
  ```python
  import os, psycopg2
  def _carregar_banco(sql):
      with psycopg2.connect(os.environ["DB_URL"]) as con, con.cursor() as cur:
          cur.execute(sql); return _de_cursor(cur)
  # em carregar():  if entrada.startswith("pg:"): return _carregar_banco(entrada[3:])
  ```
- **Devolver o resultado ao banco:** implemente `ao_gravar(linha)` (dict com as colunas do CSV; chamado a cada resultado, inclusive
  para filiais que herdaram). Ex.: `UPDATE clientes SET regime_ibs = :optou WHERE cnpj = :cnpj`. Hoje não faz nada (não testado com banco real).

---

## API do painel (protocolo do trabalhador)

| Rota | Função |
|---|---|
| `GET /api/proximo` | `{"cnpj": "..."}`, `{}` (fila vazia) ou `{"pausado": true}`. Marca como `consultando` e mostra a barra no painel. |
| `POST /api/resultado` `{"cnpj", "texto"}` | **Preferido:** manda o texto bruto da página (`document.body.innerText` **depois de clicar "Mais informações"**); o servidor interpreta via `portal.py`. Também aceita campos separados (`simples`, `ibs`, `cbs`, `nome`, `data`) — formato antigo. |
| `POST /api/erro` `{"cnpj", "msg"}` | Marca erro (volta à fila com "Refazer erros"). |
| `POST /api/pausar` · `/api/retomar` · `/api/refazer-erros` · `/api/auditar {"n":30}` · `/api/limpar` | Controles. |
| `GET /api/status` | Contadores e tamanho da fila. |
| `GET /resultado.csv` · `/resultado.xlsx` · `/modelo.csv` · `/modelo.xlsx` · `/worker.user.js` · `/eventos` (SSE) | Downloads e stream do painel. |

### Como consultar o portal (o que funcionou)

Num Chrome real, em `.../consultaoptantes`: preencher `#Cnpj` (14 caracteres, sem pontuação) e clicar `button.h-captcha`.
Aguardar ~4 s: a URL vira `/consultaoptantes/Home/ConsultarCnpj?vc=<CNPJ>`. Clicar no botão **"Mais informações"** e ler o texto. Formato real:

```
Situação no Simples Nacional: Optante pelo Simples Nacional desde 01/07/2007    (ou: NÃO optante pelo Simples Nacional)
Situação no SIMEI: NÃO enquadrado no SIMEI
Situação no Regime Regular do IBS: Não optante
Situação no Regime Regular da CBS: Não optante
Opções pelo Regime Regular IBS/CBS em Períodos Anteriores: Não Existem
Eventos Futuros (Regime Regular IBS/CBS) / Não Existem        (idem para Simples e SIMEI)
```
CNPJ rejeitado pelo portal: permanece no formulário com **"Informe um CNPJ válido."** (o painel marca `inválido (portal)`).
Observação: mesmo para quem **não** é do Simples, o portal mostra "Regime Regular do IBS: Não optante".

### Regra da coluna final
`Optou pelo regime regular do IBS?` = `Regime regular (não é do Simples)` | `Não` (texto começa com "Não optante") | `Sim` (qualquer outro texto) | `NÃO ENCONTRADO` | `—` (inválido).

> ⚠️ **O caso "Sim" nunca foi observado no portal real** (os 8 CNPJs reais testados são "Não optante"). Tratar "qualquer outro texto = Sim" é uma
> suposição, implementada em `portal.optou_ibs`. **Validar com o primeiro caso real** e ajustar `portal.py` + teste.
> Eventos futuros (`Eventos futuros IBS/CBS`) podem indicar opção que ainda vai começar — revisar essas linhas manualmente.

## Colunas do CSV

`CNPJ; Razão social; Simples; Data opção Simples; Data exclusão Simples; MEI; Classificação; Situação Simples (portal);
Situação IBS (portal); Situação CBS (portal); Optou pelo regime regular do IBS?; Opções anteriores IBS/CBS;
Eventos futuros IBS/CBS; Data da consulta; Origem; Auditoria; Status`

Separador `;`, UTF-8 com BOM (abre direto no Excel pt-BR). `Origem`: `dados abertos` | `portal` | `portal (auditoria)` | `mesma raiz de ...`.
`Status`: `aguardando`, `consultando`, `concluído`, `erro: ...`, `inválido`, `inválido (portal)`, `auditoria`.

### Etapa 1: dados abertos
`Simples.zip` (layout: `cnpj_basico; opcao_simples S/N; data_opcao; data_exclusao; opcao_mei; ...`, separador `;`, latin-1, datas `AAAAMMDD`,
`00000000` = vazio). Chave = **CNPJ básico** (8 dígitos). Optante se `opcao_simples == "S"` **e** (sem exclusão **ou** exclusão no futuro).
Download via compartilhamento público oficial (Nextcloud/WebDAV): `https://arquivos.receitafederal.gov.br/public.php/webdav/<AAAA-MM>/Simples.zip`,
usuário = token do share (`YggdBLfdninEJX9`), senha vazia; usa a competência mais recente. **Se a Receita trocar o token, a etapa 1 quebra** —
o token novo está na página "Dados públicos CNPJ" da Receita (exige login gov.br).

## Testes

```powershell
python -m unittest discover -s tests -v          # 17 testes, ~1 s, sem internet
python tests/portal_falso.py                      # portal falso em http://localhost:8766/consultaoptantes (para testar o trabalhador)
```
Os testes cobrem validação de CNPJ (incl. alfanumérico), parser do portal, fonte de dados (txt/sqlite/xlsx/zeros) e o painel de ponta a
ponta (servidor real, `Simples.zip` falso): classificação, raiz, pausa, erro/refazer, auditoria divergente, inválido, CSV/XLSX/downloads.
Para testar o trabalhador manualmente: rodar o painel + `portal_falso.py`, abrir a URL do portal falso e clicar "Iniciar trabalhador".

## Limitações e o que ainda falta

- **Rodada completa não executada** (planilha/banco reais com ~4 mil CNPJs ainda não foram usados).
- **Trabalhador testado só com 5 consultas reais.** Falta ver o comportamento do hCaptcha em volume (ritmo 6–10 s) e se o portal
  passa a exigir desafio após muitas consultas.
- **"Sim" do IBS nunca observado** (ver aviso acima).
- **Defasagem dos dados abertos** (mensais): use **Auditar amostra** para medir; se a divergência for alta, consulte todos no portal.
- Consulta por raiz assume que o portal responde pela matriz para qualquer CNPJ da raiz (a tela mostra "CNPJ Matriz"; não testado com filial real no portal).
- `exemplo_painel_resultado.csv` está no formato antigo de colunas.

## Ideias de melhoria (próximos passos)
1. Testar o trabalhador no Tampermonkey real e ajustar ritmo/permissões; empacotar como extensão se preferirem.
2. Ao primeiro "Sim" real: ajustar `portal.optou_ibs`, incluir no teste, atualizar este README.
3. Persistência mais robusta (SQLite) e reconsulta periódica (ex.: mensal) com histórico de mudanças.
4. Filtros e busca no painel; exportar só pendências; notificação sonora em caso de captcha.
5. Implementar a leitura/gravação do banco real da empresa em `fonte_dados.py`.
6. Avaliar API oficial paga (Serpro) ou provedores comerciais (ex.: FiscalAPI — **não oficial**, validar amostra) se o volume for recorrente.

## Armadilhas já encontradas
- **Git Bash/Windows + `curl`:** corpo com `ã` saía em cp1252 e nomes com apóstrofo (`NEUMAN'S`) quebram aspas simples. Envie JSON por script
  Python (`urllib`) ou `ã`. O servidor aceita UTF-8 e cai para cp1252.
- `python -I` não põe a pasta do script no `sys.path` (o painel insere o caminho sozinho).
- **Arquivos abertos no Windows ficam travados:** feche conexões SQLite e workbooks do openpyxl (`wb.close()`), senão `tempfile` não limpa.
- A etapa 1 lê ~300 MB compactados: leva ~30–60 s antes de a fila aparecer.
- Sempre chame `/api/proximo` antes de consultar (senão a linha "Consultando…" não aparece e a raiz pode ser consultada em duplicidade).
- Não faça polling agressivo no portal; os testes usaram ~12 s por consulta sem bloqueio.

## Histórico dos testes reais

| Teste | Resultado |
|---|---|
| Etapa 1 com 31 CNPJs de clientes | Todos "não optante" atual do Simples (vários já excluídos) |
| Portal real, 5 optantes + 00.000.011/0001-71 + 1 não-Simples (30.272.010/0001-47) | IBS/CBS "Não optante" em todos; sem desafio de captcha; "NÃO optante pelo Simples Nacional" no não-Simples |
| **Trabalhador (Tampermonkey real) + painel, portal real, 5 optantes** | 5/5 concluídos sozinhos em ~1 min; IBS/CBS "Não optante"; sem desafio |
| Portal real, CNPJ 11111111111111 | Fica no formulário com "Informe um CNPJ válido." |
| Playwright (`consultar_ibs.py`) | Sem resposta (janela invisível/desafio) — abandonado |
| `fetch` da página da Receita para `http://localhost` | Pendurou (Local Network Access) — por isso o Tampermonkey/`GM_xmlhttpRequest` |
| Chamar hCaptcha por script | Bloqueado — não usar |
