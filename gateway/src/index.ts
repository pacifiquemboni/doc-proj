import 'dotenv/config';

import express, { Request, Response } from 'express';
import morgan from 'morgan';
import { createProxyMiddleware } from 'http-proxy-middleware';

const app = express();

const PORT = process.env.PORT || 8080;
const PROPFLOW_BACKEND_URL = process.env.PROPFLOW_BACKEND_URL || 'http://localhost:4001';
const DOCSIGN_BACKEND_URL = process.env.DOCSIGN_BACKEND_URL || 'http://localhost:8000';

app.use(morgan('dev'));

app.get('/health', (_req: Request, res: Response) => {
  res.json({ status: 'ok', service: 'gateway' });
});

// PropFlow backend (NestJS) Swagger UI lives at /api/docs — outside the
// /api/v1 global prefix — so it needs its own passthrough route.
app.use(
  '/api/v1/prop-flow/api/docs',
  createProxyMiddleware({
    target: PROPFLOW_BACKEND_URL,
    changeOrigin: true,
    pathRewrite: (path) => `/api/docs${path}`,
  }),
);
app.use(
  '/api/v1/prop-flow/api/docs-json',
  createProxyMiddleware({
    target: PROPFLOW_BACKEND_URL,
    changeOrigin: true,
    pathRewrite: () => '/api/docs-json',
  }),
);

// PropFlow backend (NestJS) already serves everything under /api/v1,
// so the prefix is forwarded as-is.
app.use(
  '/api/v1/prop-flow',
  createProxyMiddleware({
    target: PROPFLOW_BACKEND_URL,
    changeOrigin: true,
    // Express strips the /api/v1/prop-flow mount prefix before this
    // middleware sees the request; NestJS's global prefix is just /api/v1
    // (no "prop-flow" segment), so that's what gets forwarded.
    pathRewrite: (path) => `/api/v1${path}`,
  }),
);

// DocSign backend (FastAPI) serves routes at its own root (e.g. /documents,
// /auth, /users), so /api/docsign is stripped before forwarding.
app.use(
  '/api/v1/docsign',
  createProxyMiddleware({
    target: DOCSIGN_BACKEND_URL,
    changeOrigin: true,
    pathRewrite: { '^/api/v1/docsign': '' },
  }),
);

app.use((_req: Request, res: Response) => {
  res.status(404).json({ message: 'Not found' });
});

app.listen(PORT, () => {
  console.log(`Gateway listening on port ${PORT}`);
  console.log(`  -> /api/v1/prop-flow     => ${PROPFLOW_BACKEND_URL}`);
  console.log(`  -> /api/v1/docsign => ${DOCSIGN_BACKEND_URL}`);
});
