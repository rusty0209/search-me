/*
 * Public runtime configuration. Never put API keys or private tokens here.
 *
 * Leave apiBaseUrl empty. The public GitHub Pages site is fully static: search is BM25 in the
 * browser and no API request is ever made. When the page is opened from localhost, it tries the
 * local FastAPI backend at http://localhost:8000 and falls back to static search if that is down.
 * Only set apiBaseUrl if you host a backend yourself; it must be an https origin with CORS_ORIGINS
 * set to this site's origin.
 */
window.SEARCH_ME_CONFIG = {
  apiBaseUrl: ""
};
