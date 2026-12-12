import logging

logger = logging.getLogger(__name__)


def scrape_saved_posts(limit: int = 50) -> list[dict]:
    """
    The app no longer reads LinkedIn itself and holds no cookies.
    Collect saved posts with the OmniSave Chrome extension and load them with
    `./omnisave import` or POST /api/v1/posts/ingest.
    """
    logger.info("Sync reads nothing here: use the OmniSave extension and ./omnisave import.")
    return []


def fetch_post_content(url: str) -> dict:
    """Full post text comes from the extension's export, not from this server."""
    return {}
