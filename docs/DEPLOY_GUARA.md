# Deploy do backend na Guara Cloud

## 1. Banco PostgreSQL
1. No painel da Guara Cloud, crie um banco **PostgreSQL**.
2. Copie a URL de conexão (`postgresql://usuario:senha@host:5432/banco`). Ela vai na variável `DATABASE_URL`.

## 2. Serviço do backend
1. Crie um serviço a partir do repositório do GitHub.
2. **Diretório raiz / contexto de build:** `backend` (o `Dockerfile` está lá).
3. **Porta:** a imagem escuta em `$PORT` (padrão `8001`).
4. **Health check:** `/healthz` (vivo) e `/readyz` (banco conectado).

Ao iniciar, o container roda `alembic upgrade head` (cria/atualiza as tabelas) e depois sobe o uvicorn.

## 3. Variáveis de ambiente
| Variável | Valor |
|---|---|
| `DATABASE_URL` | URL do Postgres do passo 1 |
| `GEMINI_API_KEY` | chave do Google AI Studio |
| `GOOGLE_CLIENT_ID` | client ID do login Google |
| `SUPPORT_API_KEY` | chave longa e aleatória (ChatOps) |
| `CORS_ORIGINS` | `["https://URL-DO-FRONTEND"]` |
| `N8N_BASE_URL` | URL pública do n8n, se estiver no ar |
| `JWT_SECRET` | **obrigatório**: segredo longo e aleatório que assina os tokens (sem ele o login responde 503) |

Nenhum desses valores vai para o repositório.

## 4. Importar as viagens antigas (opcional)
Com a `DATABASE_URL` de produção no seu `.env` local:
```
cd backend
python -m alembic upgrade head
python -m scripts.importar_viagens_json ../static/data/viagens.json
```

## 5. Conferir
- `https://SUA-URL/readyz` deve responder `{"status":"ready","http_client":true,"database":true}`.
- `https://SUA-URL/docs` abre a documentação da API.

## Rodar localmente
- Sem Postgres: não defina `DATABASE_URL`; o backend usa SQLite (`guia_turista.db`) e cria as tabelas sozinho.
- Com Postgres em Docker:
```
docker run -d --name pg-guia -e POSTGRES_USER=guia -e POSTGRES_PASSWORD=guia -e POSTGRES_DB=guia -p 5432:5432 postgres:16
```
e `DATABASE_URL=postgresql://guia:guia@localhost:5432/guia` no `.env`, seguido de `python -m alembic upgrade head`.
