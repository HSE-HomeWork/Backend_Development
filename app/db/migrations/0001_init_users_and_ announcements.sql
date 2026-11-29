CREATE TABLE IF NOT EXISTS users (
    id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name VARCHAR(120) NOT NULL,
    last_name VARCHAR(120) NOT NULL,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    violations_qty INT NOT NULL DEFAULT 0 CHECK (violations_qty >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS announcements(
    id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users (id),
    name VARCHAR(120) NOT NULL,
    description TEXT,
    category INT NOT NULL,
    images_qty INT NOT NULL DEFAULT 0 CHECK (images_qty >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);



