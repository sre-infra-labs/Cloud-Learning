const path = require('path');
const express = require('express');

// ---------------------------------------------------------------
// Config (all from environment; nothing secret is hardcoded)
//   DB_ENGINE   : "mysql" or "postgres"
//   DB_HOST     : RDS endpoint (hostname)
//   DB_PORT     : 3306 (MySQL) or 5432 (PostgreSQL)
//   DB_NAME     : database name
//   DB_USER     : master username (admin)
//   DB_PASSWORD : master password
//   DB_SSL      : "true" to enable TLS to RDS (rds.force_ssl is on by default for PostgreSQL 15+)
//   PORT        : HTTP port inside the container (default 3000)
// ---------------------------------------------------------------
const ENGINE = (process.env.DB_ENGINE || 'postgres').toLowerCase();
const PORT = Number(process.env.PORT || 3000);
const DB_CONFIG = {
  host: process.env.DB_HOST,
  port: Number(process.env.DB_PORT || (ENGINE === 'mysql' ? 3306 : 5432)),
  user: process.env.DB_USER,
  password: process.env.DB_PASSWORD,
  database: process.env.DB_NAME,
  ssl: process.env.DB_SSL === 'true' ? { rejectUnauthorized: false } : undefined,
};

// ---------------------------------------------------------------
// Database adapters: same 4 operations for both engines
// ---------------------------------------------------------------
function makeMySqlStore() {
  const mysql = require('mysql2/promise');
  const pool = mysql.createPool({ ...DB_CONFIG, waitForConnections: true, connectionLimit: 10 });

  return {
    async init() {
      await pool.query(`
        CREATE TABLE IF NOT EXISTS contacts (
          id INT AUTO_INCREMENT PRIMARY KEY,
          username VARCHAR(100) NOT NULL,
          created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        )`);
    },
    async list() {
      const [rows] = await pool.query('SELECT id, username, created_at FROM contacts ORDER BY id');
      return rows;
    },
    async add(username) {
      const [result] = await pool.query('INSERT INTO contacts (username) VALUES (?)', [username]);
      const [rows] = await pool.query('SELECT id, username, created_at FROM contacts WHERE id = ?', [result.insertId]);
      return rows[0];
    },
    async remove(ids) {
      // pool.query (not execute) expands the array into IN (1,2,3)
      const [result] = await pool.query('DELETE FROM contacts WHERE id IN (?)', [ids]);
      return result.affectedRows;
    },
    async close() {
      await pool.end();
    },
  };
}

function makePostgresStore() {
  const { Pool } = require('pg');
  const pool = new Pool({ ...DB_CONFIG, max: 10 });

  return {
    async init() {
      await pool.query(`
        CREATE TABLE IF NOT EXISTS contacts (
          id SERIAL PRIMARY KEY,
          username VARCHAR(100) NOT NULL,
          created_at TIMESTAMP NOT NULL DEFAULT NOW()
        )`);
    },
    async list() {
      const { rows } = await pool.query('SELECT id, username, created_at FROM contacts ORDER BY id');
      return rows;
    },
    async add(username) {
      const { rows } = await pool.query(
        'INSERT INTO contacts (username) VALUES ($1) RETURNING id, username, created_at',
        [username]
      );
      return rows[0];
    },
    async remove(ids) {
      const { rowCount } = await pool.query('DELETE FROM contacts WHERE id = ANY($1::int[])', [ids]);
      return rowCount;
    },
    async close() {
      await pool.end();
    },
  };
}

function makeStore() {
  if (ENGINE === 'mysql') return makeMySqlStore();
  if (ENGINE === 'postgres') return makePostgresStore();
  throw new Error(`Unsupported DB_ENGINE "${ENGINE}". Use "mysql" or "postgres".`);
}

// RDS can take a moment to accept connections (or the endpoint may be wrong),
// so retry on startup instead of crashing immediately.
async function connectWithRetry(store, attempts = 10, delayMs = 3000) {
  for (let i = 1; i <= attempts; i++) {
    try {
      await store.init();
      console.log(`Connected to ${ENGINE} at ${DB_CONFIG.host}:${DB_CONFIG.port} (table: contacts ready)`);
      return;
    } catch (err) {
      console.error(`DB connect attempt ${i}/${attempts} failed: ${err.message}`);
      if (i === attempts) throw err;
      await new Promise((r) => setTimeout(r, delayMs));
    }
  }
}

// ---------------------------------------------------------------
// HTTP app
// ---------------------------------------------------------------
async function main() {
  const store = makeStore();
  await connectWithRetry(store);

  const app = express();
  app.use(express.json());
  app.use(express.static(path.join(__dirname, 'public')));

  app.get('/api/health', (_req, res) => res.json({ status: 'ok', engine: ENGINE }));

  app.get('/api/contacts', async (_req, res, next) => {
    try {
      res.json(await store.list());
    } catch (err) {
      next(err);
    }
  });

  app.post('/api/contacts', async (req, res, next) => {
    try {
      const username = typeof req.body.username === 'string' ? req.body.username.trim() : '';
      if (!username) return res.status(400).json({ error: 'Username is required.' });
      if (username.length > 100) return res.status(400).json({ error: 'Username must be 100 characters or less.' });
      res.status(201).json(await store.add(username));
    } catch (err) {
      next(err);
    }
  });

  // POST instead of DELETE so the body works with every client/proxy
  app.post('/api/contacts/delete', async (req, res, next) => {
    try {
      const ids = req.body.ids;
      if (!Array.isArray(ids) || ids.length === 0) {
        return res.status(400).json({ error: 'Select at least one contact.' });
      }
      if (!ids.every((id) => Number.isInteger(id) && id > 0)) {
        return res.status(400).json({ error: 'Invalid contact id.' });
      }
      const deleted = await store.remove(ids);
      res.json({ deleted });
    } catch (err) {
      next(err);
    }
  });

  app.use((err, _req, res, _next) => {
    console.error(err);
    res.status(500).json({ error: 'Database error. Check the container logs.' });
  });

  const server = app.listen(PORT, () => console.log(`Contact App listening on port ${PORT}`));

  const shutdown = async () => {
    server.close();
    await store.close().catch(() => {});
    process.exit(0);
  };
  process.on('SIGTERM', shutdown);
  process.on('SIGINT', shutdown);
}

main().catch((err) => {
  console.error('Fatal:', err.message);
  process.exit(1);
});
