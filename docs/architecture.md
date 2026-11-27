# Architecture

## Layers

```
Next.js frontend  --HTTP/JSON-->  FastAPI backend  --SQLAlchemy-->  PostgreSQL (Supabase)
  (frontend/)                       (backend/)                        (Phase 2)
```

- **Frontend** (`frontend/`): Next.js 16, React 19, TypeScript, Tailwind CSS 4. Only renders UI and calls the API. It never talks to the database directly.
- **Backend** (`backend/`): Python 3.14, FastAPI, Pydantic. Owns business rules, authentication, and database access.
- **Database**: PostgreSQL hosted on Supabase. Connected through SQLAlchemy in Phase 2.

## Key decisions

| Decision | Reason |
|---|---|
| Separate `frontend/` and `backend/` folders | Each layer can be developed, tested, and deployed independently. |
| Python 3.14.6 for the backend venv | Newest Python with confirmed wheels for every pinned package. Python 3.15 is installed but not used. |
| Pinned versions in `backend/requirements.txt` | Installs are reproducible on any machine. |
| One Git repository at the project root | Avoids nested repositories, which caused staging confusion. |
| Secrets only in `.env` files | `.env` is git-ignored. `.env.example` files document the required variables. |

## Folder layout (Phase 1)

```
Ecommerce_store/
  backend/
    app/main.py          FastAPI app (health route)
    requirements.txt     pinned Python packages
    .env.example         backend environment variables
  frontend/
    app/                 Next.js App Router pages
    package.json         Node dependencies and scripts
    .env.example         frontend environment variables
  docs/
    architecture.md      this file
  .gitignore
  README.md
```
