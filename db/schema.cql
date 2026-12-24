-- One table per question. RF=1 because there is one node; it becomes 3 for the failure demo.
CREATE KEYSPACE IF NOT EXISTS soukflow
  WITH replication = {'class': 'NetworkTopologyStrategy', 'dc1': 1};

-- Q1: which products are in this category?
CREATE TABLE IF NOT EXISTS soukflow.products_by_category (
  category text, bucket int, product_id text,
  name text, brand text, specs map<text, text>,
  PRIMARY KEY ((category, bucket), product_id)
);

-- Q2: which products does this brand have in this category?
CREATE TABLE IF NOT EXISTS soukflow.products_by_brand (
  category text, brand text, product_id text,
  name text,
  PRIMARY KEY ((category, brand), product_id)
);

-- Q3: who sells this product now?
CREATE TABLE IF NOT EXISTS soukflow.offers_by_product (
  product_id text, shop text, offer_id text,
  name text, condition text,  -- new or used: never compare the two
  price decimal, in_stock boolean, url text, seen_on date,
  PRIMARY KEY ((product_id), shop, offer_id)
);

-- Q4: how has the price of this offer changed? Newest day first.
CREATE TABLE IF NOT EXISTS soukflow.price_history_by_offer (
  shop text, offer_id text, day date,
  price decimal, in_stock boolean,
  PRIMARY KEY ((shop, offer_id), day)
) WITH CLUSTERING ORDER BY (day DESC);

-- For a database created at step 1, before these columns existed.
ALTER TABLE soukflow.offers_by_product ADD IF NOT EXISTS (name text, condition text);

-- Fair price of the product. STATIC = one value for the whole partition, not one per offer:
-- it is read together with the offers, without another table or another query.
ALTER TABLE soukflow.offers_by_product
  ADD IF NOT EXISTS (fair_price decimal static, fair_low decimal static, fair_high decimal static);
