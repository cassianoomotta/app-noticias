# Build Stage & Execution Stage
FROM python:3.11-slim

WORKDIR /app

# Instalar dependências de sistema para compilação se necessário
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copiar requirements e instalar dependências
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar código-fonte da aplicação
COPY . .

# Expor porta padrão (ajustável via variável de ambiente PORT)
ENV PORT=8000
EXPOSE 8000

# Healthcheck interno do contêiner
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -f http://localhost:${PORT}/health || exit 1

# Comando de inicialização
CMD uvicorn backend.main:app --host 0.0.0.0 --port ${PORT}
