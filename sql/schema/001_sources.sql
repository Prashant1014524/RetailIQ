CREATE SCHEMA catalog;
CREATE SCHEMA shopping;
CREATE SCHEMA retail;
CREATE SCHEMA reviews;
CREATE SCHEMA bi;

CREATE TABLE catalog.datasets (
    dataset_id text PRIMARY KEY,
    source_url text NOT NULL,
    currency char(3)
);

CREATE TABLE catalog.releases (
    dataset_id text NOT NULL REFERENCES catalog.datasets,
    checksum char(64) NOT NULL CHECK (checksum ~ '^[0-9a-f]{64}$'),
    current_release boolean NOT NULL DEFAULT false,
    metadata jsonb NOT NULL,
    PRIMARY KEY (dataset_id, checksum)
);
CREATE UNIQUE INDEX one_current_release ON catalog.releases (dataset_id) WHERE current_release;

CREATE TABLE catalog.etl_runs (
    run_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id text NOT NULL,
    checksum char(64) NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    row_count bigint NOT NULL CHECK (row_count > 0),
    FOREIGN KEY (dataset_id, checksum) REFERENCES catalog.releases
);

CREATE TABLE shopping.customers (
    dataset_id text NOT NULL CHECK (dataset_id = 'shopping_snapshot'),
    checksum char(64) NOT NULL,
    customer_id integer NOT NULL CHECK (customer_id > 0),
    age smallint NOT NULL CHECK (age BETWEEN 0 AND 120),
    gender text NOT NULL,
    location text NOT NULL,
    PRIMARY KEY (dataset_id, checksum, customer_id),
    FOREIGN KEY (dataset_id, checksum) REFERENCES catalog.releases
);

CREATE TABLE shopping.observations (
    dataset_id text NOT NULL,
    checksum char(64) NOT NULL,
    customer_id integer NOT NULL,
    item_purchased text NOT NULL,
    category text NOT NULL,
    purchase_amount_usd numeric(18,2) NOT NULL CHECK (purchase_amount_usd > 0),
    size text NOT NULL,
    color text NOT NULL,
    season text NOT NULL,
    review_rating numeric(3,2) CHECK (review_rating BETWEEN 1 AND 5),
    subscription_status boolean NOT NULL,
    shipping_type text NOT NULL,
    discount_applied boolean NOT NULL,
    promo_code_used boolean NOT NULL,
    previous_purchases integer NOT NULL CHECK (previous_purchases >= 0),
    payment_method text NOT NULL,
    frequency_of_purchases text NOT NULL,
    age_group text,
    purchase_frequency_days integer,
    PRIMARY KEY (dataset_id, checksum, customer_id),
    FOREIGN KEY (dataset_id, checksum, customer_id) REFERENCES shopping.customers
);
CREATE INDEX shopping_category ON shopping.observations (checksum, category);

CREATE TABLE retail.customers (
    dataset_id text NOT NULL CHECK (dataset_id = 'online_retail_ii'),
    checksum char(64) NOT NULL,
    customer_id bigint NOT NULL CHECK (customer_id > 0),
    PRIMARY KEY (dataset_id, checksum, customer_id),
    FOREIGN KEY (dataset_id, checksum) REFERENCES catalog.releases
);

CREATE TABLE retail.products (
    dataset_id text NOT NULL CHECK (dataset_id = 'online_retail_ii'),
    checksum char(64) NOT NULL,
    stock_code text NOT NULL,
    PRIMARY KEY (dataset_id, checksum, stock_code),
    FOREIGN KEY (dataset_id, checksum) REFERENCES catalog.releases
);

CREATE TABLE retail.invoices (
    dataset_id text NOT NULL CHECK (dataset_id = 'online_retail_ii'),
    checksum char(64) NOT NULL,
    invoice_no text NOT NULL,
    cancellation boolean NOT NULL,
    PRIMARY KEY (dataset_id, checksum, invoice_no),
    FOREIGN KEY (dataset_id, checksum) REFERENCES catalog.releases
);

CREATE TABLE retail.invoice_lines (
    dataset_id text NOT NULL,
    checksum char(64) NOT NULL,
    source_sheet text NOT NULL,
    source_row integer NOT NULL CHECK (source_row > 1),
    invoice_no text NOT NULL,
    stock_code text NOT NULL,
    customer_id bigint,
    invoice_date timestamp NOT NULL,
    quantity integer NOT NULL,
    unit_price numeric(16,4) NOT NULL,
    country text,
    description text,
    eligible_purchase boolean NOT NULL,
    PRIMARY KEY (dataset_id, checksum, source_sheet, source_row),
    FOREIGN KEY (dataset_id, checksum, invoice_no) REFERENCES retail.invoices,
    FOREIGN KEY (dataset_id, checksum, stock_code) REFERENCES retail.products,
    FOREIGN KEY (dataset_id, checksum, customer_id) REFERENCES retail.customers
);
CREATE INDEX retail_customer_time ON retail.invoice_lines (checksum, customer_id, invoice_date)
    WHERE eligible_purchase;
CREATE INDEX retail_invoice_ref ON retail.invoice_lines (dataset_id, checksum, invoice_no);
CREATE INDEX retail_product_ref ON retail.invoice_lines (dataset_id, checksum, stock_code);

CREATE TABLE reviews.products (
    dataset_id text NOT NULL CHECK (dataset_id = 'womens_clothing_reviews'),
    checksum char(64) NOT NULL,
    clothing_id bigint NOT NULL,
    PRIMARY KEY (dataset_id, checksum, clothing_id),
    FOREIGN KEY (dataset_id, checksum) REFERENCES catalog.releases
);

CREATE TABLE reviews.customer_reviews (
    dataset_id text NOT NULL CHECK (dataset_id = 'womens_clothing_reviews'),
    checksum char(64) NOT NULL,
    review_id bigint NOT NULL,
    clothing_id bigint NOT NULL,
    title text,
    review_text text,
    rating smallint NOT NULL CHECK (rating BETWEEN 1 AND 5),
    sentiment text NOT NULL CHECK (sentiment IN ('negative', 'neutral', 'positive')),
    PRIMARY KEY (dataset_id, checksum, review_id),
    FOREIGN KEY (dataset_id, checksum, clothing_id) REFERENCES reviews.products
);

CREATE TABLE catalog.model_registry (
    model_id text NOT NULL,
    version text NOT NULL,
    dataset_id text NOT NULL,
    checksum char(64) NOT NULL,
    manifest jsonb NOT NULL,
    PRIMARY KEY (model_id, version),
    FOREIGN KEY (dataset_id, checksum) REFERENCES catalog.releases
);
