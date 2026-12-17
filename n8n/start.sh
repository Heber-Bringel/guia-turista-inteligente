#!/bin/sh
# Adapta o ambiente da plataforma ao n8n e sobe o servidor.
set -e

# A Guara injeta PORT com a porta configurada no serviço; o n8n escuta em N8N_PORT.
if [ -n "$PORT" ]; then
  export N8N_PORT="$PORT"
fi

# Aceita a URL do Postgres num único valor (N8N_DATABASE_URL ou DATABASE_URL),
# como o painel mostra, e separa nas variáveis DB_POSTGRESDB_* que o n8n entende.
URL_BANCO="${N8N_DATABASE_URL:-$DATABASE_URL}"
if [ -n "$URL_BANCO" ] && [ -z "$DB_POSTGRESDB_HOST" ]; then
  # Captura antes do eval: assim um valor inválido derruba o boot (set -e) com uma mensagem clara,
  # em vez de o n8n cair para localhost:5432.
  VARS_BANCO="$(node -e '
    let u;
    try {
      u = new URL(process.argv[1].replace(/^postgres(ql)?(\+\w+)?:/, "postgres:"));
    } catch {
      console.error("ERRO: N8N_DATABASE_URL não é uma URL válida (esperado postgresql://usuario:senha@host:5432/banco).");
      process.exit(1);
    }
    const q = (v) => "\x27" + String(v).replace(/\x27/g, "\x27\\\x27\x27") + "\x27";
    console.log("export DB_POSTGRESDB_HOST=" + q(u.hostname));
    console.log("export DB_POSTGRESDB_PORT=" + q(u.port || "5432"));
    console.log("export DB_POSTGRESDB_DATABASE=" + q(decodeURIComponent(u.pathname.slice(1))));
    console.log("export DB_POSTGRESDB_USER=" + q(decodeURIComponent(u.username)));
    console.log("export DB_POSTGRESDB_PASSWORD=" + q(decodeURIComponent(u.password)));
    if (/sslmode=(require|verify)/.test(u.search)) console.log("export DB_POSTGRESDB_SSL_ENABLED=true");
  ' "$URL_BANCO")"
  eval "$VARS_BANCO"
fi

# Sem chave fixa o n8n gera uma nova a cada container e as credenciais salvas deixam de abrir.
if [ -z "$N8N_ENCRYPTION_KEY" ]; then
  echo "ERRO: defina N8N_ENCRYPTION_KEY (segredo longo e aleatório) nas variáveis do serviço." >&2
  exit 1
fi

# Com argumentos, roda um comando da CLI no mesmo ambiente (ex.: /start.sh list:workflow).
if [ "$#" -gt 0 ]; then
  exec n8n "$@"
fi

# Primeiro boot (banco sem workflows): importa os 4 workflows do repositório, ainda desativados.
# Depois disso o banco manda; reimportar a cada deploy apagaria as credenciais ligadas aos nós.
if [ "${N8N_IMPORTAR_WORKFLOWS:-true}" = "true" ]; then
  # Só importa se a listagem funcionou E veio vazia: uma falha de conexão não pode gerar duplicatas.
  if LISTA="$(n8n list:workflow 2>/dev/null)"; then
    # A saída traz uma linha "id|nome" por workflow, misturada a avisos do n8n.
    if ! printf '%s\n' "$LISTA" | grep -q '^[A-Za-z0-9]\{8,\}|'; then
      echo "Banco sem workflows: importando /workflows"
      # Um arquivo por vez: importados juntos, workflows com a mesma tag tentam criá-la duas vezes.
      for arquivo in /workflows/*.json; do
        n8n import:workflow --input="$arquivo" >/dev/null 2>&1 \
          && echo "Importado: $(basename "$arquivo")" \
          || echo "Aviso: falha ao importar $(basename "$arquivo"); importe pelo painel." >&2
      done
    fi
  else
    echo "Aviso: não consegui listar os workflows; pulando a importação automática." >&2
  fi
fi

exec /docker-entrypoint.sh start
