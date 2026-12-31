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

-- Q5: what does this shelf sell, with every offer? Read at each search.
-- It repeats data of Q1 and Q3 on purpose: one search costs 4 reads (one per bucket) instead of one read per product.
CREATE TABLE IF NOT EXISTS soukflow.offers_by_category (
  category text, bucket int, product_id text, shop text, offer_id text,
  name text, brand text, specs map<text, text>,
  price decimal, in_stock boolean, url text, seen_on date,
  fair_price decimal, fair_low decimal, fair_high decimal,
  PRIMARY KEY ((category, bucket), product_id, shop, offer_id)
);

-- The shelf of a product, to find its neighbours: read when its page is opened.
ALTER TABLE soukflow.offers_by_product ADD IF NOT EXISTS (category text static);

-- Q6: what does the shop hold? Read when the site opens: one partition, one row per shelf.
-- Counting thousands of products at each visit would be slow, so db/summary.py counts them once after each loading.
CREATE TABLE IF NOT EXISTS soukflow.shelves_by_site (
  site text, category text, products int, min_price decimal, max_price decimal, choices text, seen_on date,
  price_error int,  -- median error of the estimates in %, empty when the shelf shows none
  PRIMARY KEY ((site), category)
);
ALTER TABLE soukflow.shelves_by_site ADD IF NOT EXISTS (price_error int);
