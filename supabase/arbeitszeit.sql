-- Manna – Arbeitszeit im Editor (Migration „arbeitszeit“, ab Version 1.53.0)
-- Eingespielt am 10.12.2026 (direkt nach dem Veröffentlichen von 1.53.0). NICHT nochmal ausführen.
--
-- Reihenfolge: erst App 1.53.0 veröffentlichen, dann dieses SQL. Ohne die Tabelle bleiben die Einträge auf dem Gerät liegen
-- und werden nachgereicht, sobald es sie gibt.
--
-- Was es macht:
--   - Tabelle arbeitszeit: ein Eintrag pro Speichern oder Veröffentlichen eines Spiels im Editor, mit der aktiven Zeit im Formular
--     (Tab vorn, in den letzten 3 Minuten etwas getan), vom Öffnen bis zum Abschicken.
--   - Anlegen, Lesen und Löschen nur mit Admin-Login (privat.ist_admin(), siehe einreichungen-und-admins.sql).
--     Besucher und angemeldete Nutzer ohne Admin-Recht bekommen nichts zu sehen und können nichts eintragen.
--   - Dient der Arbeitszeit im Release-Log: ersetzt ab dem Tag des Einspielens die Pauschale von 5 Minuten pro Spiel.

create table public.arbeitszeit (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  spiel_id text not null check (char_length(spiel_id) between 1 and 120),
  name text not null check (char_length(name) between 1 and 200),
  art text not null check (art in ('neu', 'aus_rohfassung', 'ueberarbeitet', 'rohfassung', 'abgelegt')),
  sekunden integer not null check (sekunden between 1 and 86400),
  begonnen_am timestamptz not null,
  beendet_am timestamptz not null,
  erfasst_am timestamptz not null default now()
);
create index arbeitszeit_beendet_am on public.arbeitszeit (beendet_am);
create index arbeitszeit_user_id on public.arbeitszeit (user_id);
alter table public.arbeitszeit enable row level security;

revoke all on public.arbeitszeit from anon, authenticated, public;
grant select, insert, delete on public.arbeitszeit to authenticated;

create policy "Admin liest" on public.arbeitszeit
  for select to authenticated using (privat.ist_admin());
create policy "Admin legt an" on public.arbeitszeit
  for insert to authenticated with check (privat.ist_admin() and user_id = auth.uid());
create policy "Admin löscht" on public.arbeitszeit
  for delete to authenticated using (privat.ist_admin());
