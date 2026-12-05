#!/bin/bash
# Creates Fineract's own databases (mirrors apache/fineract config/docker/postgresql/docker-entrypoint-initdb.d/01-init.sh).
# FINFORALL code never connects to these databases: Fineract is reached through its REST API only.
set -e
export PGPASSWORD=$POSTGRES_PASSWORD
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE USER $FINERACT_DB_USER WITH PASSWORD '$FINERACT_DB_PASS';
    CREATE DATABASE fineract_tenants;
    CREATE DATABASE fineract_default;
    GRANT ALL PRIVILEGES ON DATABASE fineract_tenants TO $FINERACT_DB_USER;
    GRANT ALL PRIVILEGES ON DATABASE fineract_default TO $FINERACT_DB_USER;
    \c fineract_tenants
    GRANT ALL ON SCHEMA public TO $FINERACT_DB_USER;
    \c fineract_default
    GRANT ALL ON SCHEMA public TO $FINERACT_DB_USER;
EOSQL
