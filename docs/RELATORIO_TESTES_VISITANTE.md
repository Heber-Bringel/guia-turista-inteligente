# Relatório de testes — Unidade IV (17/12/2026)

Teste prático do app com foco no **modo visitante**, no container Docker e no deploy na Guara Cloud.

## 1. Container Docker — OK
- `docker build` do `backend/Dockerfile` (python:3.12-slim, usuário sem privilégio) passa sem erro.
- Subi a API com um Postgres 16 em rede Docker: `alembic upgrade head` cria as tabelas no start, uvicorn sobe em `$PORT`.
- `HEALTHCHECK` deixa o container **healthy**; `/healthz` → 200 e `/readyz` → `{"database": true}`.
- CI (`.github/workflows/backend.yml`) já roda migrations up/down/up, testes no Postgres e build da imagem. Últimas execuções verdes.

## 2. Guara Cloud — no ar
| Verificação | Resultado |
|---|---|
| `GET /healthz` | 200 |
| `GET /readyz` | 200, banco conectado |
| `GET /docs` | 200 |
| Rota protegida sem token | 401 |
| `POST /auth/visitante` | 200 com JWT |
| CORS para `https://guia-turista-inteligente.vercel.app` | liberado |
| Frontend na Vercel | 200, conversa com a API da Guara |

## 3. Testes automatizados — OK
- Backend: **348 passed** (pytest).
- Frontend: **29 passed** (vitest), `lint` e `typecheck` sem erros.

## 4. Fluxo de autenticação/autorização pela API — OK
| Cenário | Esperado | Obtido |
|---|---|---|
| Sem token | 401 | 401 |
| Token adulterado | 401 | 401 |
| Visitante lista viagens | 200 `[]` | 200 `[]` |
| Visitante planeja (grava) | 403 | 403 |
| Logout e reuso do token | 401 | 401 "Token revogado" |
| Viagem inexistente/de outro usuário | 404 | 404 |
| Suporte sem `X-Support-Key` | 401 | 401 |

Os requisitos da Unidade IV (schemas, models, JWT, autorização, Postgres, testes, `/docs` com Bearer e deploy) estão atendidos.

## 5. Problemas encontrados (por prioridade)

> **Status:** P1 a P5 corrigidos na branch `fix/u4-visitante-ux`. P6, P7 e os itens menores continuam abertos.

### P1. O visitante não consegue usar o app de fato
Como visitante, o planejador aparece completo. A pessoa preenche tudo, clica em **Planejar viagem** e só aí recebe
*"Visitantes não possuem permissão para gravar…"*. Sem roteiro, ela também não chega ao mapa, ao guia, ao chat nem ao envio.
A tela inicial ainda promete *"continue como visitante por até duas horas"*. Reproduzido em produção (Vercel + Guara).

O 403 é intencional (`usuario_nao_visitante` em `/planejar`, coberto por `test_visitante_recebe_403_nas_rotas_de_escrita`),
mas o requisito é **"visitante não grava"**, e não "visitante não planeja". Opções:
- **A (recomendada):** `/planejar` aceita o visitante, calcula o roteiro e **pula o `salvar_nova_viagem`**. O 403 continua em
  `DELETE`/`PATCH visitas`, e o teste muda para checar que nada foi gravado. Na UI, "Viagens salvas" mostra
  "Entre com Google para salvar".
- **B (mínima):** manter o 403 e, no frontend, trocar o formulário do visitante por um aviso com o botão do Google, ou desabilitar
  "Planejar viagem" com a explicação, em vez de deixar o erro aparecer depois do envio.

### P2. Token do visitante dura 30 min, mas a tela diz "até duas horas"
`/auth/visitante` emite JWT com `JWT_EXPIRE_MINUTES` (30 min). `VISITANTE_TTL_SEGUNDOS=7200` não é usado no token.
O mesmo vale para quem entra com Google: depois de 30 min a pessoa volta para o login sem aviso, e não existe refresh.
Sugestão: usar o TTL próprio para o visitante (ou corrigir o texto) e avisar "sessão expira em X min" ou renovar o token.

### P3. Avatar do visitante quebrado
O backend devolve `foto: "/static/img/visitante.svg"` (caminho da V1 em Flask). O frontend não tem `public/static/img/visitante.svg`,
então a imagem fica quebrada no cabeçalho, inclusive em produção. Corrigir com `null` + ícone padrão ou copiando o SVG para `frontend/public/static/img/`.

### P4. Mapa aparece por cima do modal "Enviar por E-mail/WhatsApp"
`.modal-backdrop` tem `z-index: 60`, e os panes do Leaflet usam 400+. O mapa cobre o campo de e-mail do modal.
Correção: `z-index: 1000` no `.modal-backdrop` ou `isolation: isolate` no container do mapa.

### P5. "Guia do viajante" aparece duplicado quando o Gemini cai no meio do stream
Com o Gemini respondendo 503 no meio do SSE, o `/stream-guia` manda o pedaço já gerado e depois **anexa** o guia de
contingência. A pessoa vê um texto cortado ("…e paçoca p") seguido de um segundo guia diferente.
Correção: no evento de fallback, mandar `"replace": true` e o frontend substituir o texto em vez de concatenar,
ou só usar o fallback se nenhum chunk tiver sido enviado.

### P6. Respostas de contingência sem aviso
Quando o Gemini falha, o chat devolve um texto montado por template ("Ajustado ao seu pedido: …"). Ele não segue o pedido
(pedi Sete Cidades no 2º dia e ele colocou no 1º) e nada indica que não veio da IA.
Sugestão: um selo "resposta automática — IA indisponível agora".

### P7. Despacho diz "agendado" mesmo com o n8n fora
`/roteiros/despachar` responde 200 "Seu roteiro está sendo enviado…" mesmo com o webhook inacessível (o erro só vai para o log).
Para a apresentação, deixe o n8n no ar ou ajuste a mensagem para "solicitação registrada".

### Menores
- `/roteiros/custos` e `/roteiros/mapa-rota` não exigem token, ao contrário das outras rotas de `/roteiros`. Decidir se é intencional e documentar.
- O painel "Topografia e relevo" é expansível, mas não tem ícone de seta: parece uma caixa vazia.
- O botão "Modo visitante" aparece no cabeçalho de quem já entrou com Google, o que confunde.
- `docs/DEPLOY_GUARA.md` ainda diz `JWT_SECRET` "(quando a autenticação JWT entrar)". Ela já entrou e a variável é obrigatória (sem ela, tudo dá 503).
- O `.env` local não tem `JWT_SECRET`, então rodar o backend local com ele dá 503 no login.
- `static/data/viagens.json` está modificado e não commitado (+6.483 linhas): confirmar se é intencional antes de qualquer commit.

## Como reproduzir o ambiente local
```bash
# dentro do WSL (Debian)
docker build -t guia-api:teste backend
docker network create guia-net
docker run -d --name guia-pg --network guia-net -e POSTGRES_USER=guia -e POSTGRES_PASSWORD=guia -e POSTGRES_DB=guia postgres:16
docker run -d --name guia-api --network guia-net -p 8001:8001 --env-file .env \
  -e DATABASE_URL=postgresql://guia:guia@guia-pg:5432/guia -e JWT_SECRET=<segredo> guia-api:teste
```
