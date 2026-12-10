// Manna – Funktion „besucher“ (ab Version 1.55.0): Besucherzahlen aus GoatCounter für die Übersicht im Editor.
// Der Lese-Schlüssel von GoatCounter liegt nur hier als Geheimnis GOATCOUNTER_TOKEN (Supabase → Edge Functions → Secrets),
// nie im Repo und nie im Browser. Antwort gibt es nur für ein angemeldetes Admin-Konto.
// Eingespielt mit verify_jwt = false, weil die Funktion die Anmeldung selbst prüft (sonst scheitert die Vorabfrage des Browsers).
//
//   GET  →  { stand, seit, besucher: { heute, tage7, tage30 }, seiten: { heute, tage7, tage30 }, top: [{ spiel_id, anzahl }] }
//
// GoatCounter zählt einen Besucher je Adresse einmal in 8 Stunden. Wer drei Spiele öffnet, steht dort also dreimal ("seiten").
// Für die Besucher der ganzen Seite meldet js/zaehler.js je Laden zusätzlich die feste Adresse /_besuch ("besucher").
// "seit" ist der erste Tag der letzten 30, an dem /_besuch gezählt wurde (null = noch nie).
// Ab 1.55.1: "top" sind die fünf Spiele, die in den letzten 30 Tagen am häufigsten geöffnet wurden (Adressen /spiele/<id>/).
const GC = "https://twoyears.goatcounter.com";
const BESUCH = "/_besuch";
const SPIEL = /^\/spiele\/([a-z0-9]+(?:-[a-z0-9]+)*)\/?(?:index\.html)?$/;
const ERLAUBT = ["https://manna-games.de", "https://www.manna-games.de"];

function kopf(req: Request): Record<string, string> {
  const o = req.headers.get("origin") || "";
  return {
    "Content-Type": "application/json", "Cache-Control": "no-store", "Vary": "Origin",
    "Access-Control-Allow-Origin": ERLAUBT.includes(o) || /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(o) ? o : ERLAUBT[0],
    "Access-Control-Allow-Headers": "authorization, apikey, content-type", "Access-Control-Allow-Methods": "GET, OPTIONS",
  };
}

Deno.serve(async (req) => {
  const h = kopf(req), antwort = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: h });
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: h });
  if (req.method !== "GET") return antwort(405, { message: "nur GET" });

  const jwt = (req.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
  if (!jwt) return antwort(401, { message: "Nicht angemeldet." });
  // Admin? Das entscheidet die Datenbank selbst: admin_statistik() antwortet nur einem angemeldeten Konto aus der Tabelle admins.
  // (Die Tabelle admins direkt zu lesen geht hier nicht, sie ist auch für den Dienstschlüssel gesperrt.)
  let pr: Response;
  try {
    pr = await fetch(Deno.env.get("SUPABASE_URL") + "/rest/v1/rpc/admin_statistik", { method: "POST", body: "{}",
      headers: { apikey: Deno.env.get("SUPABASE_ANON_KEY") || "", Authorization: "Bearer " + jwt, "Content-Type": "application/json" } });
    await pr.body?.cancel();
  } catch (_) { return antwort(502, { message: "Datenbank nicht erreichbar" }); }
  if (pr.status === 401) return antwort(401, { message: "Nicht angemeldet." });
  if (!pr.ok) return antwort(403, { message: "kein_admin" });

  const token = Deno.env.get("GOATCOUNTER_TOKEN") || "";
  if (!token) return antwort(503, { message: "GOATCOUNTER_TOKEN fehlt" });
  const jetzt = new Date(), start = new Date(jetzt.getTime() - 30 * 864e5);
  const zeit = `start=${encodeURIComponent(start.toISOString())}&end=${encodeURIComponent(jetzt.toISOString())}`;
  const hol = async (pfad: string) => {
    const r = await fetch(`${GC}/api/v0/${pfad}`, { headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" } });
    if (!r.ok) throw new Error("GoatCounter antwortet mit " + r.status);
    return await r.json();
  };
  type Tag = { day?: unknown; daily?: unknown };
  const proTag = (stats: unknown): Map<string, number> => {
    const m = new Map<string, number>();
    for (const x of (Array.isArray(stats) ? stats : []) as Tag[]) if (typeof x?.day === "string") m.set(x.day.slice(0, 10), Number(x.daily) || 0);
    return m;
  };
  let alle: Map<string, number>, besuch: Map<string, number>;
  const spiele = new Map<string, number>();
  try {
    const [t, h] = await Promise.all([hol("stats/total?" + zeit), hol("stats/hits?limit=100&" + zeit)]);
    alle = proTag(t?.stats);
    const zeile = (Array.isArray(h?.hits) ? h.hits : []).find((x: { path?: unknown; event?: unknown }) => x?.path === BESUCH && !x?.event);
    besuch = proTag(zeile?.stats);
    for (const x of (Array.isArray(h?.hits) ? h.hits : []) as { path?: unknown; event?: unknown; stats?: unknown }[]) {
      const m = typeof x?.path === "string" && !x?.event ? SPIEL.exec(x.path) : null;
      if (!m) continue;
      let n = 0; for (const v of proTag(x.stats).values()) n += v;
      if (n > 0) spiele.set(m[1], (spiele.get(m[1]) || 0) + n);
    }
  } catch (e) { return antwort(502, { message: e instanceof Error && e.message.startsWith("GoatCounter antwortet") ? e.message : "GoatCounter nicht erreichbar" }); }
  const tage = [...alle.keys()].sort().slice(-30);
  const summe = (m: Map<string, number>, n: number) => tage.slice(-n).reduce((s, t) => s + (m.get(t) || 0), 0);
  const drei = (f: (n: number) => number) => ({ heute: f(1), tage7: f(7), tage30: f(30) });
  return antwort(200, {
    stand: jetzt.toISOString(),
    seit: tage.find((t) => (besuch.get(t) || 0) > 0) || null,
    besucher: drei((n) => summe(besuch, n)),
    seiten: drei((n) => Math.max(0, summe(alle, n) - summe(besuch, n))),
    top: [...spiele].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 5).map(([spiel_id, anzahl]) => ({ spiel_id, anzahl })),
  });
});
