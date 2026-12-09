-- Manna – Recherchen im Editor (Migration „recherchen“, ab Version 1.48.0)
-- Eingespielt am 09.12.2026 (direkt nach dem Veröffentlichen von 1.48.0). NICHT nochmal ausführen.
--
-- Reihenfolge: erst App 1.48.0 veröffentlichen, dann dieses SQL. Ohne die Tabelle bleibt die Auswahl im Editor einfach ausgeblendet.
--
-- Was es macht:
--   - Tabelle recherchen: zu einer Spiel-ID (Dateiname ohne .txt) eine frei benannte Recherche. Dient nur der Übersicht im Editor.
--   - Lesen, Anlegen, Ändern und Löschen nur mit Admin-Login (privat.ist_admin(), siehe einreichungen-und-admins.sql).
--     Besucher und angemeldete Nutzer ohne Admin-Recht bekommen nichts zu sehen.
--   - Die Inhalte stehen bewusst nur in der Datenbank und nicht in diesem Repo.

create table public.recherchen (
  spiel_id text primary key check (char_length(spiel_id) between 1 and 120),
  recherche text not null check (char_length(btrim(recherche)) between 1 and 80)
);
alter table public.recherchen enable row level security;

revoke all on public.recherchen from anon, authenticated, public;
grant select, insert, update, delete on public.recherchen to authenticated;

create policy "Admin liest" on public.recherchen
  for select to authenticated using (privat.ist_admin());
create policy "Admin legt an" on public.recherchen
  for insert to authenticated with check (privat.ist_admin());
create policy "Admin bearbeitet" on public.recherchen
  for update to authenticated using (privat.ist_admin()) with check (privat.ist_admin());
create policy "Admin löscht" on public.recherchen
  for delete to authenticated using (privat.ist_admin());
