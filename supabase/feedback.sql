-- Manna – Feedback aus der App (Migration „feedback“, ab Version 1.50.0)
-- Eingespielt am 09.12.2026 (direkt nach dem Veröffentlichen von 1.50.0). NICHT nochmal ausführen.
--
-- Reihenfolge: direkt NACH dem Veröffentlichen von 1.50.0 einspielen. Bis dahin scheitert das Abschicken in der App
-- mit dem Hinweis „zu viele Einsendungen“, sonst läuft alles weiter. Die alte App kennt die Tabelle nicht.
--
-- Was es macht:
--   - Tabelle feedback: anonymes Feedback über die Lasche in der App (js/feedback.js). Gespeichert werden nur Text,
--     Seite, App-Version und Datum. Bewusst KEIN Konto und kein Name, auch wenn jemand angemeldet ist.
--   - Besucher (auch ohne Konto) dürfen nur einfügen, und nur die Spalten text, seite, version. Lesen und löschen darf
--     nur der Admin (privat.ist_admin(), Liste im Editor).
--   - Grenzen gegen Spam (Trigger feedback_limit): höchstens 2000 Zeichen pro Feedback (Prüfung an der Spalte),
--     höchstens 40 pro Stunde für alle zusammen und höchstens 2000 Zeilen insgesamt. Darüber lehnt die Datenbank ab,
--     die App zeigt dann „zu viele Einsendungen“.
--   - Aufräumen jede Nacht (pg_cron): alles, was älter als 6 Monate ist, wird gelöscht
--     (so steht es auch in der Datenschutzerklärung). Erledigtes löscht Lukas im Editor sofort.

create table public.feedback (
  id bigint generated always as identity primary key,
  erstellt_am timestamptz not null default now(),
  text text not null check (char_length(btrim(text)) >= 1 and char_length(text) <= 2000),
  seite text check (char_length(seite) <= 120),
  version text check (char_length(version) <= 20)
);
alter table public.feedback enable row level security;

revoke all on public.feedback from anon, authenticated, public;
grant insert (text, seite, version) on public.feedback to anon, authenticated;
grant select, delete on public.feedback to authenticated;

create policy "Jeder darf Feedback schicken" on public.feedback
  for insert to anon, authenticated with check (true);
create policy "Admin liest Feedback" on public.feedback
  for select to authenticated using (privat.ist_admin());
create policy "Admin löscht Feedback" on public.feedback
  for delete to authenticated using (privat.ist_admin());

create or replace function privat.feedback_limit() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if (select count(*) from public.feedback where erstellt_am > now() - interval '1 hour') >= 40
     or (select count(*) from public.feedback) >= 2000 then
    raise exception 'limit_erreicht';
  end if;
  return new;
end $$;
revoke all on function privat.feedback_limit() from public, anon, authenticated;
create trigger feedback_limit before insert on public.feedback
  for each row execute function privat.feedback_limit();

create index feedback_erstellt_am on public.feedback (erstellt_am);

-- Nächtliches Aufräumen um 3:27 Uhr (UTC)
select cron.schedule('feedback-aufraeumen', '27 3 * * *',
  $$delete from public.feedback where erstellt_am < now() - interval '6 months'$$);
