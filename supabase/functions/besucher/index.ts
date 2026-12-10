// Manna – Funktion „besucher“ (ab Version 1.55.0): Besucherzahlen aus GoatCounter für die Übersicht im Editor.
// Der Lese-Schlüssel von GoatCounter liegt nur hier als Geheimnis GOATCOUNTER_TOKEN (Supabase → Edge Functions → Secrets),
// nie im Repo und nie im Browser. Antwort gibt es nur für ein angemeldetes Konto aus der Tabelle admins.
// Eingespielt mit verify_jwt = false, weil die Funktion die Anmeldung selbst prüft (sonst scheitert die Vorabfrage des Browsers).
//
//   GET  →  { stand, heute, tage7, tage30, tage: [{ tag: "2026-12-10", besucher: 6 }, …] }
//
// GoatCounter zählt einen Besucher je Unterseite einmal in 8 Stunden. Wer drei Spiele öffnet, steht dort also dreimal.
import { createClient } from "npm:@supabase/supabase-js@2.45.4";

const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, { auth: { persistSession: false } });
const GC = "https://twoyears.goatcounter.com";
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
  let r: Response;
  try {
    r = await fetch(`${GC}/api/v0/stats/total?start=${encodeURIComponent(start.toISOString())}&end=${encodeURIComponent(jetzt.toISOString())}`,
      { headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" } });
  } catch (_) { return antwort(502, { message: "GoatCounter nicht erreichbar" }); }
  if (!r.ok) return antwort(502, { message: "GoatCounter antwortet mit " + r.status });
  const d = await r.json().catch(() => null);
  const tage = (Array.isArray(d?.stats) ? d.stats : [])
    .filter((x: { day?: unknown }) => typeof x?.day === "string")
    .map((x: { day: string; daily?: number }) => ({ tag: x.day.slice(0, 10), besucher: Number(x.daily) || 0 }))
    .sort((a: { tag: string }, b: { tag: string }) => a.tag.localeCompare(b.tag)).slice(-30);
  const summe = (n: number) => tage.slice(-n).reduce((s: number, x: { besucher: number }) => s + x.besucher, 0);
  return antwort(200, { stand: jetzt.toISOString(), heute: summe(1), tage7: summe(7), tage30: summe(30), tage });
});
