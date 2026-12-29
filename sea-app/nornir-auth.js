// Copy of studio/nornir-auth.js in NornirSea/nornir-les (Nornir accounts). Keep the two in step.
// Nornir accounts: one sign-in for all Nornir apps (Supabase project "Nornir", Sydney).
// A small client for Supabase's sign-in (GoTrue) and database (PostgREST) web addresses, so the apps need no
// extra library. The key below is the public "publishable" key: safe in a web page, it only reaches what the
// database rules (Row Level Security) allow a signed-in person to see, which is their own rows.
// The session is kept in this browser (localStorage "nornir.auth"), so every Nornir app on this site shares it.
'use strict';
const NA = (() => {
  const URL0 = 'https://namgfyxjramlgymatwta.supabase.co', KEY = 'sb_publishable_hN6mBxMq2pgCZ1R_vr41Qg_zh29gB5E';
  const SK = 'nornir.auth', subs = new Set();
  let ses = load(), refreshing = null;
  function load() { try { const s = JSON.parse(localStorage.getItem(SK)); return s && s.access_token && s.refresh_token ? s : null; } catch (e) { return null; } }
  function save(s) {
    ses = s;
    try { s ? localStorage.setItem(SK, JSON.stringify(s)) : localStorage.removeItem(SK); } catch (e) { /* private mode: this tab only */ }
    for (const f of subs) { try { f(user()); } catch (e) { console.error(e); } }
  }
  // signed in or out in another tab of the same site
  addEventListener('storage', e => { if (e.key === SK) { ses = load(); for (const f of subs) f(user()); } });
  const user = () => ses ? {id: ses.user?.id, email: ses.user?.email} : null;
  const back = () => location.origin + location.pathname;          // where emailed links return to (this page)

  // plain-English messages for what the sign-in service may say
  const WORDS = {
    invalid_credentials: 'Wrong email or password.',
    email_not_confirmed: 'Confirm your email first: open the link we emailed you when you signed up.',
    user_already_exists: 'There is already an account with that email. Sign in instead.',
    email_exists: 'There is already an account with that email. Sign in instead.',
    weak_password: 'That password is too weak: use at least 10 characters.',
    over_email_send_rate_limit: 'Too many emails sent just now. Please wait a few minutes and try again.',
    over_request_rate_limit: 'Too many tries just now. Please wait a few minutes and try again.',
    otp_expired: 'That email link has expired or was already used. Ask for a new one.',
    email_address_invalid: 'That email address doesn\'t look right.',
    validation_failed: 'Please check the email address and password.',
    same_password: 'That is your current password. Choose a new one.',
    reauthentication_needed: 'For safety, sign in again before changing your password.',
    user_not_found: 'No account with that email.',
    signup_disabled: 'New accounts can\'t be made just now.',
  };
  class AuthError extends Error {}
  async function call(path, {method = 'POST', body, token, query = ''} = {}) {
    const h = {apikey: KEY, 'Content-Type': 'application/json'};
    if (token) h.Authorization = 'Bearer ' + token;
    let r;
    try { r = await fetch(`${URL0}/auth/v1/${path}${query}`, {method, headers: h, body: body ? JSON.stringify(body) : undefined}); }
    catch (e) { throw new AuthError('Could not reach the sign-in service. Check your connection and try again.'); }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) {
      const code = j.error_code || j.code || j.error;
      throw new AuthError(WORDS[code] || (/password/i.test(j.msg || '') && /least/i.test(j.msg || '') ? WORDS.weak_password : null) ||
                          j.msg || j.error_description || j.message || `Sign-in service error (${r.status}).`);
    }
    return j;
  }
  const keep = j => { const s = {access_token: j.access_token, refresh_token: j.refresh_token,
    expires_at: j.expires_at || Math.floor(Date.now() / 1000) + (j.expires_in || 3600), user: {id: j.user?.id, email: j.user?.email}}; save(s); return user(); };

  async function token() {                       // a fresh access token, renewed a minute before it runs out
    if (!ses) return null;
    if (ses.expires_at - 60 > Date.now() / 1000) return ses.access_token;
    if (!refreshing) refreshing = call('token', {query: '?grant_type=refresh_token', body: {refresh_token: ses.refresh_token}})
      .then(keep).catch(e => { if (/expired|invalid|not found|revoked/i.test(e.message)) save(null); throw e; })
      .finally(() => { refreshing = null; });
    await refreshing; return ses?.access_token || null;
  }

  return {
    AuthError, user, onChange: f => { subs.add(f); return () => subs.delete(f); },
    // new account: Supabase emails a link to confirm the address (no session until it is opened)
    // data: kept with the account (user_metadata), e.g. {first_name, last_name, terms_at, terms_version, news}
    async signUp(email, password, data) {
      const j = await call('signup', {query: '?redirect_to=' + encodeURIComponent(back()), body: data ? {email, password, data} : {email, password}});
      if (j.access_token) return {user: keep(j), confirm: false};
      return {user: null, confirm: true};
    },
    async signIn(email, password) { return keep(await call('token', {query: '?grant_type=password', body: {email, password}})); },
    // a one-off sign-in link by email, for an existing account
    async emailLink(email) { await call('otp', {query: '?redirect_to=' + encodeURIComponent(back()), body: {email, create_user: false}}); },
    // sign in with Google: off to Google and back here with the sign-in in the address (see fromLink)
    // (Google won't show its sign-in page inside a frame, eg a test viewer page: then it opens in a new window, and the
    // app comes back signed in there, leaving the page around the frame as it was)
    google() { const url = `${URL0}/auth/v1/authorize?provider=google&redirect_to=${encodeURIComponent(back())}`;
      if (window.top !== window) { if (window.open(url, '_blank')) return; try { window.top.location.href = url; return; } catch (e) {} }
      location.assign(url); },
    // which outside sign-in services are switched on in Supabase, e.g. {google: true}
    async providers() { try { return (await call('settings', {method: 'GET'})).external || {}; } catch (e) { return {}; } },
    // add to what's kept with the account (user_metadata); returns all of it
    async saveMeta(data) { const t = await token(); if (!t) throw new AuthError('Please sign in first.');
      const j = await call('user', {method: 'PUT', token: t, body: {data}}); return j.user_metadata || data; },
    async forgot(email) { await call('recover', {query: '?redirect_to=' + encodeURIComponent(back()), body: {email}}); },
    async setPassword(password) { const t = await token(); if (!t) throw new AuthError('Please sign in first.'); await call('user', {method: 'PUT', token: t, body: {password}}); },
    // the person's name for notes (first name and last name, kept with the account): {first_name, last_name} or {}
    async me() { const t = await token(); if (!t) return null; const j = await call('user', {method: 'GET', token: t}); return j.user_metadata || {}; },
    async setName(first, last) { const t = await token(); if (!t) throw new AuthError('Please sign in first.');
      const j = await call('user', {method: 'PUT', token: t, body: {data: {first_name: first, last_name: last}}}); return j.user_metadata || {first_name: first, last_name: last}; },
    async signOut() { const t = ses?.access_token; save(null); if (t) call('logout', {token: t, query: '?scope=local'}).catch(() => {}); },
    // back from an emailed link: the sign-in arrives in the address (#access_token=…&type=signup|magiclink|recovery)
    async fromLink() {
      const h = new URLSearchParams(location.hash.slice(1));
      if (!h.has('access_token') && !h.has('error_description') && !h.has('error_code')) return null;
      history.replaceState(null, '', location.pathname + location.search);       // don't leave tokens in the address bar
      if (!h.has('access_token')) throw new AuthError(WORDS[h.get('error_code')] || h.get('error_description') || 'That link didn\'t work.');
      const j = {access_token: h.get('access_token'), refresh_token: h.get('refresh_token'),
                 expires_at: +h.get('expires_at') || undefined, expires_in: +h.get('expires_in') || 3600};
      j.user = await call('user', {method: 'GET', token: j.access_token});
      keep(j);
      return h.get('type') || 'signin';
    },
    // database: rows of the signed-in person only (the rules in supabase/schema.sql see to that)
    // a current access token, for Nornir's own server functions (eg /api/stations), which check it with Supabase
    async bearer() { return token(); },
    async db(path, {method = 'GET', body, prefer} = {}) {
      const t = await token(); if (!t) throw new AuthError('Please sign in first.');
      const h = {apikey: KEY, Authorization: 'Bearer ' + t, 'Content-Type': 'application/json'};
      if (prefer) h.Prefer = prefer;
      let r;
      try { r = await fetch(`${URL0}/rest/v1/${path}`, {method, headers: h, body: body ? JSON.stringify(body) : undefined}); }
      catch (e) { throw new AuthError('Could not reach the Nornir database. Check your connection and try again.'); }
      if (r.status === 401) { save(null); throw new AuthError('Your sign-in has expired. Please sign in again.'); }
      const j = r.status === 204 ? null : await r.json().catch(() => null);
      if (!r.ok) throw new AuthError(j?.message || `Database error (${r.status}).`);
      return j;
    },
    // (21 Dec 2026) file storage, for photos on Places notes. path: "bucket/folder/name".
    async put(path, blob, type) {
      const t = await token(); if (!t) throw new AuthError('Please sign in first.'); let r;
      try { r = await fetch(`${URL0}/storage/v1/object/${path}`, {method: 'POST', headers: {apikey: KEY, Authorization: 'Bearer ' + t, 'Content-Type': type, 'x-upsert': 'false'}, body: blob}); }
      catch (e) { throw new AuthError('Could not upload the photo. Check your connection and try again.'); }
      if (!r.ok) { const j = await r.json().catch(() => null); throw new AuthError(j?.message || `Photo upload failed (${r.status}).`); }
    },
    async getBlob(path) {
      const t = await token(); if (!t) throw new AuthError('Please sign in first.');
      const r = await fetch(`${URL0}/storage/v1/object/authenticated/${path}`, {headers: {apikey: KEY, Authorization: 'Bearer ' + t}});
      if (!r.ok) throw new AuthError(`Photo unavailable (${r.status}).`); return r.blob();
    },
    async remove(path) {
      const t = await token(); if (!t) throw new AuthError('Please sign in first.');
      const r = await fetch(`${URL0}/storage/v1/object/${path}`, {method: 'DELETE', headers: {apikey: KEY, Authorization: 'Bearer ' + t}});
      if (!r.ok && r.status !== 404) throw new AuthError(`Photo couldn't be deleted (${r.status}).`);
    },
    // access to a product ('regatta' or 'windfield'): {ok, plan, ends, daysLeft}, or {ok: false, plan: null} with none.
    // New accounts get 30 days of Regatta free (see nornir_access in supabase/schema.sql).
    async access(product) {
      if (!ses) return {ok: false, plan: null, ends: null, daysLeft: 0, signedIn: false};
      const rows = await this.db(`nornir_access?select=plan,ends_at&product=eq.${encodeURIComponent(product)}&limit=1`);
      const row = rows?.[0];
      if (!row) return {ok: false, plan: null, ends: null, daysLeft: 0, signedIn: true};
      const ends = new Date(row.ends_at), left = (ends - Date.now()) / 864e5;
      return {ok: left > 0, plan: row.plan, ends, daysLeft: Math.max(0, Math.ceil(left)), signedIn: true};
    },
  };
})();
