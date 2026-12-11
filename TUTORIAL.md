# Tutorial completo — do zero até o resultado

Este guia leva você, passo a passo, de um computador sem nada instalado até a planilha final com a classificação de cada CNPJ.
Escrito para Windows (comandos em PowerShell); no fim há notas para Linux/Mac. Não precisa saber programar.

**O que você vai ter no final:** uma planilha com, para cada CNPJ, se é **regime regular (Presumido/Real)**, ou **Simples Nacional**
e, neste caso, se **optou ou não pelo regime regular do IBS/CBS** — consultado no site oficial da Receita.

**Tempo estimado:** 15 minutos de instalação (uma vez só) + cerca de 10–17 segundos por CNPJ que seja do Simples.
Quem **não** é do Simples é classificado em segundos, sem consulta no site.

---

## 0. Entenda como funciona (2 minutos de leitura)

```
 sua planilha ──► [1] PAINEL (programa Python no seu PC) ──► classifica quem NÃO é do Simples (rápido)
                        │
                        │  fila: só os optantes do Simples
                        ▼
              [2] TAMPERMONKEY (extensão do Chrome) abre o site da Receita,
                  consulta um CNPJ por vez e devolve o resultado ao painel
                        │
                        ▼
              planilha final (CSV / Excel), gravada a cada resultado
```

- O site da Receita tem **captcha**. O projeto **não burla o captcha**: ele usa o seu Chrome normal, como se você estivesse
  digitando. Se o captcha pedir para você resolver um desafio, você resolve e ele continua.
- Você precisa **deixar o computador ligado e a aba do Chrome aberta** enquanto roda.

---

## 1. Instalar o Python (uma vez)

1. Acesse <https://www.python.org/downloads/> e baixe o instalador do Python 3 para Windows.
2. Abra o instalador e **marque a caixinha "Add python.exe to PATH"** (fica na primeira tela, embaixo). Clique em *Install Now*.
3. Confira: abra o **PowerShell** (menu Iniciar → digite *PowerShell*) e rode:

```powershell
python --version
```

Deve aparecer algo como `Python 3.12.x`. Se aparecer erro, reinstale marcando a caixinha do PATH.

## 2. Baixar o projeto

**Opção A — com Git** (se tiver instalado):

```powershell
git clone https://github.com/gabrielnathigean/Auto-Check-Simples-Nacional.git
cd Auto-Check-Simples-Nacional
```

**Opção B — sem Git:** no GitHub, clique em **Code → Download ZIP**, extraia a pasta e, no PowerShell, entre nela:

```powershell
cd "C:\Users\SEU_USUARIO\Downloads\Auto-Check-Simples-Nacional-main"
```

> Dica: na pasta aberta no Explorador de Arquivos, clique na barra de endereço, digite `powershell` e aperte Enter —
> o PowerShell já abre dentro da pasta certa.

**Todos os comandos abaixo devem ser rodados dentro da pasta do projeto.**

## 3. Instalar o suporte a Excel (opcional, recomendado)

Para **ler planilhas .xlsx** e **baixar o resultado em Excel colorido**:

```powershell
python -m pip install openpyxl
```

Se pular este passo, tudo funciona, mas só com arquivos `.csv`/`.txt`.

## 4. Instalar o Tampermonkey no Chrome (uma vez)

O Tampermonkey é a extensão que roda o "trabalhador" dentro do site da Receita.

1. No **Google Chrome**, abra: <https://chromewebstore.google.com/detail/tampermonkey/dhdgffkkebhmkfjojejmpbldmpobfkfo>
   (ou pesquise "Tampermonkey" na Chrome Web Store).
2. Clique em **Usar no Chrome / Adicionar ao Chrome** e confirme.
3. Fixe o ícone: clique no ícone de quebra-cabeça (extensões) → alfinete ao lado do Tampermonkey.

> **Se o Tampermonkey mostrar um aviso** pedindo para ativar o *Modo do desenvolvedor* ou *"Permitir scripts de usuário"*
> (acontece em versões novas do Chrome): clique no aviso/botão dele e siga a instrução, ou vá em
> `chrome://extensions` → Tampermonkey → *Detalhes* → ative **"Permitir scripts de usuário"**. Sem isso, o script não roda.

## 5. Preparar a lista de CNPJs

Você tem 3 jeitos:

### 5.1 Planilha Excel (.xlsx)
Tenha uma planilha com uma coluna **CNPJ** (com ou sem pontos e traços) e, de preferência, uma coluna **Razão social**
(ou *Nome* / *Cliente*). A primeira linha deve ser o cabeçalho. Para ver o formato, baixe o modelo — com o painel aberto
(passo 6) clique em **Modelo .xlsx**. Pode ter outras colunas: só `CNPJ` e o nome são lidos.

### 5.2 Arquivo .txt ou .csv
Um CNPJ por linha, com o nome opcional depois:

```
00.000.011/0001-71 KAWANISHI MANUTENCAO ELETRICA
00000040000133 SILVA & LOPES AUTO MECANICA
```

### 5.3 Direto do banco de dados
Veja a seção "Usando direto do banco de dados" no [README](README.md). Exige ajustar o arquivo `fonte_dados.py`
com o driver do seu banco (quem for configurar precisa de um mínimo de Python).

> **Cuidados automáticos:** CNPJs duplicados são removidos; zeros à esquerda perdidos pelo Excel são recolocados;
> CNPJs com dígito verificador errado são marcados como **inválidos** e **não são consultados**.

## 6. Ligar o painel

Coloque a sua planilha dentro da pasta do projeto (ou use o caminho completo) e rode:

```powershell
python painel.py minha_planilha.xlsx resultado.csv 8765
```

- `minha_planilha.xlsx` = o seu arquivo de entrada.
- `resultado.csv` = onde os resultados serão gravados (vai sendo atualizado a cada CNPJ).
- `8765` = a porta (pode deixar assim).

**Na primeira vez**, o programa baixa os dados abertos da Receita (~300 MB) — demora alguns minutos, depende da internet.
Depois ele guarda o arquivo e só baixa de novo daqui a 30 dias. **Deixe esta janela do PowerShell aberta** (é o servidor).

Abra no navegador: **<http://localhost:8765>**. Você verá uma tela preta, estilo terminal, com contadores no topo.
Quando a classificação inicial terminar, aparece a mensagem amarela: *"Etapa 1 concluída. N consultas no portal na fila."*

- Quem **não é do Simples** já aparece como `REGIME REGULAR` e já está gravado.
- Quem **é do Simples** entra na fila para o passo seguinte.
- Se você parar o programa e rodar de novo com o **mesmo** `resultado.csv`, ele **continua de onde parou**.

## 7. Instalar o "trabalhador" no Tampermonkey (uma vez)

Com o painel aberto no Chrome:

1. Clique no botão **Instalar trabalhador** (ou abra <http://localhost:8765/worker.user.js>).
2. O Tampermonkey abre uma tela mostrando o script. Clique em **Instalar**.

## 8. Rodar a consulta

1. Abra o site da Receita no mesmo Chrome: <https://consopt.www8.receita.fazenda.gov.br/consultaoptantes>
2. No **canto inferior direito** aparece uma caixinha preta com a palavra **Trabalhador**. Clique em **Iniciar trabalhador**.
3. **Na primeira vez**, o Tampermonkey pergunta se o script pode acessar `localhost`. Escolha **"Sempre permitir"**
   (sem isso o script não consegue falar com o painel).
4. Pronto: ele pega um CNPJ da fila, preenche, consulta, lê o resultado, devolve ao painel e espera de 6 a 10 segundos
   antes do próximo. Acompanhe pelo painel (<http://localhost:8765>): cada CNPJ mostra uma barra de progresso e os dados.

**Durante a execução:**
- Deixe a aba da Receita **aberta e visível** (não minimize o Chrome, não deixe o computador dormir).
- Se aparecer um **desafio de captcha** (clicar em imagens), **resolva você mesmo**. A caixinha avisa
  *"RESOLVA O CAPTCHA nesta janela"*. Depois que resolver, ele segue sozinho.
- Para **parar**: clique em **Parar trabalhador** na caixinha, ou em **Pausar** no painel.
- Quando a fila acabar, a caixinha mostra *"fila vazia — trabalho concluído"*.

## 9. Pegar o resultado

No painel:
- **Baixar resultado .xlsx** — Excel colorido, com filtro e aba **Resumo** (totais).
- **Baixar resultado .csv** — o mesmo em CSV. (Esse arquivo também fica na pasta, com o nome que você escolheu no passo 6.)

### Como ler a planilha

A coluna principal é **"Optou pelo regime regular do IBS?"**:

| Valor | Significa |
|---|---|
| `Regime regular (não é do Simples)` | Não é optante do Simples ⇒ está no regime regular (Presumido/Real) |
| `Não` | É do Simples e **não** optou pelo regime regular do IBS/CBS |
| `Sim` | É do Simples e **optou** pelo regime regular do IBS/CBS |
| `—` | CNPJ inválido |
| `NÃO ENCONTRADO` | O portal não trouxe a informação (reconsulte) |

Outras colunas úteis: **Simples** (Sim/Não), **MEI**, **Classificação**, **Eventos futuros IBS/CBS** e **Opções anteriores IBS/CBS**
(só preenchidas quando o portal informa algo — vale revisar essas linhas à mão), **Origem** (de onde veio a informação),
**Status** e **Data da consulta**.

Cores do Excel: azul = regime regular · verde = Simples sem opção pelo regime regular · amarelo = optou pelo regime regular ·
laranja = divergência na auditoria · vermelho = erro · cinza = inválido.

> ⚠️ **Atenção:** em todos os testes feitos até hoje, o portal só respondeu "Não optante" para o IBS. O texto exato que ele mostra
> quando a empresa **optou** ainda não foi visto. Se aparecer um `Sim`, **confira esse CNPJ manualmente no site** e avise quem mantém
> o projeto (veja o README, seção "Regra da coluna final").

## 10. Botões do painel

| Botão | Quando usar |
|---|---|
| **Pausar / Retomar** | Parar a entrega de CNPJs (ex.: vai sair do computador) e continuar depois. |
| **Refazer erros** | Alguns CNPJs ficaram com status `erro: ...` (captcha não resolvido, internet caiu). Recoloca na fila. |
| **Auditar amostra** | Os dados abertos são mensais e podem estar **desatualizados**. Esta opção reconsulta no site uma amostra de CNPJs dados como "não Simples" e mostra quantos divergem. Se muitos divergirem, considere consultar tudo no site. |
| **Limpar painel** | Limpa só a tela. **Não** apaga resultados. |
| **Modelo .xlsx / .csv** | Baixa uma planilha de exemplo. |

---

## 11. Problemas comuns

| Sintoma | O que fazer |
|---|---|
| `python` não é reconhecido | Reinstale o Python marcando **"Add python.exe to PATH"** e abra um PowerShell novo. |
| A caixinha **Trabalhador não aparece** no site da Receita | Tampermonkey não está ativo: verifique o passo 4 (aviso de "Permitir scripts de usuário") e se o script aparece no painel do Tampermonkey (ícone → *Painel de controle*). Recarregue a página (F5). |
| Caixinha diz **"painel fora do ar"** | A janela do PowerShell com `painel.py` foi fechada ou travou. Rode o comando do passo 6 de novo (ele continua de onde parou) e permita o `localhost` no Tampermonkey. |
| Tampermonkey perguntou sobre `localhost` e você negou | Abra o painel do Tampermonkey → *Scripts instalados* → o script → aba *Configurações* / permissões de conexão, ou desinstale e reinstale o script (passo 7) e escolha **Sempre permitir**. |
| Fica em **"RESOLVA O CAPTCHA"** | Há um desafio visível na janela. Resolva-o. Depois de 10 minutos sem resposta o CNPJ vira `erro` e segue para o próximo. |
| Muitos desafios de captcha seguidos | Use **Pausar**, espere um tempo (ex.: 30 min) e **Retomar**. Não tente "forçar" nem rodar em vários navegadores ao mesmo tempo. |
| Status `erro: ...` em alguns CNPJs | Clique em **Refazer erros** quando a fila terminar. |
| Painel diz **"inválido (portal)"** | O site da Receita rejeitou o CNPJ. Confira o número. |
| Erro ao baixar o `Simples.zip` | A Receita pode ter trocado o link de download dos dados abertos. Veja "Etapa 1: dados abertos" no README (token do compartilhamento). |
| Quero parar tudo | Clique **Parar trabalhador**, volte ao PowerShell e aperte **Ctrl+C**. Os resultados já estão gravados no `resultado.csv`. |
| Computador dormiu / internet caiu | Rode o passo 6 de novo com o **mesmo** `resultado.csv`; ele retoma. Depois clique em **Iniciar trabalhador** de novo. |

## 12. Boas práticas

- Rode num horário em que você não vá usar o computador; deixe a tela ligada e o Chrome visível.
- **Não faça outras consultas ao mesmo tempo** no mesmo site e **não reduza** as pausas do script (6–10 s): consultas rápidas
  demais aumentam o risco de captcha/bloqueio.
- Guarde o `resultado.csv` de cada rodada. Para reconsultar no mês seguinte, use **outro nome** de arquivo de resultado
  (senão o programa entende que os CNPJs já foram consultados e não refaz).
- A planilha de clientes contém dados dos seus clientes: **não envie nem publique**. O `.gitignore` do projeto já impede que
  `cnpjs.txt` e `resultado*.csv` subam para o GitHub, mas confira antes de compartilhar a pasta.

## 13. Linux / Mac

Tudo é igual, trocando `python` por `python3` e `PowerShell` por Terminal:

```bash
python3 -m venv .venv && source .venv/bin/activate
python -m pip install openpyxl
python painel.py minha_planilha.xlsx resultado.csv 8765
```

O Tampermonkey e o Chrome rodam no **computador onde você tem tela**. Se o painel estiver num **servidor sem tela**, abra um túnel
SSH do seu computador para o servidor e use o Chrome normalmente:

```bash
ssh -L 8765:localhost:8765 usuario@servidor
```

(Não rode o navegador "invisível" no servidor: o captcha desconfia e ninguém consegue resolver o desafio.)
Atenção: o painel **não tem senha**; por isso ele só escuta em `127.0.0.1`. Não o exponha na internet.

## 14. Para quem vai evoluir o projeto

Leia o [README](README.md) (arquitetura, API do painel, decisões, o que falta) e o [CLAUDE.md](CLAUDE.md) (regras e mapa do código).
Os testes automáticos rodam com `python -m unittest discover -s tests -v`.
