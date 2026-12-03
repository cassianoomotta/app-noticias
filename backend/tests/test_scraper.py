"""
Testes básicos do Radar Global — backend
Execute com: python -m pytest tests/test_scraper.py -v
"""
import sys
import os

# Garante que o módulo scraper seja encontrado
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from scraper import (
    clean_html,
    is_relevant,
    title_hash,
    parse_published_to_iso,
    get_category_and_tags,
    _TranslationSession,
    fetch_and_process_news,
)


# ── clean_html ────────────────────────────────────────────────────────────────
class TestCleanHtml:
    def test_remove_tags(self):
        assert clean_html("<p>Olá <b>mundo</b></p>") == "Olá mundo"

    def test_empty_string(self):
        assert clean_html("") == ""

    def test_none_returns_empty(self):
        assert clean_html(None) == ""

    def test_plain_text_unchanged(self):
        assert clean_html("sem tags") == "sem tags"


# ── is_relevant ───────────────────────────────────────────────────────────────
class TestIsRelevant:
    def test_reconhece_termos_do_ira_em_portugues(self):
        assert is_relevant("Irã anuncia nova rodada de negociações", "")
        assert is_relevant("Tráfego comercial no estreito de Ormuz", "")
        assert not is_relevant("Australiana terá nova série de TV", "")

    def test_keyword_in_title(self):
        assert is_relevant("Gaza conflict escalates", "") is True

    def test_keyword_in_summary(self):
        assert is_relevant("Breaking news", "Russia launches attack") is True

    def test_not_relevant(self):
        assert is_relevant("Local sports results", "Team wins championship") is False

    def test_case_insensitive(self):
        assert is_relevant("ISRAEL strikes", "") is True

    def test_exclui_mencoes_geograficas_sem_vinculo_com_conflito(self):
        assert not is_relevant("Brazil economy", "")
        assert not is_relevant("Brasil e EUA discutem restrições a ultraprocessados nas escolas", "")
        assert not is_relevant("Praia no Irã ganha cor vermelha", "Fenômeno geológico.")
        assert not is_relevant("China e EUA intensificam guerra comercial dos chips", "")
        assert not is_relevant("A China amplia o uso de drones agrícolas", "")
        assert not is_relevant("EUA remarcam execução por massacre em base militar", "")

    def test_inclui_vinculos_diplomaticos_e_economicos_com_conflitos(self):
        assert is_relevant("Itamaraty pede cessar-fogo na guerra do Irã", "")
        assert is_relevant("Bloqueio de Ormuz pode encarecer o diesel no Brasil", "")
        assert is_relevant("O custo de seguros subiu", "O frete no Estreito de Ormuz dobrou.")
        assert is_relevant("O Pentágono discute reforço militar na Groenlândia", "")
        assert is_relevant("Líbano pressiona pelo desarmamento do Hezbollah", "")
        assert is_relevant("U.S. stabilization force will send troops to Gaza", "")
        assert is_relevant("Fighting in Hormuz intensifies", "")


# ── title_hash ────────────────────────────────────────────────────────────────
class TestTitleHash:
    def test_same_title_same_hash(self):
        assert title_hash("Gaza War Update") == title_hash("Gaza War Update")

    def test_different_titles_different_hash(self):
        assert title_hash("Gaza War Update") != title_hash("Brazil Economy News")

    def test_case_insensitive_dedup(self):
        # Deduplicação deve ser case-insensitive
        assert title_hash("Israel Attacks Gaza") == title_hash("israel attacks gaza")

    def test_punctuation_ignored(self):
        # Títulos com/sem pontuação devem gerar o mesmo hash
        assert title_hash("Israel, attacks Gaza!") == title_hash("Israel attacks Gaza")


# ── parse_published_to_iso ────────────────────────────────────────────────────
class TestParsePublishedToIso:
    def test_rfc2822_to_iso(self):
        result = parse_published_to_iso("Mon, 24 Mar 2026 12:00:00 +0000")
        assert result.startswith("2026-03-24")

    def test_empty_returns_empty(self):
        assert parse_published_to_iso("") == ""

    def test_invalid_returns_original(self):
        result = parse_published_to_iso("not-a-date")
        assert result == "not-a-date"


# ── get_category_and_tags ─────────────────────────────────────────────────────
class TestGetCategoryAndTags:
    def test_eua_por_si_so_nao_marca_guerra(self):
        category, tags = get_category_and_tags("Brasil e EUA discutem merenda escolar", True)
        assert category == "Brasil"
        assert "guerra" not in tags

    def test_foco_distingue_efeito_relatado_de_risco(self):
        from scraper import get_radar_focus

        assert get_radar_focus("Praia no Irã ganha cor vermelha", "Fenômeno geológico.") == (False, [])
        iran, impacts = get_radar_focus("Guerra do Irã pode encarecer o diesel no Brasil", "")
        assert iran is True
        assert impacts == [{"topic": "Petróleo e combustíveis", "status": "monitor"}]
        iran, impacts = get_radar_focus("Preço do diesel no Brasil subiu após bloqueio no Irã", "")
        assert iran is True
        assert impacts == [{"topic": "Petróleo e combustíveis", "status": "reported"}]

    def test_guerra_category(self):
        category, tags = get_category_and_tags("israel ataca gaza com mísseis", False)
        assert category == "Guerras"
        assert "guerra" in tags

    def test_brasil_category(self):
        category, tags = get_category_and_tags("lula anuncia novo pacote econômico", False)
        assert category == "Brasil"
        assert "brasil" in tags

    def test_chinarussia_category(self):
        category, tags = get_category_and_tags("putin ordena mobilização na rússia", False)
        assert category == "ChinaRussia"

    def test_urgente_tag_when_recent(self):
        _, tags = get_category_and_tags("qualquer notícia", True)
        assert "urgente" in tags

    def test_nao_urgente_when_old(self):
        _, tags = get_category_and_tags("qualquer notícia", False)
        assert "urgente" not in tags

    def test_crise_tag(self):
        _, tags = get_category_and_tags("conflito e tensão aumentam no oriente médio", False)
        assert "crise" in tags

    def test_diplomacia_tag(self):
        _, tags = get_category_and_tags("acordo de paz firmado após negociação", False)
        assert "diplomacia" in tags

    def test_mundo_tag_always_present(self):
        _, tags = get_category_and_tags("qualquer texto", False)
        assert "mundo" in tags

    def test_english_fallback_category(self):
        category, tags = get_category_and_tags("Iran and United States talks on war", False)
        assert category == "Guerras"
        assert "guerra" in tags


# ── _TranslationSession & cache reuse ─────────────────────────────────────────
class TestTranslationAndCache:
    def test_recupera_apenas_o_resumo_que_ficou_em_ingles(self, monkeypatch):
        import scraper

        link = "https://example.com/iran"
        summary = "Negotiators discussed a ceasefire in Iran."
        feed = (
            f"<rss><channel><item><title>Iran negotiations resume</title>"
            f"<description>{summary}</description><link>{link}</link>"
            f"</item></channel></rss>"
        ).encode()
        monkeypatch.setattr(scraper, "fetch_all_feeds", lambda: {"BBC World": feed})
        monkeypatch.setattr(scraper, "fetch_og_image", lambda url: "")
        existing = [{"link": link, "title": "Negociações com o Irã são retomadas", "summary": summary}]

        monkeypatch.setattr(_TranslationSession, "translate_many", lambda self, texts: texts)
        pending = fetch_and_process_news(existing_articles=existing)[0]
        assert pending["translation_pending"] == ["summary"]

        def translate_pending(self, texts):
            assert texts == [summary]
            return ["Os negociadores discutiram um cessar-fogo no Irã."]

        monkeypatch.setattr(_TranslationSession, "translate_many", translate_pending)
        translated = fetch_and_process_news(existing_articles=[pending])[0]
        assert translated["title"] == existing[0]["title"]
        assert translated["summary"] == "Os negociadores discutiram um cessar-fogo no Irã."
        assert translated["translation_pending"] == []

    def test_circuit_breaker_trips_once_per_run(self, monkeypatch):
        import scraper

        calls = {"google": 0, "mymemory": 0}

        class FakeGoogle:
            def __init__(self, **kwargs):
                pass
            def translate(self, text):
                calls["google"] += 1
                raise RuntimeError("TooManyRequests")

        def fake_mymemory_get(*args, **kwargs):
            calls["mymemory"] += 1
            raise RuntimeError("Limit exceeded")

        monkeypatch.setattr(scraper, "GoogleTranslator", FakeGoogle)
        monkeypatch.setattr(scraper.httpx, "get", fake_mymemory_get)

        session = _TranslationSession()
        out = session.translate_many(["First title", "Second title", "Third title"])

        assert out == ["First title", "Second title", "Third title"]
        assert calls["google"] == 1
        assert calls["mymemory"] >= 1
        assert session.mymemory_blocked is True

    def test_reuses_existing_articles_and_skips_pt_translation(self, monkeypatch):
        import scraper

        rss_en = (
            b"<rss><channel><item>"
            b"<title>Israel and Gaza ceasefire talks</title>"
            b"<description>Diplomatic meeting in Doha</description>"
            b"<link>https://example.com/cached-article</link>"
            b"<pubDate>Wed, 02 Dec 2026 12:00:00 +0000</pubDate>"
            b"</item></channel></rss>"
        )
        rss_pt = (
            b"<rss><channel><item>"
            b"<title>Brasil pede cessar-fogo na guerra do Ir\xc3\xa3</title>"
            b"<description>Itamaraty defende negocia\xc3\xa7\xc3\xb5es</description>"
            b"<link>https://example.com/pt-article</link>"
            b"<pubDate>Wed, 02 Dec 2026 12:00:00 +0000</pubDate>"
            b"</item></channel></rss>"
        )

        monkeypatch.setattr(
            scraper,
            "fetch_all_feeds",
            lambda: {"BBC World": rss_en, "G1 (Brasil)": rss_pt},
        )
        monkeypatch.setattr(scraper, "fetch_og_image", lambda url: "")

        def fail_if_called(*args, **kwargs):
            raise AssertionError("Não deveria chamar tradutor para cache ou fonte PT")

        monkeypatch.setattr(_TranslationSession, "translate_many", fail_if_called)

        existing = [{
            "link": "https://example.com/cached-article",
            "title": "Israel e Gaza retomam conversas de cessar-fogo",
            "summary": "Encontro diplomático em Doha",
            "image_url": "https://example.com/img.jpg",
        }]

        res = fetch_and_process_news(existing_articles=existing)
        by_link = {item["link"]: item for item in res}

        assert by_link["https://example.com/cached-article"]["title"] == "Israel e Gaza retomam conversas de cessar-fogo"
        assert by_link["https://example.com/cached-article"]["image_url"] == "https://example.com/img.jpg"
        assert by_link["https://example.com/pt-article"]["category"] == "Brasil"
        assert by_link["https://example.com/pt-article"]["brazil_relevant"] is True


def test_build_preserva_horario_da_coleta_quando_reaproveita_cache(monkeypatch, tmp_path):
    import json
    from backend import build_static

    cache = tmp_path / "news_cache.json"
    data_js = tmp_path / "data.js"
    meta = tmp_path / "meta.json"
    cache.write_text(json.dumps([
        {"title": "Cessar-fogo no Irã", "link": "https://example.com/iran"},
        {"title": "Brasil e EUA discutem ultraprocessados", "link": "https://example.com/schools"},
    ]), encoding="utf-8")
    meta.write_text('{"generated_at": "2026-12-03T12:00:00+00:00"}', encoding="utf-8")
    monkeypatch.setattr(build_static, "NEWS_CACHE_PATH", cache)
    monkeypatch.setattr(build_static, "DATA_JS_PATH", data_js)
    monkeypatch.setattr(build_static, "META_PATH", meta)
    monkeypatch.setattr(build_static, "fetch_and_process_news", lambda existing_articles: [])

    assert build_static.build_static_files() == 1
    published = json.loads(meta.read_text(encoding="utf-8"))
    assert published["generated_at"] == "2026-12-03T12:00:00+00:00"
    assert published["using_previous_feed"] is True
    assert [article["link"] for article in json.loads(cache.read_text(encoding="utf-8"))] == ["https://example.com/iran"]
