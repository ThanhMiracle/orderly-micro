-- Development only. Each service has its own role and private schema.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
DO $$
DECLARE svc text;
BEGIN
  FOREACH svc IN ARRAY ARRAY['auth','products','inventory','orders','payments','shipping','notifications']
  LOOP
    EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L', svc, 'local_' || svc);
    EXECUTE format('CREATE SCHEMA %I AUTHORIZATION %I', svc, svc);
    EXECUTE format('ALTER ROLE %I SET search_path TO %I', svc, svc);
  END LOOP;
END $$;
