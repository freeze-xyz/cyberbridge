"use strict";
/* Production sign-in with the Cognito authorization code flow and PKCE.
   Tokens stay in memory only. Only the one-time PKCE values use sessionStorage during the redirect. */
(function (root) {
  const REGION = "ap-southeast-5";
  const DOMAIN = new RegExp(`^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?\\.auth\\.${REGION}\\.amazoncognito\\.com$`);
  const CLIENT = /^[a-z0-9]{10,64}$/;
  const SCOPE = /^[A-Za-z0-9_:/.-]{1,120}$/;
  const STORE = "cb-pkce";
  const PENDING_SECONDS = 600;
  const SKEW_SECONDS = 30;
  const MAX_LIFETIME_SECONDS = 3600;
  // app.js declares its own top-level history() page function, which replaces window.history. Keep the real object.
  const browserHistory = root.history;
  function base64url(bytes) {
    let text = "";
    for (const value of bytes) text += String.fromCharCode(value);
    return btoa(text).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }
  function create(env) {
    let settings = null;
    let token = null;
    let expires = 0;
    const now = () => (env.now ? env.now() : Date.now());
    const random = size => base64url(env.crypto.getRandomValues(new Uint8Array(size)));
    const redirect = () => `${env.location.origin}/`;
    function configure(candidate) {
      settings = null;
      if (!candidate || typeof candidate !== "object" || candidate.mode !== "production") return false;
      const {cognitoDomain, clientId, scope} = candidate;
      if (typeof cognitoDomain !== "string" || !DOMAIN.test(cognitoDomain) || typeof clientId !== "string"
          || !CLIENT.test(clientId) || typeof scope !== "string" || !SCOPE.test(scope)) return false;
      settings = {cognitoDomain, clientId, scope};
      return true;
    }
    function clear() { token = null; expires = 0; }
    function accessToken() {
      if (token && now() >= expires) clear();
      return token;
    }
    async function signIn() {
      if (!settings) throw new Error("Sign-in is not configured.");
      const verifier = random(48);
      const state = random(24);
      const digest = await env.crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
      env.sessionStorage.setItem(STORE, JSON.stringify({verifier, state, created: now()}));
      const query = new URLSearchParams({response_type: "code", client_id: settings.clientId, redirect_uri: redirect(),
        scope: settings.scope, state, code_challenge: base64url(new Uint8Array(digest)), code_challenge_method: "S256"});
      env.location.assign(`https://${settings.cognitoDomain}/oauth2/authorize?${query}`);
    }
    /* Returns "none" when no redirect result is present, otherwise "signed-in" or "failed". */
    async function complete() {
      if (!settings) return "none";
      const query = new URLSearchParams(env.location.search);
      if (!query.has("code") && !query.has("error")) return "none";
      const code = query.get("code");
      const state = query.get("state");
      let pending = null;
      try { pending = JSON.parse(env.sessionStorage.getItem(STORE) || "null"); } catch { pending = null; }
      env.sessionStorage.removeItem(STORE);
      (env.history || browserHistory).replaceState(null, "", redirect());
      if (query.has("error") || !pending || typeof pending.verifier !== "string" || typeof code !== "string"
          || !code || state !== pending.state || now() - pending.created > PENDING_SECONDS * 1000) return "failed";
      let reply;
      try {
        reply = await env.fetch(`https://${settings.cognitoDomain}/oauth2/token`, {
          method: "POST", credentials: "omit", cache: "no-store",
          headers: {"content-type": "application/x-www-form-urlencoded"},
          body: new URLSearchParams({grant_type: "authorization_code", client_id: settings.clientId, code,
            redirect_uri: redirect(), code_verifier: pending.verifier}).toString(),
        });
      } catch { return "failed"; }
      const result = await reply.json().catch(() => null);
      const lifetime = result?.expires_in;
      if (!reply.ok || !result || typeof result.access_token !== "string" || !result.access_token
          || typeof result.token_type !== "string" || result.token_type.toLowerCase() !== "bearer"
          || !Number.isFinite(lifetime) || lifetime <= SKEW_SECONDS) return "failed";
      token = result.access_token;
      expires = now() + (Math.min(lifetime, MAX_LIFETIME_SECONDS) - SKEW_SECONDS) * 1000;
      return "signed-in";
    }
    function signOut() {
      const active = settings;
      clear();
      env.sessionStorage.removeItem(STORE);
      if (!active) return;
      const query = new URLSearchParams({client_id: active.clientId, logout_uri: redirect()});
      env.location.assign(`https://${active.cognitoDomain}/logout?${query}`);
    }
    return {configure, signIn, complete, signOut, clear, token: accessToken,
      get enabled() { return settings !== null; }, get signedIn() { return accessToken() !== null; }};
  }
  const api = {create};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.cbAuthFactory = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
