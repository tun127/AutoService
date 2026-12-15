CREATE TABLE IF NOT EXISTS schema_versions(version int primary key, installed timestamptz default now());
INSERT INTO schema_versions(version) VALUES (1) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS staff(digest text primary key, subject text unique not null, role text not null check(role in ('admin','desk','repair','after','review')),enabled boolean default true);
CREATE TABLE IF NOT EXISTS vehicle(ref text primary key,model text not null,edition text not null,delivered date not null);
CREATE TABLE IF NOT EXISTS capacity(id uuid primary key,kind text not null check(kind in ('bay','tow')),resource text not null,starts timestamptz not null,ends timestamptz not null,check(ends>starts),unique(kind,resource,starts));
CREATE TABLE IF NOT EXISTS tariff(model text,topic text,scope text,low numeric(12,2),high numeric(12,2),minutes integer,expires date,primary key(model,topic,scope),check(high>=low and low>=0 and minutes>0));
CREATE TABLE IF NOT EXISTS orders(id uuid primary key,vehicle text not null references vehicle,topic text not null,service text not null,phase text not null,km int not null check(km>=0),rev int default 0,body jsonb not null,created timestamptz default now(),closed timestamptz);
CREATE UNIQUE INDEX IF NOT EXISTS active_job ON orders(vehicle,service,topic) WHERE phase not in ('closed','cancelled');
CREATE INDEX IF NOT EXISTS history_idx ON orders(vehicle,closed desc);
CREATE TABLE IF NOT EXISTS reservation(slot uuid primary key references capacity,job uuid references orders,kind text,unique(job,kind));
CREATE TABLE IF NOT EXISTS audit(seq bigserial primary key,job uuid,actor text not null,action text not null,revision int,at timestamptz default now(),request uuid unique not null,response jsonb not null,fingerprint text not null);
CREATE TABLE IF NOT EXISTS publications(id uuid primary key,job uuid references orders unique,status text not null,editor text,reviewer text,record jsonb not null,checksum text unique not null,version int default 1,updated timestamptz default now());
CREATE TABLE IF NOT EXISTS drafts(id uuid primary key,actor text,rev int default 0,body jsonb not null,expires timestamptz not null);
CREATE TABLE IF NOT EXISTS analysis(id uuid primary key,actor text,report jsonb not null,created timestamptz default now());

