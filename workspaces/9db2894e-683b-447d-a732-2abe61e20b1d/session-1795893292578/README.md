# PulseMail — Email Automation Platform

Production-ready Email Automation & Bulk Delivery SaaS platform built with **Next.js (App Router, TypeScript, Tailwind CSS)**, **FastAPI (Python, SQLAlchemy, Alembic, Celery/Redis)**, **PostgreSQL**, and **Resend**.

## Architecture

- `backend/` — Modular FastAPI application, SQLAlchemy 2.0 async models, Alembic migrations, Celery + Redis background workers, Svix webhook signature verification, and server-side Resend API integration.
- `frontend/` — Responsive SaaS dashboard with light/dark mode, native `<dialog>` modals, accessible responsive tables, and 11 operational pages (Overview, Campaigns, Create Campaign, Contacts, Contact Lists, Automation Workflows, Email Templates, Analytics, Activity Logs, Settings, Resend Integration).
- `docker-compose.yml` — Full-stack orchestration for PostgreSQL, Redis, FastAPI backend, Celery worker/beat, and Next.js frontend.

## Quick Start

1. Copy `.env.example` to `.env` and fill in `SECRET_KEY`, `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, and `RESEND_WEBHOOK_SECRET`.
2. Run with Docker Compose:
   ```bash
   docker compose up --build
   ```
   Or run locally:
   - **Backend**:
     ```bash
     cd backend
     python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
     .venv/bin/alembic upgrade head
     .venv/bin/uvicorn app.main:app --reload --port 8000
     ```
   - **Worker**:
     ```bash
     cd backend
     .venv/bin/celery -A app.workers.celery_app.celery_app worker --loglevel=info --beat
     ```
   - **Frontend**:
     ```bash
     cd frontend
     pnpm install
     pnpm dev
     ```
# Email-Automation
