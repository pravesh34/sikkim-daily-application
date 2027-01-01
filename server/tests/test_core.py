"""Unit tests for media hygiene, dedup, AI guardrails, and scraping."""

from app.ai import is_sikkim_relevant, rule_based_analysis, validate_ai_analysis
from app.config import SourceConfig, load_config
from app.dedup import canonical_url, find_duplicate_match, headline_similarity
from app.media import clean_image_url, is_expiring_cdn_url, is_safe_public_url, is_social_post_url, youtube_thumbnail_url
from app.models import RawItem
from app.scraper import parse_html_listing, parse_rss_bytes


def test_media_rejects_expiring_meta_cdn_and_private_urls():
    assert is_expiring_cdn_url("https://scontent.xx.fbcdn.net/v/t39.30808-6/123.jpg?oe=67ABCD12&oh=xyz")
    assert is_expiring_cdn_url("https://instagram.fdel1-1.fna.cdninstagram.com/v/t51/pic.webp")
    assert clean_image_url("https://scontent.xx.fbcdn.net/pic.jpg") == ""
    assert not is_safe_public_url("http://127.0.0.1:8080/internal")
    assert not is_safe_public_url("http://192.168.1.5/admin")
    assert not is_safe_public_url("file:///etc/passwd")
    assert is_safe_public_url("https://images.unsplash.com/photo-1506905925346-21bda4d32df4")


def test_media_social_and_youtube_helpers():
    assert is_social_post_url("https://www.facebook.com/thesikkimchronicle/posts/123")
    assert is_social_post_url("https://www.instagram.com/p/C123456/")
    assert not is_social_post_url("https://www.thesikkimchronicle.com/news/1")
    assert youtube_thumbnail_url("https://www.youtube.com/watch?v=aqz-KE-bpKQ") == "https://i.ytimg.com/vi/aqz-KE-bpKQ/hqdefault.jpg"
    assert youtube_thumbnail_url("https://youtu.be/aqz-KE-bpKQ") == "https://i.ytimg.com/vi/aqz-KE-bpKQ/hqdefault.jpg"


def test_dedup_canonical_url_and_fuzzy_headline():
    u1 = canonical_url("https://www.example.com/news/nh10/?utm_source=wa&fbclid=abc")
    u2 = canonical_url("http://example.com/news/nh10")
    assert u1 == u2

    score = headline_similarity(
        "NH-10 reopened for light vehicles near 29th Mile",
        "Light vehicles allowed as NH-10 reopens near 29th Mile",
    )
    assert score >= 0.62

    match, mscore, reason = find_duplicate_match(
        candidate_title="NH-10 reopened near 29th Mile for light vehicles",
        candidate_url="https://other.example.com/story",
        candidate_district="Gangtok",
        candidate_published="2027-01-01T04:00:00Z",
        existing_stories=[
            {
                "id": "sd-1",
                "headline": "NH-10 reopened for light vehicles near 29th Mile",
                "district": "Gangtok",
                "published_at": "2027-01-01T03:00:00Z",
                "article_url": "https://first.example.com/story",
                "media_url": "",
            }
        ],
    )
    assert match is not None and match["id"] == "sd-1" and mscore >= 0.62 and reason == "similar_headline"


def test_ai_guardrail_rejects_hallucinated_numbers():
    source = "NH-10 reopened near 29th Mile in Gangtok after landslide clearance."
    bad = {
        "headline": "NH-10 reopened after 45 hours near 29th Mile",
        "summary": "Debris cleared after 45 hours.",
        "category": "Roads",
        "district": "Gangtok",
        "priority": "high",
    }
    valid, err = validate_ai_analysis(bad, source)
    assert valid is None and "hallucinated_number:45" in err

    good = {
        "headline": "NH-10 reopened near 29th Mile in Gangtok",
        "summary": "Cleared after landslide disruption.",
        "category": "Roads",
        "district": "Gangtok",
        "priority": "high",
        "highlight_words": 2,
    }
    valid, err = validate_ai_analysis(good, source)
    assert valid is not None and err == "" and valid["highlight_words"] == 2


def test_rule_based_analysis_and_relevance():
    cfg = load_config()
    assert is_sikkim_relevant("Heavy rain forecast in Gangtok", "", cfg)
    assert not is_sikkim_relevant("Stock market hits record high in Mumbai", "Sensex jumps", cfg)

    item = RawItem(
        source_id="mangan_roads",
        source_name="Mangan District",
        trust_tier="official",
        url="https://mangan.nic.in/road-status/1",
        title="North Sikkim convoy traffic advisory issued for Chungthang",
        excerpt="Tourists advised to leave early due to fog.",
    )
    res = rule_based_analysis(item, cfg)
    assert res.category == "Roads"
    assert res.district == "Mangan"
    assert res.unconfirmed is False  # official source


def test_rss_and_youtube_and_html_parsers():
    rss = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">
      <channel><title>Test</title>
        <item>
          <title>Landslide closes NH-10 near Gangtok</title>
          <link>https://news.example.com/nh10-landslide</link>
          <description>&lt;p&gt;Traffic diverted since morning.&lt;/p&gt;</description>
          <media:thumbnail url="https://cdn.example.com/nh10.webp"/>
        </item>
        <item>
          <title>FB clip about Sikkim weather</title>
          <link>https://www.facebook.com/thesikkimchronicle/posts/999</link>
          <description>Public video link</description>
        </item>
      </channel>
    </rss>"""
    src = SourceConfig(id="test", name="Test Feed", adapter="rss", endpoint="https://news.example.com/feed")
    items = parse_rss_bytes(rss, src)
    assert len(items) == 2
    assert items[0].image_url == "https://cdn.example.com/nh10.webp"
    assert items[1].item_kind == "fb_embed" and items[1].image_url == ""

    yt = parse_rss_bytes(
        b"""<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry><title>IMD Gangtok Weather Bulletin</title><link href="https://www.youtube.com/watch?v=aqz-KE-bpKQ"/></entry>
        </feed>""",
        SourceConfig(id="imd", name="IMD Gangtok", adapter="youtube_rss", endpoint="https://youtube.com"),
        is_youtube=True,
    )
    assert yt[0].image_url == "https://i.ytimg.com/vi/aqz-KE-bpKQ/hqdefault.jpg"

    html = """<html><body><article>
      <a href="/news-details/nh10-open">NH-10 reopened for light vehicles after clearing</a>
      <a href="/about">About</a>
    </article></body></html>"""
    html_src = SourceConfig(
        id="exp", name="Sikkim Express", adapter="html",
        endpoint="https://www.sikkimexpress.com/section-news/latest-news",
        selector="a[href*='/news-details/']",
    )
    parsed_html = parse_html_listing(html, html_src)
    assert len(parsed_html) == 1 and "nh10-open" in parsed_html[0].url
