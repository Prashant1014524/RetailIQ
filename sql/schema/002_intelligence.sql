ALTER TABLE catalog.model_registry ADD CONSTRAINT model_release_key
    UNIQUE (dataset_id, checksum, model_id, version);

CREATE TABLE catalog.published_models (
    dataset_id text NOT NULL,
    checksum char(64) NOT NULL,
    purpose text NOT NULL CHECK (purpose IN ('segments', 'churn')),
    model_id text NOT NULL,
    version text NOT NULL,
    PRIMARY KEY (dataset_id, checksum, purpose),
    FOREIGN KEY (dataset_id, checksum, model_id, version) REFERENCES catalog.model_registry (dataset_id, checksum, model_id, version)
);

CREATE TABLE shopping.segment_memberships (
    dataset_id text NOT NULL,
    checksum char(64) NOT NULL,
    model_id text NOT NULL,
    version text NOT NULL,
    customer_id integer NOT NULL,
    segment smallint NOT NULL CHECK (segment >= 0),
    segment_name text NOT NULL,
    PRIMARY KEY (dataset_id, checksum, model_id, version, customer_id),
    FOREIGN KEY (dataset_id, checksum, customer_id) REFERENCES shopping.customers,
    FOREIGN KEY (dataset_id, checksum, model_id, version) REFERENCES catalog.model_registry (dataset_id, checksum, model_id, version)
);

CREATE TABLE retail.churn_scores (
    dataset_id text NOT NULL,
    checksum char(64) NOT NULL,
    model_id text NOT NULL,
    version text NOT NULL,
    as_of date NOT NULL,
    customer_id bigint NOT NULL,
    probability numeric(9,7) NOT NULL CHECK (probability BETWEEN 0 AND 1),
    risk text NOT NULL CHECK (risk IN ('High', 'Elevated', 'Lower')),
    monetary_gbp numeric(18,2) NOT NULL CHECK (monetary_gbp > 0),
    PRIMARY KEY (dataset_id, checksum, model_id, version, as_of, customer_id),
    FOREIGN KEY (dataset_id, checksum, customer_id) REFERENCES retail.customers,
    FOREIGN KEY (dataset_id, checksum, model_id, version) REFERENCES catalog.model_registry (dataset_id, checksum, model_id, version)
);
CREATE INDEX churn_priority ON retail.churn_scores (dataset_id, checksum, as_of, risk, probability DESC);

CREATE VIEW bi.segment_observations AS
SELECT f.*, s.segment, s.segment_name, s.model_id, s.version
FROM shopping.segment_memberships s
JOIN bi.shopping_fact f USING (dataset_id, checksum, customer_id)
JOIN catalog.published_models p USING (dataset_id, checksum, model_id, version)
WHERE p.purpose = 'segments';

CREATE VIEW bi.churn_scores AS
SELECT s.*, 90 AS inactivity_horizon_days, 180 AS observation_window_days,
       'GBP'::text AS currency
FROM retail.churn_scores s
JOIN catalog.published_models p USING (dataset_id, checksum, model_id, version)
JOIN catalog.releases r USING (dataset_id, checksum)
WHERE p.purpose = 'churn' AND r.current_release;
