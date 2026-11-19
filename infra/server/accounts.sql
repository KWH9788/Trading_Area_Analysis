\getenv reader_password READER_PASSWORD
\getenv collector_password COLLECTOR_PASSWORD
CREATE ROLE dashboard LOGIN PASSWORD :'reader_password';
CREATE ROLE collector LOGIN PASSWORD :'collector_password';
REVOKE ALL ON DATABASE trading FROM PUBLIC;
GRANT CONNECT ON DATABASE trading TO dashboard, collector;
GRANT USAGE ON SCHEMA public TO dashboard, collector;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO dashboard, collector;
GRANT INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO collector;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO dashboard, collector;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT INSERT, UPDATE ON TABLES TO collector;
