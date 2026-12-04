# Iris

Protótipo acadêmico de acompanhamento do ciclo menstrual com uma área discreta de orientação. Trabalho de conclusão de curso de **Diana Chrisley Silva do Nascimento** e **Ingrid Paula Tavares da Silva**.

A página pública fala só de ciclo. A área de bem-estar fica a alguns passos de um cartão de autocuidado, do item Bem-estar no computador e de um toque longo na logo. Ela não usa o rótulo “denúncia”. Em todas as páginas dessa área, **Sair rápido** e a tecla **Esc** voltam para a tela inicial do ciclo.

## Requisitos cobertos

| Requisito | Onde |
| --- | --- |
| RF01 Interface principal de ciclo | `/`, `/inicio`, navegação do app |
| RF02 Início legítimo | `/inicio` |
| RF03 Calendário | `/calendario` e o mês na home |
| RF04 Registro de menstruação | `/registrar` (início e fim) |
| RF05 Sintomas | chips da home e `/registrar` |
| RF06 Estimativa | cartão “Dia do ciclo” em `/inicio` |
| RF07 Lembretes | `/lembretes` |
| RF08 Artigos | `/conteudo` e `/blog` |
| RF09 Acesso discreto | toque longo na logo, cartão Autocuidado, item Bem-estar |
| RF10 Apoio não óbvio | `/bem-estar`, título “Apoio e orientação” |
| RF11 Retorno rápido | botão Sair rápido e tecla Esc |
| RF12 Serviços por localização | `/bem-estar/locais` (cálculo só no aparelho) |
| RF13 Informação de acolhimento | ficha com endereço, horário e telefone |
| RF14 Medidas e fontes oficiais | `/bem-estar/medidas` |
| RF15 Educação sobre violência doméstica | `/bem-estar/educacao` |
| RF16 Alerta de demonstração | Três toques rápidos na logo em uma tela do app |
| RF17 Seleção local de provas | Seletor de imagem, áudio e vídeo no alerta demonstrativo |
| RF18 Chat educativo demonstrativo | `/bem-estar/conversar` |

O painel administrativo fica em `/admin`.

## Como rodar

É preciso Python 3.12.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export FLASK_APP=wsgi:app
flask db upgrade
flask seed
flask run
```

Abra http://127.0.0.1:5000

Os testes:

```bash
pytest
```

### Docker

```bash
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose up --build
```

O endereço local fica em http://127.0.0.1:8000. O compose usa SQLite. Para Postgres, suba também o perfil `postgres` e aponte `DATABASE_URL` para `postgresql+psycopg://iris:iris@db:5432/iris`.

## Contas de demonstração

Troque essas senhas antes de qualquer uso fora da banca.
No modo de desenvolvimento, os acessos de demonstração também aparecem nas telas de login correspondentes. A tela do painel mostra o código 2FA atual; atualize-a se o código expirar. Esses dados não são exibidos em produção.

| Quem | E-mail | Senha | 2FA |
| --- | --- | --- | --- |
| Maria (app) | maria@email.com | iris-demo-2026 | — |
| Ana Duarte (admin) | ana.duarte@instituicao.org.br | iris-admin-2026 | segredo `JBSWY3DPEHPK3PXP` |
| Bruna Lima (editora) | bruna.lima@instituicao.org.br | iris-editor-2026 | segredo `KRSXG5CTMVRXEZLU` |

O código de 6 dígitos muda a cada 30 segundos. No Python: `pyotp.TOTP("JBSWY3DPEHPK3PXP").now()`.

O protótipo não envia e-mail. Em desenvolvimento, a tela “Confira seu e-mail” mostra o link local de redefinição. Em produção isso fica desligado; o link vai para a tabela `outbox_mails`.

## Segurança

- Senha e PIN ficam com hash. O painel exige TOTP.
- Login do app e do painel tem limite de tentativas (só no POST, por IP real) e bloqueio temporário da conta. Atrás do nginx e do Cloudflare, `CF-Connecting-IP` e `X-Forwarded-For` só são lidos se o socket for de um proxy em `TRUSTED_PROXIES` (padrão `127.0.0.1`). O armazenamento do limite é `RATELIMIT_STORAGE_URI` (padrão `memory://`; use Redis se houver mais de um worker).
- CSRF em todos os formulários. Com `X-Forwarded-Proto: https` vindo do proxy, o app trata a requisição como HTTPS. A política de referrer é `same-origin`, para o navegador enviar o Referer no POST e não vazar o caminho ao sair para outro site.
- A sessão do painel cai após 15 minutos sem uso.
- Localização da usuária não é enviada nem gravada. A distância é calculada no navegador.
- O painel só mostra métricas agregadas com amostra de pelo menos 20 pessoas. E-mails de usuárias do app não aparecem na gestão de papéis.
- A auditoria registra a equipe. Não registra ciclo, sintomas, PIN nem quem abriu a área de apoio.
- O log de acesso do Gunicorn fica desligado para o caminho da área de apoio não parar em arquivo. O filtro da aplicação também redige esses caminhos.
- Artigos passam por uma lista de HTML permitido antes de serem salvos.
- O alerta de três toques é apenas uma demonstração: não contata a polícia ou a Patrulha Maria da Penha. A localização, se autorizada, só aparece na tela; arquivos selecionados não são enviados nem salvos.

Telefones e endereços de serviços locais são **dados de demonstração**. O 180 e o 190 são os números públicos reais. Confirme qualquer endereço no gov.br ou pelo 180 antes de se deslocar.

O chat de apoio apresenta conteúdo automático e não conecta usuárias entre si nem substitui atendimento profissional. O conteúdo de saúde não substitui uma profissional.
