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
from scraper import fetch_and_process_news, get_radar_focus  # type: ignore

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
    attempted_at = datetime.now(timezone.utc).isoformat()
    generated_at = attempted_at if articles else None
    using_previous_feed = not articles and bool(existing)

    if using_previous_feed:
        log.warning("Nenhum artigo coletado nesta rodada; mantendo cache anterior.")
        articles = existing
        for article in articles:
            if 'iran_conflict' not in article:
                original = article.get('originals') or article
                article['iran_conflict'], article['brazil_impacts'] = get_radar_focus(
                    original.get('title') or '', original.get('summary') or '',
                )
        try:
            with open(META_PATH, 'r', encoding='utf-8') as f:
                generated_at = (json.load(f) or {}).get('generated_at')
        except (OSError, ValueError, AttributeError):
            log.warning("Horário da coleta anterior indisponível.")

    with open(NEWS_CACHE_PATH, 'w', encoding='utf-8') as f:
        json.dump(articles, f, ensure_ascii=False, indent=2)

    with open(DATA_JS_PATH, 'w', encoding='utf-8') as f:
        f.write(f"// Auto-gerado em {attempted_at}\n")
        f.write(f"const CACHED_NEWS = {json.dumps(articles, ensure_ascii=False)};\n")

    with open(META_PATH, 'w', encoding='utf-8') as f:
        json.dump({
            'generated_at': generated_at,
            'attempted_at': attempted_at,
            'using_previous_feed': using_previous_feed,
            'total': len(articles),
        }, f, ensure_ascii=False, indent=2)

    log.info(f"Build estático concluído: {len(articles)} artigos salvos em {FRONTEND_DIR}")
    return len(articles)


if __name__ == '__main__':
    build_static_files()
