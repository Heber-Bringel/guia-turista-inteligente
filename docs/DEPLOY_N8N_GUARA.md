# Deploy do n8n na Guara Cloud

O n8n sobe como mais um serviço no **mesmo projeto** da API, a partir do `n8n/Dockerfile` deste repositório.
Workflows, credenciais e usuários ficam no **mesmo Postgres da API**, em tabelas com prefixo `n8n_`. Assim
o container pode ser recriado a cada deploy sem perder nada, e não é preciso volume nem banco novo.

No primeiro boot, com o banco vazio, o container importa sozinho os 4 workflows de `n8n/workflows/`. Eles
chegam **desativados**. Nos boots seguintes nada é reimportado, para não desfazer as credenciais ligadas aos nós.

## 1. Criar o serviço
1. No projeto da Guara onde já estão `api` e `banco`: **Novo serviço → GitHub** → este repositório, branch `main`.
2. **Diretório raiz:** `n8n` (o build usa `n8n/Dockerfile`).
3. **Porta:** `5678`. Se escolher outra, o container lê `$PORT` sozinho.
4. Cadastre as variáveis do passo 2 **antes** do primeiro deploy.

## 2. Variáveis do serviço n8n
| Variável | Valor | Para quê |
|---|---|---|
| `N8N_DATABASE_URL` | a mesma `DATABASE_URL` da API | banco do n8n (tabelas `n8n_*`) |
| `N8N_ENCRYPTION_KEY` | segredo longo e aleatório, **guarde-o** | criptografa as credenciais. Se mudar, elas não abrem mais |
| `WEBHOOK_URL` | `https://URL-PUBLICA-DO-N8N/` | URL que o Telegram usa para chamar o bot |
| `N8N_EDITOR_BASE_URL` | `https://URL-PUBLICA-DO-N8N/` | links do painel |
| `FASTAPI_BASE_URL` | URL pública da API, sem `/api/v1` | WF 2 (ChatOps) consulta `/suporte/*` |
| `SUPPORT_API_KEY` | o mesmo valor configurado na API | WF 2 envia no `X-Support-Key` |
| `TELEGRAM_SUPPORT_CHAT_ID` | chat ID do grupo da equipe | WF 1 e WF 2 |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | os mesmos da API | WF 4 |
| `RESEND_API_KEY` / `EMAIL_FROM` | chave do Resend | WF 3, envio por e-mail |
| `WHATSAPP_API_URL` / `WHATSAPP_INSTANCE` / `WHATSAPP_API_KEY` | Evolution API, **se** estiver publicada | WF 3, envio por WhatsApp |

Gerar segredos: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

## 3. Primeiro acesso: crie o login logo depois do deploy
Abra a URL pública do n8n. A **primeira pessoa** que abrir a página cria a conta de dono. Faça isso logo após o
primeiro deploy, porque até lá qualquer pessoa com a URL poderia criar essa conta.

## 4. Telegram e ativação
1. **Credentials → New → Telegram API** e cole o token do bot (o token não vai em variável de ambiente).
2. Abra o WF 1 e o WF 2, selecione essa credencial nos nós do Telegram e salve.
3. Ative os workflows: WF 1, WF 2, WF 4 e o WF 3 se o Resend estiver configurado.
   O Telegram passa a chamar `WEBHOOK_URL`, então o bot funciona sem túnel.

## 5. Ligar a API ao n8n
No serviço da **API**, defina `N8N_BASE_URL` com um destes valores e faça redeploy:
- `http://SLUG-DO-N8N:5678`: rede interna da Guara (serviços do mesmo projeto), sem sair para a internet. Recomendado.
- `https://URL-PUBLICA-DO-N8N`: também funciona.

## 6. Conferir
- `https://URL-PUBLICA-DO-N8N/healthz` → `{"status":"ok"}`.
- Planeje uma viagem no site: o WF 4 aparece em **Executions** com status *success*.
- No Telegram, mande `/status` no grupo: o WF 2 responde com os dados da API.
- `/testardlq` no Telegram: o WF 1 manda o alerta de incidente.

## Observações
- O log mostra *"Postgres 16 is outside the supported range…"*. É só um aviso: o n8n funciona com Postgres 16 em modo de compatibilidade.
- O n8n ocupa em torno de 300 a 500 MB de RAM, que saem do mesmo pool de memória da conta na Guara.
- Para rodar um comando da CLI no container, use `/start.sh <comando>` (ex.: `/start.sh list:workflow`). Ele reaproveita a configuração do banco.

## Testado localmente
Imagem `n8n/Dockerfile` + Postgres 16 em Docker:
- sem `N8N_ENCRYPTION_KEY` o container recusa subir;
- com `PORT=8080` o n8n escuta na 8080 e o healthcheck fica `healthy`;
- primeiro boot importa os 4 workflows; restart não duplica;
- API com `N8N_BASE_URL=http://guia-n8n:8080` → WF 4 executado com sucesso a partir de um planejamento.
