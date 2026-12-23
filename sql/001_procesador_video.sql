-- V.I.T.A. — procesador de video en la app (etapa A: worker local)
-- Tabla public.glosas_usuario. Ejecutar en el SQL Editor de Supabase, por partes
-- y en orden: 1 → 2 → 3. La parte 2 va SOLA: un valor nuevo de un enum no se
-- puede usar en la misma transacción en que se agrega.
-- El worker usa la service role key: no le afectan las RLS ni los permisos por columna.
--
-- Esquema real (diagnóstico del 12-oct-2026):
--   estado   : enum estado_glosa  (procesando, listo, error, cancelado), default 'procesando'
--   calidad  : enum calidad_glosa (ALTA, MEDIA, BAJA, RECHAZAR)
--   storage_video_path ya existe → la usa el worker (no se crea video_path)
--   storage_path        = ruta del JSON (la que usa la app)
--   trigger trg_glosas_usuario_actualizado (BEFORE UPDATE) mantiene actualizado_en
--   bucket usuarios: video/mp4, video/quicktime, video/webm, application/json; 200 MB
--
-- Estados del procesador: pendiente → procesando → listo | rechazado | error.
-- calidad = veredicto del wrapper (RECHAZAR en los rechazados, null si hubo error técnico).

-- ─────────────────────────────────────────────────────────────────────────────
-- Parte 1 — diagnóstico (solo lectura; ejecutado el 12-oct-2026).
-- ─────────────────────────────────────────────────────────────────────────────
select jsonb_build_object(
  '1a_estado', (select jsonb_object_agg(coalesce(estado::text, '<null>'), n)
                from (select estado, count(*) n from public.glosas_usuario group by estado) t),
  '1a_calidad', (select jsonb_object_agg(coalesce(calidad::text, '<null>'), n)
                 from (select calidad, count(*) n from public.glosas_usuario group by calidad) t),
  '1a_enums', (select jsonb_object_agg(typname, valores)
               from (select t.typname, jsonb_agg(e.enumlabel order by e.enumsortorder) valores
                     from pg_type t join pg_enum e on e.enumtypid = t.oid
                     group by t.typname) x),
  '1b_columnas', (select jsonb_agg(jsonb_build_object(
                     'columna', column_name, 'tipo', data_type, 'udt', udt_name,
                     'nulo', is_nullable, 'defecto', column_default)
                   order by ordinal_position)
                  from information_schema.columns
                  where table_schema = 'public' and table_name = 'glosas_usuario'),
  '1c_restricciones', (select jsonb_agg(jsonb_build_object(
                          'nombre', conname, 'def', pg_get_constraintdef(oid)))
                       from pg_constraint
                       where conrelid = 'public.glosas_usuario'::regclass),
  '1c_triggers', (select jsonb_agg(jsonb_build_object(
                     'nombre', tgname, 'def', pg_get_triggerdef(oid)))
                  from pg_trigger
                  where tgrelid = 'public.glosas_usuario'::regclass and not tgisinternal),
  '1e_buckets', (select jsonb_agg(jsonb_build_object(
                    'id', id, 'public', public,
                    'file_size_limit', file_size_limit,
                    'allowed_mime_types', allowed_mime_types))
                 from storage.buckets)
) as diagnostico;

-- 1d. Políticas RLS de la tabla y del bucket (revisadas el 12-oct-2026:
-- usuarios_insert_propio ya cubre usuarios/{uid}/videos/).
select tablename, policyname, cmd, roles, qual, with_check
from pg_policies
where (schemaname = 'public' and tablename = 'glosas_usuario')
   or (schemaname = 'storage' and tablename = 'objects')
order by tablename, cmd;

-- ─────────────────────────────────────────────────────────────────────────────
-- Parte 2 — valores nuevos del enum estado_glosa. EJECUTAR SOLA.
-- (procesando y error ya existen; if not exists los deja igual.)
-- ─────────────────────────────────────────────────────────────────────────────
alter type public.estado_glosa add value if not exists 'pendiente';
alter type public.estado_glosa add value if not exists 'procesando';
alter type public.estado_glosa add value if not exists 'rechazado';
alter type public.estado_glosa add value if not exists 'error';

-- ─────────────────────────────────────────────────────────────────────────────
-- Parte 3 — columnas nuevas y protección de los campos que solo escribe el worker.
-- ─────────────────────────────────────────────────────────────────────────────
alter table public.glosas_usuario
  add column if not exists mensajes     jsonb,
  add column if not exists procesado_en timestamptz,
  add column if not exists promovida_en timestamptz,
  add column if not exists json_sha256  text;   -- hash del JSON que subió el worker; promover_glosa.py lo verifica

-- 3a. UPDATE: el usuario solo puede renombrar (nombre, storage_path) y hacer el
-- borrado suave (eliminado_en), que es lo que hace glosas_service.dart.
-- El trigger de actualizado_en no necesita permiso de columna.
revoke update on public.glosas_usuario from authenticated;
grant update (nombre, storage_path, eliminado_en) on public.glosas_usuario to authenticated;

-- 3b. INSERT: un trigger fuerza los campos del worker. Con storage_video_path la
-- fila entra como pendiente y sin calidad; sin video (Subir JSON, modo
-- desarrollador) entra como listo. En ningún caso el usuario fija mensajes,
-- procesado_en, promovida_en ni json_sha256.
create or replace function public.glosas_usuario_antes_insertar()
returns trigger
language plpgsql
as $$
begin
  new.mensajes     := null;
  new.procesado_en := null;
  new.promovida_en := null;
  new.json_sha256  := null;
  if new.storage_video_path is not null then
    new.estado   := 'pendiente';
    new.calidad  := null;
    new.n_frames := null;
  else
    new.estado := 'listo';
  end if;
  return new;
end;
$$;

drop trigger if exists glosas_usuario_antes_insertar on public.glosas_usuario;
create trigger glosas_usuario_antes_insertar
  before insert on public.glosas_usuario
  for each row execute function public.glosas_usuario_antes_insertar();
