# pyright: reportMissingImports=false
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import logging
import re
import threading
import time
import unicodedata
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone, timedelta

import httpx          # type: ignore
import feedparser     # type: ignore
from deep_translator import GoogleTranslator, MyMemoryTranslator  # type: ignore
from bs4 import BeautifulSoup  # type: ignore

# ── Logging estruturado ──────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s — %(message)s',
    datefmt='%Y-%m-%dT%H:%M:%S'
)
log = logging.getLogger('radar_global.scraper')


# ── Fontes RSS ───────────────────────────────────────────────────────────────
RSS_FEEDS = {
    "BBC World":               "http://feeds.bbci.co.uk/news/world/rss.xml",
    "The Guardian":            "https://www.theguardian.com/world/rss",
    "France 24":               "https://www.france24.com/en/rss",
    "Al Jazeera":              "https://www.aljazeera.com/xml/rss/all.xml",
    "CNN":                     "http://rss.cnn.com/rss/edition.rss",
    "DW (Germany)":            "https://rss.dw.com/rdf/rss-en-all",
    "Times of Israel":         "https://www.timesofisrael.com/feed/",
    "Jerusalem Post":          "https://www.jpost.com/rss/rssfeedsfrontpage.aspx",
    "New York Times":          "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
    "Fox News":                "http://feeds.foxnews.com/foxnews/world",
    "TASS (Rússia)":           "https://tass.com/rss/v2.xml",
    "SCMP (China)":            "https://www.scmp.com/rss/91/feed",
    "G1 (Brasil)":             "https://g1.globo.com/rss/g1/mundo/",
    "Folha de S.Paulo":        "https://feeds.folha.uol.com.br/mundo/rss091.xml",
}

PT_SOURCES = {"G1 (Brasil)", "Folha de S.Paulo"}

FALLBACK_IMAGES = {
    "Guerras": "https://images.unsplash.com/photo-1579548122080-c35fd6820ecb?auto=format&fit=crop&w=800&q=80",
    "Brasil": "https://images.unsplash.com/photo-1483729558449-99ef09a8c325?auto=format&fit=crop&w=800&q=80",
    "ChinaRussia": "https://images.unsplash.com/photo-1541888081622-4a00cb9dc49b?auto=format&fit=crop&w=800&q=80",
    "default": "https://images.unsplash.com/photo-1521295121783-8a321d551ad2?auto=format&fit=crop&w=800&q=80",
}

IRAN_TERMS = ("iran", "iranian", "iranians", "iraniano", "iraniana", "iranianos", "iranianas",
              "tehran", "teera", "khamenei", "ormuz", "hormuz", "persian gulf", "golfo persico")
CONFLICT_TERMS = ("guerra", "war", "ataque", "ataques", "attack", "attacks", "conflito", "conflict",
                  "bloqueio", "blockade", "sanção", "sanções", "sanctions", "cessar-fogo", "ceasefire",
                  "trégua", "truce", "peace talks", "negociações", "negotiations", "mísseis", "missiles",
                  "bombardeio", "bombing", "airstrike", "airstrikes", "military", "militar", "diplomacia")
BRAZIL_TERMS = ("brasil", "brazil", "brasilia", "lula", "brasileiro", "brasileira", "brasileiros",
                "brasileiras", "brazilian", "brazilians", "itamaraty")
CONFLICT_ACTORS = (
    *IRAN_TERMS, *BRAZIL_TERMS, "eua", "usa", "united states", "estados unidos", "pentagono", "pentagon",
    "israel", "israeli", "israelense", "israelenses", "gaza", "palestina", "palestine", "palestinian", "hamas", "idf", "fdi",
    "hezbollah", "libano", "lebanon", "lebanese", "yemen", "iemen", "houthi", "houthis", "red sea", "mar vermelho",
    "russia", "russian", "russo", "russa", "russos", "russas", "ucrania", "ukraine", "ukrainian", "ucranianos", "kyiv", "kiev", "putin",
    "china", "chinese", "taiwan", "beijing", "pequim", "nato", "otan", "siria", "syria", "sudan", "groenlandia", "greenland",
    "paquistao", "pakistan", "afeganistao", "afghanistan", "armenia", "azerbaijao", "azerbaijan", "arabia saudita", "saudi arabia",
)
ARMED_CONTEXT = (
    "guerra", "war", "conflito armado", "armed conflict", "conflito", "conflict", "cessar-fogo", "ceasefire", "trégua", "truce",
    "bombardeio", "bombardeios", "bombing", "airstrike", "airstrikes", "ataque aereo", "ataques aereos", "air strikes",
    "shelling", "artillery", "artilharia", "projétil", "projéteis", "projectile", "projectiles", "soldados russos", "russian soldiers",
    "míssil", "mísseis", "missile", "missiles", "ataque com drones", "drone attack", "drone strike", "drone strikes",
    "drones militares", "drones russos", "russian drones", "jet-powered drones", "deadly strike", "ataque mortal",
    "reforço militar", "military buildup", "military reinforcements",
    "exercícios militares", "military exercises", "deploy troops", "troop deployment", "envio de tropas", "enviara tropas",
    "linha de frente", "front line", "front-line", "frontline", "battlefield", "campo de batalha", "combates", "fighting",
    "força de estabilização", "stabilization force", "desarmamento", "desarmar", "disarmament", "disarm", "disarming",
    "bloqueio naval", "naval blockade", "sanções", "sanctions", "peace talks", "negociações de paz",
)
FIGURATIVE_WARS = re.compile(
    r"\b(?:guerra (?:comercial|de precos|tecnologica|dos chips|dos semicondutores|de semicondutores|as drogas|de palavras)|"
    r"(?:trade|chip|semiconductor|price|turf|culture|tech) wars?|war (?:on drugs|of words))\b"
)
COMBAT_ACTION = re.compile(
    r"\b(?:iran|israel|russia|ucrania|ukraine|hezbollah|houthis|eua)\s+"
    r"(?:(?:lanca|lancou|launches|launched)\s+(?:(?:um|a|an|novo|new)\s+)?(?:ataques?|attacks?|missiles?|misseis)|"
    r"(?:strikes?|bombs?|bombardeia|ataca)(?=\s|$))|"
    r"\b(?:ataques? (?:russos?|israelenses?|iranianos?)|(?:russian|israeli|iranian) (?:attacks?|strikes?))\b"
)
IMPACT_TERMS = {
    "Petróleo e combustíveis": ("petróleo", "oil", "crude", "brent", "diesel", "gasolina", "combustível", "fuel"),
    "Frete e rotas comerciais": ("frete", "shipping", "petroleiros", "tankers", "rota marítima", "shipping lane", "tráfego comercial"),
    "Fertilizantes e agro": ("fertilizante", "fertilizantes", "fertilizer", "fertilizers", "ureia", "urea"),
    "Comércio e sanções": ("comércio", "trade", "exportação", "exportações", "exports", "importação", "imports", "sanções", "sanctions"),
    "Diplomacia": ("itamaraty", "diplomacia", "diplomacy", "embaixada", "embassy"),
}
OBSERVED_TERMS = ("subiu", "subiram", "caiu", "caíram", "foi suspensa", "foram suspensas",
                  "interrompeu", "já registrou", "rose", "fell", "was suspended", "were suspended")
POSSIBLE_TERMS = ("pode", "podem", "poderia", "risco", "riscos", "projeção", "may", "could", "might", "risk", "forecast")


def normalize_text(text: str) -> str:
    text = re.sub(r"\birã\b", "iran", unicodedata.normalize("NFC", text), flags=re.IGNORECASE)
    return "".join(char for char in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(char))


def contains_terms(normalized: str, terms) -> bool:
    return any(re.search(r"(?<!\w)" + re.escape(normalize_text(term)) + r"(?!\w)", normalized) for term in terms)


def editorial_passages(title: str, summary: str) -> list[str]:
    # O começo do RSS descreve a matéria. Listas de outros links costumam vir depois.
    lead = re.sub(r"\bu\.s\.", "EUA", summary[:650], flags=re.IGNORECASE)
    return [normalize_text(text) for text in (title, *re.split(r"[.!?]\s+|\n", lead, maxsplit=2)[:2]) if text.strip()]


def is_conflict_passage(text: str) -> bool:
    if not contains_terms(text, CONFLICT_ACTORS):
        return False
    if contains_terms(FIGURATIVE_WARS.sub("", text), ARMED_CONTEXT) or COMBAT_ACTION.search(text):
        return True
    if contains_terms(text, ("hormuz", "ormuz")) and any(contains_terms(text, terms) for terms in IMPACT_TERMS.values()):
        return True
    return contains_terms(text, IRAN_TERMS) and contains_terms(text, (
        "negociacoes", "negotiations", "bloqueio", "blockade", "nuclear talks", "negociacao nuclear",
    ))


def get_radar_focus(title: str, summary: str) -> tuple[bool, list[dict]]:
    passages = editorial_passages(title, summary)
    if not any(contains_terms(text, IRAN_TERMS) and is_conflict_passage(text) for text in passages):
        return False, []

    impacts: dict[str, str] = {}
    for sentence in passages:
        if not (contains_terms(sentence, (*IRAN_TERMS, *BRAZIL_TERMS)) or is_conflict_passage(sentence)):
            continue
        for topic, terms in IMPACT_TERMS.items():
            if not contains_terms(sentence, terms):
                continue
            if (contains_terms(sentence, BRAZIL_TERMS) and contains_terms(sentence, IRAN_TERMS)
                    and contains_terms(sentence, CONFLICT_TERMS) and contains_terms(sentence, OBSERVED_TERMS)
                    and not contains_terms(sentence, POSSIBLE_TERMS)):
                impacts[topic] = "reported"
            else:
                impacts.setdefault(topic, "monitor")
    return True, [{"topic": topic, "status": status} for topic, status in impacts.items()]


def radar_topics(title: str, summary: str) -> dict:
    iran_conflict, brazil_impacts = get_radar_focus(title, summary)
    brazil_relevant = bool(brazil_impacts) or any(
        contains_terms(text, BRAZIL_TERMS) and is_conflict_passage(text)
        for text in editorial_passages(title, summary)
    )
    return {"iran_conflict": iran_conflict, "brazil_impacts": brazil_impacts, "brazil_relevant": brazil_relevant}


def summary_excerpt(text: str) -> str:
    text = " ".join(text.split())
    encoded = text.encode("utf-8")
    if len(encoded) <= 480:
        return text
    prefix = encoded[:477].decode("utf-8", errors="ignore")
    return prefix.rsplit(" ", 1)[0].rstrip(" .,;:") + "…"


# ── Utilitários ──────────────────────────────────────────────────────────────
def clean_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    return BeautifulSoup(raw_html, "html.parser").get_text()


def extract_image_url(entry) -> str:
    if hasattr(entry, 'media_thumbnail') and entry.media_thumbnail:
        return entry.media_thumbnail[0].get('url', '')

    for enc in getattr(entry, 'enclosures', []):
        if enc.get('type', '').startswith('image/'):
            return enc.get('url', '')

    raw = entry.get('summary', '') or ''
    if not raw and hasattr(entry, 'content') and entry.content:
        raw = entry.content[0].get('value', '')
    # Limpeza final se a URL contiver parâmetros que quebrem na renderização
    img_url = ''
    if raw:
        soup = BeautifulSoup(raw, 'html.parser')
        img = soup.find('img')
        if img and img.get('src') and img['src'].startswith('http'):
            img_url = img['src']

    return img_url

def fetch_og_image(url: str) -> str:
    """Acessa a URL da notícia e tenta extrair a imagem do Open Graph (og:image)."""
    try:
        with httpx.Client(timeout=4, follow_redirects=True, headers={"User-Agent": "RadarGlobal/3.1"}) as client:
            resp = client.get(url)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.content, 'html.parser')
                meta = soup.find('meta', property='og:image')
                if meta and meta.get('content') and meta['content'].startswith('http'):
                    return meta['content']
    except Exception as e:
        log.debug(f"Erro ao buscar og:image para {url}: {e}")
    return ''


def is_relevant(title: str, summary: str) -> bool:
    return any(is_conflict_passage(text) for text in editorial_passages(title, summary))


def title_hash(title: str) -> str:
    """Hash do título normalizado — detecta duplicatas entre fontes diferentes."""
    normalized = ''.join(c for c in title.lower() if c.isalnum())
    return hashlib.md5(normalized.encode()).hexdigest()


BATCH_SEPARATOR = "\n[[RG_SEP]]\n"
MAX_BATCH_ITEMS = 8
MAX_BATCH_CHARS = 3000
MYMEMORY_URL = "https://api.mymemory.translated.net/get"
FALLBACK_TIME_BUDGET_SECONDS = 25.0


class _TranslationSession:
    """Traduz localmente por campo, com serviços existentes como contingência."""

    def __init__(self):
        self.google_blocked = False
        self.mymemory_blocked = False
        self._lock = threading.Lock()

    def _translate_google_chunk(self, chunk: list[str]) -> list[str] | None:
        if self.google_blocked or not chunk:
            return None
        try:
            joined = BATCH_SEPARATOR.join(chunk)
            translated = GoogleTranslator(source='auto', target='pt').translate(joined)
            if not translated:
                return None
            parts = [p.strip() for p in translated.split("[[RG_SEP]]")]
            if len(parts) == len(chunk):
                return parts
            log.debug("Separador de lote divergiu (%d vs %d); usando fallback.", len(parts), len(chunk))
            return None
        except Exception as e:
            self.google_blocked = True
            log.warning(f"Google Translate bloqueado nesta rodada ({e}). Ativando fallback.")
            return None

    def _translate_mymemory(self, text: str) -> str:
        with self._lock:
            if self.mymemory_blocked or not text or len(text.encode("utf-8")) > 500:
                return text
        try:
            resp = httpx.get(
                MYMEMORY_URL,
                params={"q": text, "langpair": "en|pt-BR"},
                timeout=4,
            )
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}")
            data = resp.json()
            result = (data.get("responseData") or {}).get("translatedText") or ""
            if data.get("responseStatus") != 200 or not result or "MYMEMORY WARNING" in result.upper():
                with self._lock:
                    if not self.mymemory_blocked:
                        self.mymemory_blocked = True
                        log.warning("MyMemory atingiu o limite nesta rodada. Mantendo original restante.")
                return text
            return result
        except Exception as e:
            with self._lock:
                if not self.mymemory_blocked:
                    self.mymemory_blocked = True
                    log.warning(f"MyMemory indisponível nesta rodada ({e}). Mantendo original restante.")
            return text

    def translate_many(self, texts: list[str]) -> list[str]:
        if not texts:
            return []

        results = list(texts)
        pending_indices = [i for i, t in enumerate(texts) if t and t.strip()]
        try:
            from argostranslate.translate import get_translation_from_codes  # type: ignore

            translator = get_translation_from_codes("en", "pt")
        except ImportError:
            translator = None
        except Exception as exc:
            log.warning("Modelo local de tradução indisponível: %s", exc)
            translator = None

        if translator:
            translated_count = 0
            for index in pending_indices:
                try:
                    translated = translator.translate(texts[index]).strip()
                    if translated:
                        results[index] = translated
                        translated_count += translated != texts[index]
                except Exception as exc:
                    log.warning("Modelo local interrompeu a tradução: %s", exc)
                    break
            log.info("Tradução local: %s de %s campos traduzidos", translated_count, len(pending_indices))
            pending_indices = [index for index in pending_indices if results[index] == texts[index]]

        fallback_indices: list[int] = []

        idx = 0
        while idx < len(pending_indices) and not self.google_blocked:
            chunk_indices: list[int] = []
            chunk_texts: list[str] = []
            char_count = 0

            while idx < len(pending_indices) and len(chunk_texts) < MAX_BATCH_ITEMS:
                item_idx = pending_indices[idx]
                item_text = texts[item_idx].replace("[[RG_SEP]]", " ")
                if chunk_texts and char_count + len(item_text) > MAX_BATCH_CHARS:
                    break
                chunk_indices.append(item_idx)
                chunk_texts.append(item_text)
                char_count += len(item_text) + len(BATCH_SEPARATOR)
                idx += 1

            translated_chunk = self._translate_google_chunk(chunk_texts)
            if translated_chunk:
                for orig_i, trans_text in zip(chunk_indices, translated_chunk):
                    results[orig_i] = trans_text
                time.sleep(0.25)
            else:
                fallback_indices.extend(chunk_indices)

        if self.google_blocked and idx < len(pending_indices):
            fallback_indices.extend(pending_indices[idx:])

        if fallback_indices and not self.mymemory_blocked:
            started_at = time.monotonic()
            with ThreadPoolExecutor(max_workers=8) as executor:
                futures = {}
                for orig_i in fallback_indices:
                    if self.mymemory_blocked or (time.monotonic() - started_at) > FALLBACK_TIME_BUDGET_SECONDS:
                        break
                    futures[executor.submit(self._translate_mymemory, texts[orig_i])] = orig_i
                for future in as_completed(futures):
                    orig_i = futures[future]
                    try:
                        results[orig_i] = future.result()
                    except Exception:
                        pass

        return results


def translate_to_pt(text: str, retries: int = 2) -> str:
    """Traduz texto unitário para pt-BR com fallback rápido para MyMemory."""
    if not text:
        return ""
    for attempt in range(retries):
        try:
            result = GoogleTranslator(source='auto', target='pt').translate(text)
            return result if result is not None else text
        except Exception as e:
            if attempt + 1 < retries:
                log.warning(f"Erro na tradução Google (tentativa {attempt + 1}/{retries}): {e}")
                time.sleep(1)
            else:
                log.warning(f"Google Translate indisponível ({e}). Tentando MyMemory...")
    try:
        res = MyMemoryTranslator(source='en-GB', target='pt-BR').translate(text[:480])
        if res and "MYMEMORY WARNING" not in res.upper():
            return res
    except Exception as e:
        log.warning(f"MyMemory falhou: {e}")
    return text


def parse_published_to_iso(published_str: str) -> str:
    if not published_str:
        return ""
    try:
        dt = parsedate_to_datetime(published_str)
        return dt.isoformat()
    except Exception:
        return published_str


def get_category_and_tags(translated_text: str, is_recent: bool):
    text = normalize_text(translated_text)
    category = "Outros"
    tags = ["mundo"]

    if is_recent:
        tags.append("urgente")

    if contains_terms(text, CONFLICT_TERMS) and contains_terms(text, (
        *IRAN_TERMS, "israel", "gaza", "palestina", "palestine", "hamas", "eua", "estados unidos", "united states", "u.s."
    )):
        category = "Guerras"
        tags.append("guerra")

    if contains_terms(text, (*BRAZIL_TERMS, "bolsonaro")):
        category = "Brasil"
        tags.append("brasil")

    if contains_terms(text, (
        "china", "pequim", "beijing", "russia",
        "moscou", "moscow", "putin", "xi jinping"
    )):
        if category == "Brasil":
            category = "Brasil, ChinaRussia"
        elif category == "Outros":
            category = "ChinaRussia"

    if contains_terms(text, ("ataque", "attack", "morte", "sanção", "crise", "crisis", "tensão", "ameaça", "conflito", "war")):
        tags.append("crise")
    elif contains_terms(text, ("paz", "peace", "acordo", "deal", "trégua", "diplomacia", "negociação", "cooperação")):
        tags.append("diplomacia")

    return category, list(set(tags))


# ── Fetch paralelo (síncrono com threads — sem asyncio) ──────────────────────
def fetch_feed_bytes(source_name: str, url: str) -> tuple[str, bytes | None]:
    """Baixa um feed RSS de forma síncrona (thread-safe, sem asyncio)."""
    try:
        with httpx.Client(timeout=15, follow_redirects=True,
                          headers={"User-Agent": "RadarGlobal/3.1"}) as client:
            resp = client.get(url)
            if resp.status_code == 200:
                log.info(f"Feed recebido: {source_name}")
                return source_name, resp.content
            log.warning(f"Feed {source_name} retornou HTTP {resp.status_code}")
    except Exception as e:
        log.warning(f"Erro ao baixar feed {source_name}: {e}")
    return source_name, None


def fetch_all_feeds() -> dict[str, bytes]:
    """Baixa todos os feeds em paralelo via ThreadPoolExecutor (sem asyncio)."""
    results: dict[str, bytes] = {}
    with ThreadPoolExecutor(max_workers=len(RSS_FEEDS)) as executor:
        futures = {executor.submit(fetch_feed_bytes, name, url): name
                   for name, url in RSS_FEEDS.items()}
        for future in as_completed(futures):
            source_name, content = future.result()
            if content:
                results[source_name] = content
    return results


def _is_recent_article(published_iso: str) -> bool:
    if not published_iso:
        return False
    try:
        pub_dt = datetime.fromisoformat(published_iso)
        if pub_dt.tzinfo is None:
            pub_dt = pub_dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - pub_dt) < timedelta(hours=2)
    except Exception:
        return False


def _fallback_image_for(category: str) -> str:
    if "Brasil" in category:
        return FALLBACK_IMAGES["Brasil"]
    return FALLBACK_IMAGES.get(category, FALLBACK_IMAGES["default"])


# ── Entry point principal ─────────────────────────────────────────────────────
def fetch_and_process_news(existing_articles: list[dict] | None = None) -> list[dict]:
    """Busca feeds em paralelo, reutiliza cache conhecido, traduz em lote e retorna artigos."""
    log.info("Iniciando busca paralela de notícias RSS (threads)...")

    existing_by_link = {
        art.get("link"): art
        for art in (existing_articles or [])
        if art.get("link") and art.get("title")
    }

    feeds_content = fetch_all_feeds()
    log.info(f"Feeds baixados: {len(feeds_content)}/{len(RSS_FEEDS)}")

    candidates: list[dict] = []
    seen_links: set[str] = set()
    seen_title_hashes: set[str] = set()

    for source_name, content in feeds_content.items():
        try:
            feed = feedparser.parse(content)
            for entry in feed.entries[:15]:
                title = entry.get('title', '')
                summary = clean_html(entry.get('summary', ''))
                link = entry.get('link', '')
                published_raw = entry.get('published', '')

                if link in seen_links:
                    continue

                t_hash = title_hash(title)
                if t_hash in seen_title_hashes:
                    continue

                if not is_relevant(title, summary):
                    continue

                seen_links.add(link)
                seen_title_hashes.add(t_hash)

                published_iso = parse_published_to_iso(published_raw)
                cached = existing_by_link.get(link)

                candidates.append({
                    "id": link,
                    "source": source_name,
                    "link": link,
                    "published": published_iso,
                    "is_recent": _is_recent_article(published_iso),
                    "raw_title": title,
                    "raw_summary": summary,
                    "cached": cached,
                    "rss_image": extract_image_url(entry),
                })
        except Exception as e:
            log.error(f"Erro ao processar feed {source_name}: {e}")

    # 1. Reusa somente traduções prontas. Campos pendentes voltam à fila a cada coleta.
    translation_queue: list[tuple[dict, str, str]] = []
    for item in candidates:
        cached = item["cached"] or {}
        originals = {"title": item["raw_title"], "summary": summary_excerpt(item["raw_summary"])}
        item["originals"] = originals
        item["translated"] = originals.copy()
        item["translation_pending"] = []
        if item["source"] in PT_SOURCES:
            continue

        for field, original in originals.items():
            if not original.strip():
                continue
            cached_text = cached.get(field) or ""
            previous_original = (cached.get("originals") or {}).get(field)
            cached_normalized = normalize_text(cached_text).strip()
            raw_normalized = normalize_text(item[f"raw_{field}"]).strip()
            cached_is_original = cached_normalized in {normalize_text(original).strip(), raw_normalized}
            if field == "summary" and len(cached_normalized) >= 60:
                cached_is_original |= raw_normalized.startswith(cached_normalized.rstrip("… "))
            if (cached_text and not cached_is_original and field not in cached.get("translation_pending", [])
                    and (previous_original is None or previous_original == original)):
                item["translated"][field] = cached_text
            else:
                translation_queue.append((item, field, original))

    if translation_queue:
        log.info("Traduzindo %s títulos e resumos pendentes", len(translation_queue))
        translated_fields = _TranslationSession().translate_many([original for _, _, original in translation_queue])
        for (item, field, original), translated in zip(translation_queue, translated_fields):
            if translated and normalize_text(translated).strip() != normalize_text(original).strip():
                item["translated"][field] = translated
            else:
                item["translation_pending"].append(field)

    # 2. Busca og:image em paralelo apenas para artigos novos sem imagem no RSS
    og_targets: dict[int, str] = {}
    for i, item in enumerate(candidates):
        if item["cached"] and item["cached"].get("image_url"):
            continue
        if not item["rss_image"] and item["link"]:
            og_targets[i] = item["link"]

    og_images: dict[int, str] = {}
    if og_targets:
        log.info(f"Buscando og:image em paralelo para {len(og_targets)} artigos...")
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = {executor.submit(fetch_og_image, url): idx for idx, url in og_targets.items()}
            for future in as_completed(futures):
                idx = futures[future]
                try:
                    og_images[idx] = future.result() or ""
                except Exception:
                    og_images[idx] = ""

    # 3. Monta payload final
    processed_news: list[dict] = []
    for i, item in enumerate(candidates):
        cached = item["cached"]
        final_title = item["translated"]["title"]
        final_summary = item["translated"]["summary"]
        img_url = (cached or {}).get("image_url") or item["rss_image"] or og_images.get(i, "")
        combined = f"{item['raw_title']} {item['originals']['summary']} {final_title} {final_summary}"
        category, tags = get_category_and_tags(combined, item["is_recent"])
        topics = radar_topics(item["raw_title"], item["raw_summary"])

        if not img_url:
            img_url = _fallback_image_for(category)

        processed_news.append({
            "id": item["id"],
            "title": final_title,
            "summary": final_summary,
            "source": item["source"],
            "published": item["published"],
            "tags": tags,
            "category": category,
            "link": item["link"],
            "image_url": img_url,
            **topics,
            "originals": item["originals"] if item["source"] not in PT_SOURCES else None,
            "translation_pending": item["translation_pending"],
        })

    log.info(f"Busca finalizada. Total de artigos relevantes: {len(processed_news)}")
    return processed_news
