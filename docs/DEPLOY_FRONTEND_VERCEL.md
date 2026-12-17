# Deploy do frontend na Vercel

O frontend é um build estático do Vite (`frontend/dist`). Ele conversa com a API publicada na
Guara Cloud pela variável `VITE_API_URL`, enviando `Authorization: Bearer <JWT>` em toda chamada.

> **No ar:** https://guia-turista-inteligente.vercel.app (projeto `guia-turista-inteligente`,
> branch de produção `main`: cada merge na `main` publica de novo).
>
> **API ligada:** `VITE_API_URL=https://api-30b771-meu-projeto-73db.guaracloud.com/api/v1`
> (Production, Preview e Development). A origem da Vercel está no `CORS_ORIGINS` da API.

## 1. Projeto na Vercel
1. **Add New → Project** e importe o repositório do GitHub.
2. **Root Directory:** `frontend` (o `vercel.json` de lá define build `npm run build` e saída `dist`).
3. Framework detectado: **Vite**.

## 2. Variáveis de ambiente (Production)
| Variável | Valor |
|---|---|
| `VITE_API_URL` | `https://URL-DO-BACKEND-NA-GUARA/api/v1` |
| `VITE_GOOGLE_CLIENT_ID` | client ID do login Google (o mesmo `GOOGLE_CLIENT_ID` do backend) |

As variáveis `VITE_*` entram no build: depois de mudar alguma, faça **Redeploy**.

## 3. Ajustes fora da Vercel
- **Backend (Guara):** incluir a URL da Vercel em `CORS_ORIGINS`, por exemplo
  `["https://guia-turista-inteligente.vercel.app"]`. Sem isso o navegador bloqueia as chamadas.
- **Google Cloud Console → Credenciais → Client ID OAuth:** adicionar a URL da Vercel em
  **Origens JavaScript autorizadas**. Sem isso o botão do Google não abre.

## 4. Conferir
1. Abra a URL da Vercel, entre como visitante ou com Google.
2. Crie uma viagem e veja que ela aparece no histórico depois de recarregar a página.
3. No DevTools → Network, as chamadas vão para a URL da Guara com `Authorization: Bearer ...`
   e sem `X-User-Id`.
4. Clique em **Sair**: o front chama `POST /auth/logout`, e o token antigo passa a receber 401.
