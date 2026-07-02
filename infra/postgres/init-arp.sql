-- Create a dedicated database for the LangGraph Postgres checkpointer.
-- Runs once on first Postgres init (alongside Langfuse's default `postgres` DB).
SELECT 'CREATE DATABASE arp'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'arp')\gexec
