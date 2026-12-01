-- LOCAL DEVELOPMENT ONLY: login accounts for the seeded user_profiles (same UUIDs and emails).
-- Every account shares one throwaway dev password, set below. Never use this file in production;
-- there, managers are invited through Supabase Auth and sign-up is switched off.

insert into auth.users (
  instance_id, id, aud, role, email, encrypted_password, email_confirmed_at,
  raw_app_meta_data, raw_user_meta_data, is_super_admin, created_at, updated_at,
  confirmation_token, recovery_token, email_change_token_new, email_change
)
select
  '00000000-0000-0000-0000-000000000000', p.user_id, 'authenticated', 'authenticated', p.email,
  extensions.crypt('brightwave-dev-only-2026', extensions.gen_salt('bf')), now(),
  '{"provider": "email", "providers": ["email"]}'::jsonb,
  jsonb_build_object('full_name', p.full_name), false, now(), now(),
  '', '', '', ''
from user_profiles p
on conflict (id) do nothing;

insert into auth.identities (
  id, user_id, provider_id, identity_data, provider, last_sign_in_at, created_at, updated_at
)
select
  gen_random_uuid(), p.user_id, p.user_id::text,
  jsonb_build_object('sub', p.user_id::text, 'email', p.email, 'email_verified', true),
  'email', now(), now(), now()
from user_profiles p
on conflict (provider_id, provider) do nothing;
