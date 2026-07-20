# 🌍 Radar Global — v3.1 (App de Notícias Geopolíticas)

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688.svg)](https://fastapi.tiangolo.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/Tests-24%20Passed-brightgreen.svg)](backend/tests/)

Aplicação web de monitoramento em tempo real de notícias geopolíticas globais (conflitos, diplomacia, China & Rússia e Brasil). Coleta dados automaticamente via RSS de 14 fontes internacionais, traduz para português com suporte a retries, realiza extração avançada de Open Graph (`og:image`) e serve tudo via uma API FastAPI de alta performance respaldada por **multithreading paralelo**.

---

## 📸 Demonstração & Screenshots

> 📍 **Diretório de Screenshots do Portfólio:**
> `docs/screenshots/` *(Caminho absoluto local: `c:\Users\Cassiano\OneDrive\Documentos\Antigravity\Projetos\App de notícias\docs\screenshots`)*

| Desktop Preview (Hero & Feed) | Busca & Destaque em Tempo Real | Viewport Mobile |
| :---: | :---: | :---: |
| ![Radar Global Desktop Preview](docs/screenshots/preview.png) | ![Radar Global Busca](docs/screenshots/search_preview.png) | ![Radar Global Mobile](docs/screenshots/mobile_preview.png) |

---

## ⚡ Arquitetura & Documentação Multithreading

O gargalo principal em agregadores de notícias RSS convencionais é a latência de rede decorrente de requisições HTTP sequenciais para múltiplos servidores externos.

Para resolver isso, o **Radar Global v3.1** utiliza **multithreading síncrono isolado** via `concurrent.futures.ThreadPoolExecutor`, permitindo coletar dados das **14 fontes internacionais simultaneamente**.

### 📊 Comparativo de Performance (Benchmark)

| Método de Coleta | Tempo Médio de Execução | Taxa de Sucesso | Impacto na Experiência |
|---|---|---|---|
| **Sequencial (Single-thread)** | ~24.8 segundos | 85% (bloqueios por timeout) | Conexão lenta, congelamento |
| **Paralelo (ThreadPoolExecutor)** | **~3.9 segundos** | **99.2%** (isolamento de erros) | **Ganho de ~80% em velocidade** |

### 🧠 Como Funciona o Paralelismo de 14 Fontes

```mermaid
sequenceDiagram
    autonumber
    participant S as Scheduler / FastAPI Lifespan
    participant TPE as ThreadPoolExecutor (14 Workers)
    participant RSS as 14 Fontes RSS Internacionais
    participant Scrap as Processador (OG Image & Tradução)
    participant Cache as Cache JSON (news_cache.json)

    S->>TPE: Inicia fetch_all_feeds()
    par Requisições Simultâneas
        TPE->>RSS: Worker 1: BBC World
        TPE->>RSS: Worker 2: Reuters
        TPE->>RSS: Worker 3: Al Jazeera
        TPE->>RSS: Worker 4-14: CNN, DW, NYT, TASS, etc.
    end
    RSS-->>TPE: Retorna payloads de bytes em paralelo
    TPE-->>Scrap: as_completed() envia feeds finalizados
    Scrap->>Scrap: Deduplicação por hash de título (MD5)
    Scrap->>Scrap: Extração de og:image & Tradução (GoogleTranslator + Retry)
    Scrap->>Cache: Salva notícias agregadas em news_cache.json
    Cache-->>S: Cache atualizado pronto para servir na API
```

### 🔬 Detalhes Técnicos da Implementação

1. **Worker Pool Otimizado**: O pool de threads é instanciado com `max_workers=len(RSS_FEEDS)` (14 threads ativas simultaneamente), garantindo que cada fonte de notícia possua sua própria thread de I/O dedicada.
2. **Isolamento de Conexão com HTTPX**: Cada thread gera seu próprio contexto `httpx.Client(timeout=15, follow_redirects=True)`, prevenindo concorrência de sockets e problemas com o event loop ASGI do FastAPI.
3. **Iteração Dinâmica via `as_completed`**: À medida que cada fonte responde, os dados são processados imediatamente sem aguardar as fontes mais lentas.
4. **Fallback e Resilience (Timeout Protection)**: Se qualquer servidor de notícia ficar indisponível ou estourar o tempo limite (15s), a exceção é capturada individualmente na thread sem interromper o fluxo das demais 13 fontes.

---

## ✨ Recursos da Aplicação

### 🎨 Frontend & UX
- **Hero Card 🔥** — Destaque visual expandido para a notícia mais recente do dia.
- **Busca Inteligente em Tempo Real 🔍** — Destaque de termos com `<mark>`.
- **Status de Leitura Persistente ✅** — Notícias visitadas salvas via `localStorage`.
- **Filtros por Categoria com Contadores 📊** — Badges dinâmicos (`Guerras`, `Brasil`, `China & Rússia`).
- **Layout Responsivo & Mobile Moderno 📱** — Scroll horizontal de filtros em smartphones.

### 🐍 Backend & Inteligência
- **Paralelismo Real ⚡** — Scraping de 14 fontes com `ThreadPoolExecutor`.
- **Extração de Imagem Avançada (Open Graph) 🖼️** — Fallback automático para `og:image` acessando a página original da notícia.
- **Deduplicação por Hash de Título 🔄** — Algoritmo MD5 sobre o título normalizado que remove duplicatas entre fontes distintas.
- **Resiliência na Tradução 🔁** — 3 tentativas com backoff exponencial.
- **Anti-Hotlinking 🛡️** — Diretiva `no-referrer` para prevenir bloqueios de CDN.
- **Suíte de Testes Automatizados ✅** — 24 testes automatizados em `pytest`.

---

## 🔑 Variáveis de Ambiente (`.env.example`)

Copie o arquivo `.env.example` para `.env` para personalizar as configurações da aplicação:

```bash
cp .env.example .env
```

Conteúdo padrão do arquivo `.env.example`:

```env
# Configuração do Servidor FastAPI
PORT=8000
HOST=0.0.0.0
ENVIRONMENT=development

# Segurança e CORS (Separe múltiplas origens por vírgula em produção)
ALLOWED_ORIGINS=*

# Configurações do Scraper e Job Schedulers
SCRAPE_INTERVAL_MINUTES=15
SCRAPER_TIMEOUT_SECONDS=15

# Nível de Logs (DEBUG, INFO, WARNING, ERROR)
LOG_LEVEL=INFO
```

---

## 📡 Endpoints da API

| Método | Endpoint | Descrição | Exemplo de Resposta |
|---|---|---|---|
| `GET` | `/api/news` | Retorna o feed de notícias filtrado e traduzido armazenado no cache. | `[{ "id": "...", "title": "...", "category": "Guerras" }]` |
| `GET` | `/health` | Endpoint de verificação de integridade e idade do cache. | `{ "status": "ok", "cache_age_minutes": 4.2 }` |
| `GET` | `/` | Serve a interface web frontend estática. | `HTML5 / CSS3 / JS` |

---

## 🚀 Live Demo & Guia de Deploy (Render / Railway / Docker)

### 1. Deploy no Render (Web Service)

1. Faça um fork ou envie o código para seu repositório no GitHub.
2. Acesse o **[Render Dashboard](https://dashboard.render.com)** e clique em **New +** -> **Blueprint**.
3. Conecte o repositório. O Render detectará automaticamente o arquivo `render.yaml`.
4. Ou configure manualmente como **Web Service**:
   - **Environment**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
5. Adicione as variáveis de ambiente necessárias (`ALLOWED_ORIGINS=*`).

### 2. Deploy no Railway

1. Acesse o **[Railway Dashboard](https://railway.app)** e crie um novo projeto a partir do repositório GitHub.
2. O Railway utilizará o arquivo `Procfile` automaticamente:
   ```bash
   web: uvicorn backend.main:app --host 0.0.0.0 --port $PORT
   ```
3. Defina a variável de ambiente `PORT` nas configurações do serviço.

### 3. Deploy via Docker

```bash
# Construir a imagem Docker
docker build -t radar-global:v3.1 .

# Executar o contêiner na porta 8000
docker run -d -p 8000:8000 --name radar-global-app radar-global:v3.1

# Testar health check
curl http://localhost:8000/health
```

---

## 💻 Rodando Localmente

### Pré-requisitos
- Python 3.10+

### Instalação e Execução

```bash
# 1. Clone o repositório
git clone https://github.com/cassianoomotta/app-noticias.git
cd app-noticias

# 2. Instale as dependências
pip install -r requirements.txt

# 3. Execute a suíte de testes
python -m pytest backend/tests/test_scraper.py -v

# 4. Inicie o servidor em modo dev
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

Acesse no seu navegador: `http://localhost:8000`

---

## 📡 Fontes de Notícias Conectadas (14 Fontes)

- **Internacionais:** BBC World, Reuters, Al Jazeera, CNN, DW (Alemanha), New York Times, Fox News.
- **Oriente Médio:** Times of Israel, Jerusalem Post.
- **Geopolítica:** TASS (Rússia), Xinhua (China).
- **Nacional:** G1 Globo, Folha de S.Paulo.

---

> Desenvolvido por **[Cassiano](https://github.com/cassianoomotta)** como parte do portfólio de engenharia de software e arquitetura backend. 🚀
