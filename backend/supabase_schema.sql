create table if not exists public.portfolio_content (
    id text primary key,
    payload jsonb not null,
    updated_at timestamptz not null default now()
);

create table if not exists public.inquiries (
    id uuid primary key default gen_random_uuid(),
    created_at timestamptz not null default now(),
    name text not null,
    email text not null,
    phone text not null default '',
    service text not null default '',
    reference_url text,
    message text not null
);

alter table public.portfolio_content enable row level security;
alter table public.inquiries enable row level security;

revoke all on public.portfolio_content from anon, authenticated;
revoke all on public.inquiries from anon, authenticated;
grant select, insert, update, delete on public.portfolio_content to service_role;
grant select, insert, update, delete on public.inquiries to service_role;

insert into storage.buckets (id, name, public, file_size_limit)
values ('portfolio-media', 'portfolio-media', true, 50000000)
on conflict (id) do update
set public = excluded.public,
    file_size_limit = excluded.file_size_limit;
