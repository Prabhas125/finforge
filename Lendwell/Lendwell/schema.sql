PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, password TEXT NOT NULL, role TEXT NOT NULL, name TEXT NOT NULL,
 email TEXT UNIQUE, category TEXT, status TEXT NOT NULL, profile TEXT, proof TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
 token TEXT PRIMARY KEY, uid TEXT REFERENCES users, expires INTEGER, csrf TEXT
);
CREATE TABLE IF NOT EXISTS products (category TEXT PRIMARY KEY, enabled INTEGER);
CREATE TABLE IF NOT EXISTS loans (
 id INTEGER PRIMARY KEY, owner TEXT REFERENCES users, category TEXT REFERENCES products,
 amount INTEGER, months INTEGER, income INTEGER, employment TEXT, ifsc TEXT,
 risk TEXT, created TEXT, state TEXT, chosen INTEGER, paid INTEGER DEFAULT 0,
 total INTEGER DEFAULT 0, funded TEXT
);
CREATE TABLE IF NOT EXISTS routes (
 loan INTEGER REFERENCES loans, lender TEXT REFERENCES users, PRIMARY KEY(loan,lender)
);
CREATE TABLE IF NOT EXISTS offers (
 id INTEGER PRIMARY KEY, loan INTEGER REFERENCES loans, lender TEXT REFERENCES users,
 state TEXT, reason TEXT, rate INTEGER, terms TEXT, created TEXT, UNIQUE(loan,lender)
);
CREATE TABLE IF NOT EXISTS transfers (
 id INTEGER PRIMARY KEY, loan INTEGER REFERENCES loans, kind TEXT, amount INTEGER,
 created TEXT, reference TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS documents (
 id INTEGER PRIMARY KEY, loan INTEGER REFERENCES loans, owner TEXT REFERENCES users,
 lender TEXT, name TEXT, cid TEXT UNIQUE, created TEXT
);
CREATE TABLE IF NOT EXISTS blocks (
 height INTEGER PRIMARY KEY, previous TEXT, created TEXT, actor TEXT, loan INTEGER,
 event TEXT, payload TEXT, hash TEXT UNIQUE, signature TEXT
);
CREATE TRIGGER IF NOT EXISTS immutable BEFORE UPDATE ON blocks BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON blocks BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TABLE IF NOT EXISTS notices (
 id INTEGER PRIMARY KEY, uid TEXT REFERENCES users, message TEXT, created TEXT,
 seen INTEGER DEFAULT 0, mail TEXT DEFAULT 'queued'
);
CREATE TABLE IF NOT EXISTS attempts (bucket TEXT, stamp INTEGER);
CREATE INDEX IF NOT EXISTS messages ON notices(uid,id);
CREATE INDEX IF NOT EXISTS history ON blocks(loan,height);
CREATE INDEX IF NOT EXISTS assigned ON routes(lender,loan);
