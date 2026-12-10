// Manna – Funktion „besucher“ (ab Version 1.55.0): Besucherzahlen aus GoatCounter für die Übersicht im Editor.
// Der Lese-Schlüssel von GoatCounter liegt nur hier als Geheimnis GOATCOUNTER_TOKEN (Supabase → Edge Functions → Secrets),
// nie im Repo und nie im Browser. Antwort gibt es nur für ein angemeldetes Konto aus der Tabelle admins.
// Eingespielt mit verify_jwt = false, weil die Funktion die Anmeldung selbst prüft (sonst scheitert die Vorabfrage des Browsers).
//
//   GET  →  { stand, seit, besucher: { heute, tage7, tage30 }, seiten: { heute, tage7, tage30 } }
//
// GoatCounter zählt einen Besucher je Adresse einmal in 8 Stunden. Wer drei Spiele öffnet, steht dort also dreimal ("seiten").
// Für die Besucher der ganzen Seite meldet js/zaehler.js je Laden zusätzlich die feste Adresse /_besuch ("besucher").
// "seit" ist der erste Tag der letzten 30, an dem /_besuch gezählt wurde (null = noch nie).
import { createClient } from "npm:@supabase/supabase-js@2.45.4";

const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, { auth: { persistSession: false } });
const GC = "https://twoyears.goatcounter.com";
const BESUCH = "/_besuch";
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
  const { data: wer, error: e1 } = await sb.auth.getUser(jwt);
  if (e1 || !wer?.user) return antwort(401, { message: "Nicht angemeldet." });
  const { data: adm, error: e2 } = await sb.from("admins").select("user_id").eq("user_id", wer.user.id).limit(1);
  if (e2 || !adm || !adm.length) return antwort(403, { message: "kein_admin" });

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
  try {
    const [t, h] = await Promise.all([hol("stats/total?" + zeit), hol("stats/hits?limit=100&" + zeit)]);
    alle = proTag(t?.stats);
    const zeile = (Array.isArray(h?.hits) ? h.hits : []).find((x: { path?: unknown; event?: unknown }) => x?.path === BESUCH && !x?.event);
    besuch = proTag(zeile?.stats);
  } catch (e) { return antwort(502, { message: e instanceof Error && e.message.startsWith("GoatCounter antwortet") ? e.message : "GoatCounter nicht erreichbar" }); }
  const tage = [...alle.keys()].sort().slice(-30);
  const summe = (m: Map<string, number>, n: number) => tage.slice(-n).reduce((s, t) => s + (m.get(t) || 0), 0);
  const drei = (f: (n: number) => number) => ({ heute: f(1), tage7: f(7), tage30: f(30) });
  return antwort(200, {
    stand: jetzt.toISOString(),
    seit: tage.find((t) => (besuch.get(t) || 0) > 0) || null,
    besucher: drei((n) => summe(besuch, n)),
    seiten: drei((n) => Math.max(0, summe(alle, n) - summe(besuch, n))),
  });
});
