CREATE DATABASE progpt_db;
CREATE DATABASE vector_db;
CREATE DATABASE db_history;

\connect progpt_db
CREATE EXTENSION IF NOT EXISTS vector;

\connect vector_db
CREATE EXTENSION IF NOT EXISTS vector;

\connect db_history
CREATE EXTENSION IF NOT EXISTS vector;