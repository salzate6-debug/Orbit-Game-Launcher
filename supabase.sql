-- Ejecutar una vez en el editor SQL del proyecto de Orbit.
create table public.orbit_news (
  user_id uuid primary key references auth.users(id) on delete cascade,
  subscribed_at timestamptz not null default now()
);
alter table public.orbit_news enable row level security;
revoke all on public.orbit_news from public, anon, authenticated;
grant select, delete on public.orbit_news to authenticated;
grant insert (user_id) on public.orbit_news to authenticated;
create policy read_own on public.orbit_news for select to authenticated using (auth.uid() = user_id);
create policy insert_own on public.orbit_news for insert to authenticated with check (auth.uid() = user_id);
create policy delete_own on public.orbit_news for delete to authenticated using (auth.uid() = user_id);

-- Solo el proceso administrativo puede consultar los correos verificados.
create function public.orbit_recipients() returns table(email text)
language sql stable security definer set search_path = ''
as $$
 select distinct u.email::text from auth.users u
 join public.orbit_news n on n.user_id=u.id
 where u.email_confirmed_at is not null and u.deleted_at is null
 order by 1
$$;
revoke all on function public.orbit_recipients() from public, anon, authenticated;
grant execute on function public.orbit_recipients() to service_role;
