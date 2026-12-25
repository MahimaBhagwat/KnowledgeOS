# KnowledgeOS

KnowledgeOS is an AI-powered personal and team knowledge workspace. You can upload documents (PDFs, Word, PowerPoint, Markdown, HTML, and text files), write quick notes, organize everything into folders, and ask natural-language questions across your entire library.

Behind the scenes, KnowledgeOS splits your documents and notes into overlapping chunks, stores their embeddings in PostgreSQL using `pgvector`, and combines semantic similarity with keyword search to give grounded AI answers—either as a live stream or through a multi-step Planner, Executor, and Reviewer pipeline. It can also generate summaries, key takeaways, and flashcards for any document or folder.

You can keep folders private for personal study or share any custom folder with teammates—such as a hackathon group or study team—using invite links or email, with `admin`, `editor`, and `viewer` roles.

## Tech Stack

The backend is built with Python, FastAPI, async SQLAlchemy, PostgreSQL with `pgvector`, Supabase (authentication and storage), and LiteLLM (configured for Gemini models and `gemini/gemini-embedding-001`). The frontend is built with React, TypeScript, Vite, Tailwind CSS, and TanStack Query, and the backend services are containerized with Docker.

## Getting Started

1. **Backend:** Copy `backend/.env.example` to `backend/.env` and fill in your PostgreSQL, Supabase, and LLM keys. Install dependencies with `pip install -r backend/requirements.txt`, run `alembic upgrade head` inside `backend/`, and start the server with `uvicorn app.main:app --reload`.
2. **Frontend:** Copy `frontend/.env.example` to `frontend/.env`, run `npm install`, and start the dev server with `npm run dev`.