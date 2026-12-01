-- Manna – Schutz und Grenzen (Migration „schutz_und_grenzen“, ab Version 1.36.0)
-- Eingespielt am 01.12.2026 (direkt nach dem Veröffentlichen von 1.36.0).
--
-- Reihenfolge: erst App 1.36.0 veröffentlichen, dann dieses SQL. Die App 1.36.0 kennt die neuen Grenzen
-- (sie schickt höchstens 500 KB pro Eintrag). Ältere Apps funktionieren weiter, bekommen bei sehr großen Einträgen
-- aber eine Fehlermeldung statt eines Abgleichs.
--
-- Warum: Bisher durfte ein einziges Konto rund 2 GB ablegen (2000 Einträge à 1 MB + 100 MB Bilder). Die Datenbank im
-- kostenlosen Tarif fasst 500 MB. Ein Störer mit einer Wegwerf-Adresse hätte das Projekt damit auf „nur lesen“ zwingen
-- können. Dann gingen Login, Abgleich und Einreichen für alle nicht mehr.
--
-- Was sich ändert:
--   1. Abgleich pro Konto: höchstens 500 KB pro Eintrag, 5 MB für alle Einträge zusammen, 150 Bilder und 30 MB Bilder.
--   2. Abgleich für alle zusammen: Sind die beiden Abgleich-Tabellen zusammen größer als 300 MB, wird nichts Neues mehr
--      angenommen (Löschen geht immer). So bleibt immer Platz für Login, Einreichen und Daumen.
--   3. Gleichzeitige Anfragen desselben Kontos werden nacheinander gezählt (Sperre pro Konto), damit niemand die
--      Grenzen mit vielen parallelen Anfragen überspringt. Gilt für Abgleich, Bilder, Daumen und Klicks.
--   4. Notbremse beim Einreichen: Die gemeinsame Grenze (200 pro Stunde für alle) gilt nur noch für neue Konten
--      (jünger als 3 Tage) und liegt dort bei 30 pro Stunde. Vorher konnten 40 Wegwerf-Konten das Einreichen für alle
--      sperren. Die Grenze pro Konto (5 in 24 Stunden) bleibt.
--   5. daumen_zahlen() liefert höchstens 2000 Spiele (die mit den meisten Daumen). Erfundene Spiel-Kennungen eines
--      Störers können die Antwort so nicht unbegrenzt aufblähen.
--   6. Index für einreichungen.user_id (Hinweis aus dem Supabase-Performance-Check).
--
-- Grenzen auf einen Blick: siehe supabase/README.md („Grenzen, Stand jetzt“).

-- ---------- 1.–3. Abgleich ----------
alter table public.sync_eintraege drop constraint if exists sync_eintraege_daten_check;
alter table public.sync_eintraege add constraint sync_eintraege_daten_check
  check (daten is null or octet_length(daten::text) <= 500000) not valid;

create or replace function privat.sync_voll() returns boolean
language sql stable security definer set search_path = '' as $$
  select pg_total_relation_size('public.sync_eintraege') + pg_total_relation_size('public.sync_bilder') > 300000000
$$;
revoke all on function privat.sync_voll() from public, anon, authenticated;

create or replace function privat.sync_eintrag_pruefen() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  new.geaendert_am := clock_timestamp();
  if new.geloescht then new.daten := null; return new; end if;
  perform pg_advisory_xact_lock(hashtext('sync:' || new.user_id::text));
  if tg_op = 'INSERT' and (select count(*) from public.sync_eintraege where user_id = new.user_id) >= 2000 then
    raise exception 'Zu viele Einträge in diesem Konto.' using errcode = 'P0001';
  end if;
  if (select coalesce(sum(octet_length(e.daten::text)), 0) from public.sync_eintraege e
      where e.user_id = new.user_id and e.schluessel <> new.schluessel) + octet_length(new.daten::text) > 5000000 then
    raise exception 'Der Speicher deines Kontos ist voll. Neue Änderungen bleiben nur auf diesem Gerät.' using errcode = 'P0001';
  end if;
  if privat.sync_voll() then
    raise exception 'Der Abgleich nimmt gerade keine neuen Daten an. Deine Änderungen bleiben auf diesem Gerät.' using errcode = 'P0001';
  end if;
  return new;
end $$;

create or replace function privat.sync_bild_pruefen() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  perform pg_advisory_xact_lock(hashtext('bild:' || new.user_id::text));
  if (select count(*) from public.sync_bilder where user_id = new.user_id) >= 150
     or (select coalesce(sum(length(daten)), 0) from public.sync_bilder where user_id = new.user_id) + length(new.daten) > 30000000
     or privat.sync_voll() then
    raise exception 'Der Bilderspeicher dieses Kontos ist voll.' using errcode = 'P0001';
  end if;
  return new;
end $$;
revoke all on function privat.sync_eintrag_pruefen(), privat.sync_bild_pruefen() from public, anon, authenticated;

-- ---------- 3. Daumen und Klicks ----------
create or replace function privat.daumen_pruefen() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  new.erstellt_am := clock_timestamp();
  perform pg_advisory_xact_lock(hashtext('daumen:' || new.user_id::text));
  if (select count(*) from public.daumen where user_id = new.user_id) >= 3000 then
    raise exception 'Zu viele Daumen in diesem Konto.' using errcode = 'P0001';
  end if;
  return new;
end $$;
revoke all on function privat.daumen_pruefen() from public, anon, authenticated;

create or replace function public.klick_zaehlen(spiel text) returns integer
language plpgsql security definer set search_path = '' as $$
declare n integer;
begin
  if auth.uid() is null then raise exception 'nicht_angemeldet' using errcode = 'P0001'; end if;
  if spiel is null or spiel !~ '^[a-z0-9-]{1,60}$' then raise exception 'ungueltig' using errcode = 'P0001'; end if;
  perform pg_advisory_xact_lock(hashtext('klick:' || auth.uid()::text));
  if not exists (select 1 from public.klicks k where k.user_id = auth.uid() and k.spiel_id = spiel)
     and (select count(*) from public.klicks k where k.user_id = auth.uid()) >= 3000 then
    raise exception 'zu_viele' using errcode = 'P0001';
  end if;
  insert into public.klicks as k (user_id, spiel_id) values (auth.uid(), spiel)
    on conflict (user_id, spiel_id) do update set anzahl = least(k.anzahl + 1, 1000000), zuletzt = now()
    returning k.anzahl into n;
  return n;
end $$;
revoke all on function public.klick_zaehlen(text) from public, anon;
grant execute on function public.klick_zaehlen(text) to authenticated;

-- ---------- 4. Notbremse beim Einreichen nur für neue Konten ----------
-- Läuft vor einreichung_von (Trigger laufen in alphabetischer Reihenfolge), deshalb hier auth.uid() statt new.user_id.
create or replace function privat.einreichung_limit() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if exists (select 1 from auth.users u where u.id = auth.uid() and u.created_at > now() - interval '3 days')
     and (select count(*) from public.einreichungen e join auth.users u on u.id = e.user_id
          where e.erstellt_am > now() - interval '1 hour' and u.created_at > now() - interval '3 days') >= 30 then
    raise exception 'limit_erreicht' using errcode = 'P0001';
  end if;
  return new;
end $$;
revoke all on function privat.einreichung_limit() from public, anon, authenticated;

-- ---------- 5. Daumen-Zahlen begrenzen ----------
create or replace function public.daumen_zahlen() returns table (spiel_id text, anzahl bigint)
language sql stable security definer set search_path = '' as $$
  select d.spiel_id, count(*) as anzahl from public.daumen d group by d.spiel_id order by anzahl desc limit 2000
$$;
revoke all on function public.daumen_zahlen() from public;
grant execute on function public.daumen_zahlen() to anon, authenticated;

-- ---------- 6. Index ----------
create index if not exists einreichungen_user_id on public.einreichungen (user_id);
