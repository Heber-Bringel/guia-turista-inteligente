# Imagem do n8n para a Guara Cloud (ou qualquer host de containers).
# Os dados (workflows, credenciais, usuários) ficam no PostgreSQL, então o container pode ser recriado sem perder nada.
FROM n8nio/n8n:2.49.9

USER root
COPY workflows /workflows
COPY start.sh /start.sh
RUN chmod 755 /start.sh && chown -R node:node /workflows
USER node

ENV N8N_PORT=5678 \
    GENERIC_TIMEZONE=America/Fortaleza \
    TZ=America/Fortaleza \
    DB_TYPE=postgresdb \
    DB_TABLE_PREFIX=n8n_ \
    N8N_PROXY_HOPS=1 \
    N8N_BLOCK_ENV_ACCESS_IN_NODE=false \
    N8N_DIAGNOSTICS_ENABLED=false \
    N8N_PERSONALIZATION_ENABLED=false \
    N8N_RUNNERS_ENABLED=true

EXPOSE 5678

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD wget -q -O /dev/null "http://127.0.0.1:${PORT:-$N8N_PORT}/healthz" || exit 1

ENTRYPOINT ["tini", "--", "/start.sh"]
