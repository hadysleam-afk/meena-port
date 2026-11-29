-- Meena schema + Row Level Security. Applied by the owner role at startup (idempotent).
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'meena_app') THEN
    CREATE ROLE meena_app NOLOGIN NOBYPASSRLS NOSUPERUSER NOCREATEROLE NOCREATEDB;
  END IF;
END $$;
GRANT meena_app TO CURRENT_USER;
GRANT USAGE ON SCHEMA public TO meena_app;

CREATE TABLE IF NOT EXISTS users(id SERIAL PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN('admin','officer','agent')), pw TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ports(id SERIAL PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, name_ar TEXT, sea TEXT, lat DOUBLE PRECISION, lon DOUBLE PRECISION, berths INTEGER DEFAULT 0, capacity_teu INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS vessels(id SERIAL PRIMARY KEY, name TEXT NOT NULL, imo TEXT, flag TEXT, kind TEXT, port_id INTEGER REFERENCES ports(id), status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN('scheduled','arrived','berthed','departed')), eta TEXT, berth TEXT, teu_capacity INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS containers(id SERIAL PRIMARY KEY, number TEXT UNIQUE NOT NULL, ctype TEXT NOT NULL, seal TEXT, vessel_id INTEGER REFERENCES vessels(id), port_id INTEGER REFERENCES ports(id), owner_id INTEGER REFERENCES users(id), status TEXT NOT NULL DEFAULT 'on_vessel' CHECK(status IN('on_vessel','discharged','in_yard','customs_hold','released','gated_out')), location TEXT, weight_kg INTEGER DEFAULT 0, created_at TIMESTAMPTZ DEFAULT now(), updated_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE IF NOT EXISTS items(id SERIAL PRIMARY KEY, container_id INTEGER NOT NULL REFERENCES containers(id) ON DELETE CASCADE, description TEXT NOT NULL, hs_code TEXT, qty INTEGER DEFAULT 1, origin TEXT, compliance TEXT NOT NULL DEFAULT 'clear', matches TEXT DEFAULT '[]', decision TEXT, decided_by TEXT, decided_at TIMESTAMPTZ, note TEXT);
CREATE TABLE IF NOT EXISTS events(id SERIAL PRIMARY KEY, container_id INTEGER NOT NULL REFERENCES containers(id) ON DELETE CASCADE, at TIMESTAMPTZ DEFAULT now(), text TEXT NOT NULL, actor TEXT);
CREATE INDEX IF NOT EXISTS ix_c_status ON containers(status); CREATE INDEX IF NOT EXISTS ix_c_port ON containers(port_id); CREATE INDEX IF NOT EXISTS ix_c_owner ON containers(owner_id);
CREATE INDEX IF NOT EXISTS ix_i_c ON items(container_id); CREATE INDEX IF NOT EXISTS ix_e_c ON events(container_id);

-- identity helpers (read the per-request settings; empty means anonymous)
CREATE OR REPLACE FUNCTION app_role() RETURNS text LANGUAGE sql STABLE AS $$ SELECT coalesce(nullif(current_setting('app.role', true), ''), 'none') $$;
CREATE OR REPLACE FUNCTION app_uid() RETURNS integer LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('app.user_id', true), '')::integer $$;

-- narrow SECURITY DEFINER doors used before a session exists (login, session check)
CREATE OR REPLACE FUNCTION auth_lookup(p_username text) RETURNS TABLE(id integer, username text, name text, role text, pw text)
  LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$ SELECT u.id, u.username, u.name, u.role, u.pw FROM users u WHERE u.username = p_username $$;
CREATE OR REPLACE FUNCTION auth_user(p_id integer) RETURNS TABLE(id integer, username text, name text, role text)
  LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$ SELECT u.id, u.username, u.name, u.role FROM users u WHERE u.id = p_id $$;
CREATE OR REPLACE FUNCTION auth_demo(p_role text) RETURNS TABLE(id integer, username text, name text, role text)
  LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$ SELECT u.id, u.username, u.name, u.role FROM users u WHERE u.role = p_role AND u.username = p_role $$;
REVOKE ALL ON FUNCTION auth_lookup(text), auth_user(integer), auth_demo(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_lookup(text), auth_user(integer), auth_demo(text), app_role(), app_uid() TO meena_app;

ALTER TABLE users ENABLE ROW LEVEL SECURITY;      ALTER TABLE users FORCE ROW LEVEL SECURITY;
ALTER TABLE ports ENABLE ROW LEVEL SECURITY;      ALTER TABLE ports FORCE ROW LEVEL SECURITY;
ALTER TABLE vessels ENABLE ROW LEVEL SECURITY;    ALTER TABLE vessels FORCE ROW LEVEL SECURITY;
ALTER TABLE containers ENABLE ROW LEVEL SECURITY; ALTER TABLE containers FORCE ROW LEVEL SECURITY;
ALTER TABLE items ENABLE ROW LEVEL SECURITY;      ALTER TABLE items FORCE ROW LEVEL SECURITY;
ALTER TABLE events ENABLE ROW LEVEL SECURITY;     ALTER TABLE events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON users, ports, vessels, containers, items, events FROM meena_app;
GRANT SELECT ON users, ports, vessels, containers, items, events TO meena_app;
GRANT INSERT ON vessels, containers, items TO meena_app;
-- column-level UPDATE: only the fields the app really changes (owner, number, container_id... are immutable)
GRANT UPDATE (status) ON vessels TO meena_app;
GRANT UPDATE (status, location, updated_at) ON containers TO meena_app;
GRANT UPDATE (decision, decided_by, decided_at, note) ON items TO meena_app;
GRANT INSERT, UPDATE, DELETE ON ports TO meena_app;
GRANT INSERT ON events TO meena_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO meena_app;

DO $$ DECLARE r record; BEGIN
  FOR r IN SELECT policyname, tablename FROM pg_policies WHERE schemaname = 'public' LOOP
    EXECUTE format('DROP POLICY %I ON %I', r.policyname, r.tablename);
  END LOOP;
END $$;

-- users: a person sees only their own row; admins see all. No writes through the app role.
CREATE POLICY users_select ON users FOR SELECT TO meena_app USING (app_role() = 'admin' OR id = app_uid());
-- ports: any signed-in role reads; only admin writes
CREATE POLICY ports_select ON ports FOR SELECT TO meena_app USING (app_role() IN ('admin','officer','agent'));
CREATE POLICY ports_write  ON ports FOR ALL    TO meena_app USING (app_role() = 'admin') WITH CHECK (app_role() = 'admin');
-- vessels: any signed-in role reads; admin and agent add; admin and officer change status
CREATE POLICY vessels_select ON vessels FOR SELECT TO meena_app USING (app_role() IN ('admin','officer','agent'));
CREATE POLICY vessels_insert ON vessels FOR INSERT TO meena_app WITH CHECK (app_role() IN ('admin','agent'));
CREATE POLICY vessels_update ON vessels FOR UPDATE TO meena_app USING (app_role() IN ('admin','officer')) WITH CHECK (app_role() IN ('admin','officer'));
-- containers: admin and customs see all; a shipping agent sees and changes ONLY their own consignments
CREATE POLICY containers_select ON containers FOR SELECT TO meena_app USING (app_role() IN ('admin','officer') OR (app_role() = 'agent' AND owner_id = app_uid()));
CREATE POLICY containers_insert ON containers FOR INSERT TO meena_app WITH CHECK (app_role() = 'admin' OR (app_role() = 'agent' AND owner_id = app_uid()));
CREATE POLICY containers_update ON containers FOR UPDATE TO meena_app
  USING (app_role() IN ('admin','officer') OR (app_role() = 'agent' AND owner_id = app_uid() AND status NOT IN ('released','gated_out')))
  WITH CHECK (app_role() IN ('admin','officer') OR (app_role() = 'agent' AND owner_id = app_uid() AND status NOT IN ('released','gated_out','customs_hold')));
-- items: visible when their container is visible (the sub-select is itself filtered by RLS); only admin/officer record customs decisions
CREATE POLICY items_select ON items FOR SELECT TO meena_app USING (EXISTS (SELECT 1 FROM containers c WHERE c.id = items.container_id));
CREATE POLICY items_insert ON items FOR INSERT TO meena_app WITH CHECK (app_role() IN ('admin','agent') AND EXISTS (SELECT 1 FROM containers c WHERE c.id = items.container_id));
CREATE POLICY items_update ON items FOR UPDATE TO meena_app USING (app_role() IN ('admin','officer') AND EXISTS (SELECT 1 FROM containers c WHERE c.id = items.container_id)) WITH CHECK (app_role() IN ('admin','officer') AND EXISTS (SELECT 1 FROM containers c WHERE c.id = items.container_id));
-- events: append-only audit log, visible with the container; nobody can edit or delete it through the app role
CREATE POLICY events_select ON events FOR SELECT TO meena_app USING (EXISTS (SELECT 1 FROM containers c WHERE c.id = events.container_id));
CREATE POLICY events_insert ON events FOR INSERT TO meena_app WITH CHECK (app_role() IN ('admin','officer','agent') AND EXISTS (SELECT 1 FROM containers c WHERE c.id = events.container_id));
