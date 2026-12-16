/*
 * Public runtime configuration. Never put API keys or private tokens here.
 * For a local FastAPI server, the frontend defaults to http://localhost:8000.
 * For a deployed API, set this to its public origin, for example:
 * window.SEARCH_ME_CONFIG = { apiBaseUrl: "https://api.example.com" };
 * The backend must allow this site's origin through CORS_ORIGINS.
 */
window.SEARCH_ME_CONFIG = {
  apiBaseUrl: ""
};
