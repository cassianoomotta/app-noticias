"""Gera arquivos estáticos de notícias em frontend/ para deploy no GitHub Pages."""

from datetime import datetime, timezone
import json
import logging
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, '..', 'frontend'))
NEWS_CACHE_PATH = os.path.join(FRONTEND_DIR, 'news_cache.json')
DATA_JS_PATH = os.path.join(FRONTEND_DIR, 'data.js')
META_PATH = os.path.join(FRONTEND_DIR, 'meta.json')

sys.path.insert(0, BASE_DIR)
from scraper import fetch_and_process_news  # type: ignore

log = logging.getLogger('radar_global.build_static')


def load_existing_cache(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception as e:
        log.warning(f"Falha ao ler cache existente ({path}): {e}")
        return []


def build_static_files() -> int:
    """Coleta notícias e atualiza news_cache.json, data.js e meta.json no frontend."""
    existing = load_existing_cache(NEWS_CACHE_PATH)
    articles = fetch_and_process_news(existing_articles=existing)

    if not articles and existing:
        log.warning("Nenhum artigo coletado nesta rodada; mantendo cache anterior.")
        articles = existing

    generated_at = datetime.now(timezone.utc).isoformat()

    with open(NEWS_CACHE_PATH, 'w', encoding='utf-8') as f:
        json.dump(articles, f, ensure_ascii=False, indent=2)

    with open(DATA_JS_PATH, 'w', encoding='utf-8') as f:
        f.write(f"// Auto-gerado em {generated_at}\n")
        f.write(f"const CACHED_NEWS = {json.dumps(articles, ensure_ascii=False)};\n")

    with open(META_PATH, 'w', encoding='utf-8') as f:
        json.dump({'generated_at': generated_at, 'total': len(articles)}, f, ensure_ascii=False, indent=2)

    log.info(f"Build estático concluído: {len(articles)} artigos salvos em {FRONTEND_DIR}")
    return len(articles)


if __name__ == '__main__':
    build_static_files()
