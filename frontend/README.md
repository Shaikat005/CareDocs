# CareDocs frontend

React application for the CareDocs foundation. The root `README.md` is the project guide.

```bash
npm ci
npm run dev
```

The dev server proxies `/api` to `http://127.0.0.1:8000`. The Docker image serves the production build and proxies `/api` to the backend service.
