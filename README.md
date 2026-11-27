# Ecommerce Store

A full-stack e-commerce application: a Next.js storefront, a FastAPI backend, and a PostgreSQL database hosted on Supabase.

## Stack

- **Frontend:** Next.js, React, TypeScript, Tailwind CSS
- **Backend:** Python 3.14, FastAPI, Pydantic, SQLAlchemy (Phase 2), Alembic (Phase 2)
- **Database:** PostgreSQL on Supabase
- **Testing:** Pytest (backend), Postman (API)

See [docs/architecture.md](docs/architecture.md) for the design.

## Prerequisites

- Python 3.14 (Python 3.14.6 was used for this project; the `py` launcher on this machine does not list it, so the setup step uses the full path)
- Node.js 20 or newer, with npm
- Git

## Setup

### Backend

Run from the project root:

```powershell
cd backend
& "C:\Users\LENOVO\AppData\Roaming\uv\python\cpython-3.14.6-windows-x86_64-none\python.exe" -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Start the API:

```powershell
uvicorn app.main:app --reload --port 8000
```

- Health check: http://127.0.0.1:8000/health
- Interactive API docs: http://127.0.0.1:8000/docs

### Frontend

Run from the project root:

```powershell
cd frontend
npm install
copy .env.example .env.local
npm run dev
```

Open http://localhost:3000.

## Environment variables

Each side has its own example file. Copy it and fill in real values. Never commit `.env` or `.env.local`.

- [backend/.env.example](backend/.env.example)
- [frontend/.env.example](frontend/.env.example)

## Project layout

```
backend/    FastAPI application
frontend/   Next.js application
docs/       architecture and documentation
```

## Project status

- [x] Phase 1: environment, project structure, backend and frontend start
- [ ] Phase 2: database (Supabase, SQLAlchemy, Alembic)
- [ ] Phase 3: backend features (auth, products, cart, orders, inventory)
- [ ] Phase 4: frontend pages
- [ ] Phase 5: integration
- [ ] Phase 6: payments and security
- [ ] Phase 7: testing
- [ ] Phase 8: deployment
- [ ] Phase 9: analytics
