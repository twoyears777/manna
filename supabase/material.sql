-- Manna – Material-PDFs zu Spielen (Migration „material_pdfs“, ab Version 1.39.0)
-- Eingespielt am 03.12.2026 (direkt nach dem Veröffentlichen von 1.39.0), Funktion „material“ ebenso.
--
-- Reihenfolge: erst App 1.39.0 veröffentlichen, dann dieses SQL, dann die Funktion „material“ (supabase/functions/material/).
-- Ältere Apps zeigen die Downloads einfach nicht an.
--
-- Was es macht:
--   - Speicherbereich „material“: öffentlich lesbar (Download-Knöpfe in der App), nur PDF, höchstens 20 MB pro Datei.
--   - Hochladen, Ersetzen, Löschen und Auflisten nur mit Admin-Login (privat.ist_admin(), siehe einreichungen-und-admins.sql),
--     also über den Editor.
--   - Claude-Zugang: kurzlebige Freigaben (Tabelle privat.material_freigaben). Claude legt über die Supabase-Verbindung
--     eine Freigabe an (gilt 30 Minuten) und lädt damit über die Funktion „material“ hoch. Ohne gültige Freigabe nimmt
--     die Funktion nichts an. Es gibt keinen dauerhaften Schlüssel, der irgendwo liegen müsste.

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('material', 'material', true, 20971520, array['application/pdf'])
on conflict (id) do update set public = excluded.public, file_size_limit = excluded.file_size_limit, allowed_mime_types = excluded.allowed_mime_types;

create policy material_admin_lesen on storage.objects for select to authenticated
  using (bucket_id = 'material' and privat.ist_admin());
create policy material_admin_hochladen on storage.objects for insert to authenticated
  with check (bucket_id = 'material' and privat.ist_admin());
create policy material_admin_aendern on storage.objects for update to authenticated
  using (bucket_id = 'material' and privat.ist_admin()) with check (bucket_id = 'material' and privat.ist_admin());
create policy material_admin_loeschen on storage.objects for delete to authenticated
  using (bucket_id = 'material' and privat.ist_admin());

-- Freigaben für Claude
create table privat.material_freigaben (
  token uuid primary key default gen_random_uuid(),
  erstellt_am timestamptz not null default now(),
  gueltig_bis timestamptz not null default now() + interval '30 minutes'
);
alter table privat.material_freigaben enable row level security;
revoke all on privat.material_freigaben from public, anon, authenticated;

-- Prüft eine Freigabe und räumt abgelaufene weg. Nur die Funktion „material“ (service_role) darf das aufrufen.
create or replace function public.material_freigabe_pruefen(t uuid) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  delete from privat.material_freigaben where gueltig_bis < now() - interval '1 day';
  return exists (select 1 from privat.material_freigaben where token = t and gueltig_bis > now());
end $$;
revoke all on function public.material_freigabe_pruefen(uuid) from public, anon, authenticated;
grant execute on function public.material_freigabe_pruefen(uuid) to service_role;

-- So legt Claude eine Freigabe an (über die Supabase-Verbindung, execute_sql):
--   insert into privat.material_freigaben default values returning token;
