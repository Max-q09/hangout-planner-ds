-- Run once in the Supabase SQL editor. It creates the two tables the hosted app saves to.
-- Only the server's secret key can use them. Browsers never talk to Supabase.

create table if not exists public.hangout_state (
  id smallint primary key default 1 check (id = 1), -- one row: the whole saved app
  version uuid not null default gen_random_uuid(),  -- changes on every save
  data text,                                        -- the same JSON as the laptop's save file
  saved_at timestamptz not null default now()
);
insert into public.hangout_state (id) values (1) on conflict (id) do nothing;

create table if not exists public.hangout_media (
  id text primary key check (id ~ '^[0-9a-f]{32}$'),
  data text not null, -- base64
  created_at timestamptz not null default now()
);

-- Row level security with no policies shuts out everyone except the secret key.
alter table public.hangout_state enable row level security;
alter table public.hangout_media enable row level security;
revoke all on public.hangout_state, public.hangout_media from anon, authenticated;
grant select, update on public.hangout_state to service_role;
grant select, insert, delete on public.hangout_media to service_role;
