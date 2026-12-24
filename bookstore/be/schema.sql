CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    balance BIGINT NOT NULL DEFAULT 0 CHECK (balance >= 0),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id),
    terminal TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS stores (
    store_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES users(user_id)
);
CREATE INDEX IF NOT EXISTS stores_owner ON stores(owner_id);
CREATE TABLE IF NOT EXISTS books (
    book_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    publisher TEXT NOT NULL DEFAULT '',
    original_title TEXT NOT NULL DEFAULT '',
    translator TEXT NOT NULL DEFAULT '',
    pub_year TEXT NOT NULL DEFAULT '',
    pages INTEGER CHECK (pages >= 0),
    binding TEXT NOT NULL DEFAULT '',
    isbn TEXT NOT NULL DEFAULT '',
    author_intro TEXT NOT NULL DEFAULT '',
    book_intro TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL DEFAULT '',
    search_title TSVECTOR NOT NULL,
    search_tags TSVECTOR NOT NULL,
    search_content TSVECTOR NOT NULL,
    search_intro TSVECTOR NOT NULL,
    search_all TSVECTOR NOT NULL
);
CREATE INDEX IF NOT EXISTS books_search_all ON books USING GIN(search_all);
CREATE INDEX IF NOT EXISTS books_search_title ON books USING GIN(search_title);
CREATE INDEX IF NOT EXISTS books_search_tags ON books USING GIN(search_tags);
CREATE INDEX IF NOT EXISTS books_search_content ON books USING GIN(search_content);
CREATE INDEX IF NOT EXISTS books_search_intro ON books USING GIN(search_intro);
CREATE TABLE IF NOT EXISTS book_tags (
    book_id TEXT NOT NULL REFERENCES books(book_id),
    tag TEXT NOT NULL,
    PRIMARY KEY (book_id, tag)
);
CREATE TABLE IF NOT EXISTS book_pictures (
    book_id TEXT NOT NULL REFERENCES books(book_id),
    position INTEGER NOT NULL,
    image_data BYTEA NOT NULL,
    PRIMARY KEY (book_id, position)
);
CREATE TABLE IF NOT EXISTS inventory (
    store_id TEXT NOT NULL REFERENCES stores(store_id),
    book_id TEXT NOT NULL REFERENCES books(book_id),
    price BIGINT NOT NULL CHECK (price >= 0),
    stock_level INTEGER NOT NULL CHECK (stock_level >= 0),
    PRIMARY KEY (store_id, book_id)
);
CREATE INDEX IF NOT EXISTS inventory_book ON inventory(book_id);
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    buyer_id TEXT NOT NULL REFERENCES users(user_id),
    store_id TEXT NOT NULL REFERENCES stores(store_id),
    status TEXT NOT NULL DEFAULT 'pending'
      CHECK (status IN ('pending', 'paid', 'shipped', 'received', 'cancelled')),
    total_price BIGINT NOT NULL CHECK (total_price >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMPTZ NOT NULL,
    paid_at TIMESTAMPTZ,
    shipped_at TIMESTAMPTZ,
    received_at TIMESTAMPTZ,
    cancelled_at TIMESTAMPTZ,
    cancel_reason TEXT
);
CREATE INDEX IF NOT EXISTS orders_buyer_time ON orders(buyer_id, created_at DESC, order_id);
CREATE INDEX IF NOT EXISTS orders_store_time ON orders(store_id, created_at DESC, order_id);
CREATE INDEX IF NOT EXISTS orders_expiry ON orders(expires_at) WHERE status = 'pending';
CREATE TABLE IF NOT EXISTS order_items (
    order_id TEXT NOT NULL REFERENCES orders(order_id),
    book_id TEXT NOT NULL REFERENCES books(book_id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price BIGINT NOT NULL CHECK (unit_price >= 0),
    title TEXT NOT NULL,
    PRIMARY KEY (order_id, book_id)
);
CREATE TABLE IF NOT EXISTS wallet_entries (
    entry_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id),
    order_id TEXT REFERENCES orders(order_id),
    amount BIGINT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('adjustment', 'payment', 'sale')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (order_id, user_id, kind)
);
