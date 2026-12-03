// Manna – Funktion „material“ (ab Version 1.39.0): Claude lädt hierüber Material-PDFs hoch, ersetzt und löscht sie.
// Zugang nur mit einer kurzlebigen Freigabe aus privat.material_freigaben (Kopfzeile „x-material-freigabe“),
// siehe supabase/material.sql. Eingespielt mit verify_jwt = false, weil die Freigabe selbst geprüft wird.
//
//   GET    ?ordner=<spiel-id>           Dateien auflisten (ohne ordner: alle Ordner)
//   PUT    ?pfad=<spiel-id>/<name>.pdf  PDF hochladen (Inhalt = PDF, vorhandene Datei wird nicht überschrieben)
//   DELETE ?pfad=<spiel-id>/<name>.pdf  Datei löschen
import { createClient } from "npm:@supabase/supabase-js@2.45.4";

const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, { auth: { persistSession: false } });
const BUCKET = "material", MAX = 20 * 1024 * 1024;
const PFAD = /^[a-z0-9][a-z0-9-]{0,80}\/[a-z0-9][a-z0-9-]{0,100}\.pdf$/;
const ORDNER = /^[a-z0-9][a-z0-9-]{0,80}$/;
const antwort = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

Deno.serve(async (req) => {
  const t = req.headers.get("x-material-freigabe") || "";
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(t)) return antwort(401, { fehler: "Freigabe fehlt" });
  const { data: ok, error } = await sb.rpc("material_freigabe_pruefen", { t });
  if (error || ok !== true) return antwort(401, { fehler: "Freigabe ungültig oder abgelaufen" });

  const url = new URL(req.url), pfad = url.searchParams.get("pfad") || "", ordner = url.searchParams.get("ordner") || "";
  if (req.method === "GET") {
    if (ordner && !ORDNER.test(ordner)) return antwort(400, { fehler: "ordner ungültig" });
    const { data, error } = await sb.storage.from(BUCKET).list(ordner, { limit: 1000, sortBy: { column: "name", order: "asc" } });
    if (error) return antwort(500, { fehler: error.message });
    return antwort(200, (data || []).map((d) => ({ name: d.name, groesse: d.metadata?.size ?? null, geaendert: d.updated_at ?? null })));
  }
  if (!PFAD.test(pfad)) return antwort(400, { fehler: "pfad ungültig (z. B. arche-noah/spielkarten-a1b2c3d4.pdf)" });
  if (req.method === "PUT") {
    const daten = new Uint8Array(await req.arrayBuffer());
    if (daten.length > MAX) return antwort(413, { fehler: "zu groß (höchstens 20 MB)" });
    if (new TextDecoder().decode(daten.slice(0, 5)) !== "%PDF-") return antwort(415, { fehler: "keine PDF" });
    const { error } = await sb.storage.from(BUCKET).upload(pfad, daten, { contentType: "application/pdf", cacheControl: "3600", upsert: false });
    if (error) return antwort(409, { fehler: error.message });
    return antwort(201, { pfad, url: `${Deno.env.get("SUPABASE_URL")}/storage/v1/object/public/${BUCKET}/${pfad}` });
  }
  if (req.method === "DELETE") {
    const { error } = await sb.storage.from(BUCKET).remove([pfad]);
    if (error) return antwort(500, { fehler: error.message });
    return antwort(200, { geloescht: pfad });
  }
  return antwort(405, { fehler: "nur GET, PUT, DELETE" });
});
