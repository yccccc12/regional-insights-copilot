-- Lets the backend look up ONE user's role and region after verifying their login token.
--
-- The agent's role (copilot_readonly) cannot read user_profiles on purpose (emails belong to the
-- auth layer). This SECURITY DEFINER function exposes only role and region_id for a given user id.
-- The agent cannot call it: the SQL guardrail rejects every function call, and it is not a table.

create or replace function public.profile_for(p_user_id uuid)
returns table (role text, region_id smallint)
language sql
stable
security definer
set search_path = public
as $$
  select p.role, p.region_id from public.user_profiles p where p.user_id = p_user_id
$$;

revoke all on function public.profile_for(uuid) from public;
do $$
begin
  if exists (select from pg_roles where rolname = 'anon') then
    revoke all on function public.profile_for(uuid) from anon;
  end if;
  if exists (select from pg_roles where rolname = 'authenticated') then
    revoke all on function public.profile_for(uuid) from authenticated;
  end if;
end $$;
grant execute on function public.profile_for(uuid) to copilot_readonly;
