# 🎯 LeadGen Pro - AI-Powered Lead Generation SaaS

A production-ready, scalable lead generation platform built with an **Agent Swarm Architecture**. Similar to Scrap.io, this platform uses multiple AI agents working together to find, scrape, and analyze business leads at scale.

[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Celery](https://img.shields.io/badge/Celery-37814A?style=flat&logo=celery&logoColor=white)](https://docs.celeryproject.org/)
[![Redis](https://img.shields.io/badge/Redis-DC382D?style=flat&logo=redis&logoColor=white)](https://redis.io/)
[![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=flat&logo=supabase&logoColor=white)](https://supabase.io/)
[![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=flat&logo=streamlit&logoColor=white)](https://streamlit.io/)

---

## 🏗️ Architecture Overview

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Streamlit     │────▶│   FastAPI       │────▶│    Celery       │
│   Frontend      │     │   Backend       │     │    Workers      │
└─────────────────┘     └─────────────────┘     └────────┬────────┘
                                                         │
                              ┌──────────────────────────┼──────────┐
                              │                          │          │
                              ▼                          ▼          ▼
                    ┌─────────────────┐      ┌─────────────────┐  ┌─────────────────┐
                    │  Prospector     │      │  Deep Scraper   │  │  Intelligence   │
                    │  Agent (SerpApi)│      │  Agent (Firecrawl)│  │  Agent (OpenRouter)│
                    └─────────────────┘      └─────────────────┘  └─────────────────┘
                              │                          │                  │
                              └──────────────────────────┴──────────────────┘
                                                         │
                                                         ▼
                                               ┌─────────────────┐
                                               │    Supabase     │
                                               │  (PostgreSQL)   │
                                               └─────────────────┘
```

---

## 🧠 Agent Swarm System

The platform uses 3 specialized agents working together:

### 1. 🔍 Prospector Agent
- **Tool**: SerpApi (Google Maps)
- **Input**: Niche + Location
- **Output**: Business name, address, rating, website URL
- **Features**: Pagination support, retry logic, rate limiting

### 2. 🕷️ Deep Scraper Agent
- **Tool**: Firecrawl
- **Input**: Website URLs
- **Output**: Emails, phone numbers, social links, mobile-friendliness
- **Features**: JavaScript rendering, concurrent scraping, fallback methods

### 3. 🧠 Intelligence Agent
- **Tool**: OpenRouter (GPT-4o-mini)
- **Input**: Scraped data
- **Output**: Lead score, personalized message, pain points
- **Features**: Email validation, lead scoring, AI-generated outreach

---

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Docker & Docker Compose (optional)
- API Keys:
  - [SerpApi](https://serpapi.com/) - Google Maps scraping
  - [Firecrawl](https://firecrawl.dev/) - Website scraping
  - [OpenRouter](https://openrouter.ai/) - AI intelligence
  - [Supabase](https://supabase.com/) - Database & Auth

### 1. Clone & Setup

```bash
git clone https://github.com/yourusername/leadgen-saas.git
cd leadgen-saas

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your API keys
```

Required environment variables:

```env
# API Keys
SERPAPI_KEY=your_serpapi_key
FIRECRAWL_KEY=your_firecrawl_key
OPENROUTER_API_KEY=your_openrouter_key

# Supabase
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your_anon_key
SUPABASE_SERVICE_ROLE_KEY=your_service_role_key

# Redis
REDIS_URL=redis://localhost:6379/0

# Security
SECRET_KEY=your-secret-key-here
```

### 3. Setup Database

1. Create a new Supabase project
2. Go to SQL Editor
3. Run the migration: `supabase/migrations/001_initial_schema.sql`
4. Create a storage bucket called `exports` (private)

### 4. Run Locally

#### Option A: Docker Compose (Recommended)

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

Services:
- API: http://localhost:8000
- Flower (Celery Monitor): http://localhost:5555
- Redis: localhost:6379

#### Option B: Manual

Terminal 1 - Redis:
```bash
redis-server
```

Terminal 2 - FastAPI:
```bash
uvicorn backend.api.main:app --reload --host 0.0.0.0 --port 8000
```

Terminal 3 - Celery Worker:
```bash
celery -A backend.workers.celery_app worker --loglevel=info --concurrency=4
```

### 5. Run Frontend

```bash
cd frontend
streamlit run streamlit_app.py
```

Access at: http://localhost:8501

---

## 📡 API Endpoints

### Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/signup` | Create new account |
| POST | `/auth/login` | Login and get token |
| POST | `/auth/logout` | Logout |
| GET | `/auth/me` | Get current user |

### Lead Generation
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/generate-leads` | Start lead generation job |
| GET | `/job-status/{job_id}` | Check job status |
| GET | `/jobs` | List all jobs |

### Leads
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/leads/{job_id}` | Get leads for a job |
| GET | `/leads` | Get all user leads |
| GET | `/download/{job_id}` | Download CSV |

### Analytics
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/analytics/summary` | User analytics |
| GET | `/health` | Health check |

---

## 🐳 Deployment

### Deploy to Render (Recommended)

1. **Fork this repository** to your GitHub account

2. **Create Render account**: https://render.com

3. **Create Blueprint Instance**:
   - Go to Blueprints → New Blueprint Instance
   - Connect your GitHub repo
   - Render will read `render.yaml`

4. **Set Environment Variables** in Render Dashboard:
   - `SERPAPI_KEY`
   - `FIRECRAWL_KEY`
   - `OPENROUTER_API_KEY`
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_ROLE_KEY`

5. **Deploy**:
   ```bash
   # Render will automatically deploy:
   # - Web Service (FastAPI)
   # - Worker Service (Celery)
   # - Redis (Upstash)
   ```

### Deploy to Railway

1. **Install Railway CLI**:
   ```bash
   npm install -g @railway/cli
   ```

2. **Login and Create Project**:
   ```bash
   railway login
   railway init
   ```

3. **Add Redis**:
   ```bash
   railway add --plugin redis
   ```

4. **Set Environment Variables**:
   ```bash
   railway variables set SERPAPI_KEY=xxx
   railway variables set FIRECRAWL_KEY=xxx
   # ... etc
   ```

5. **Deploy**:
   ```bash
   railway up
   ```

### Deploy Frontend to Streamlit Cloud

1. **Push code to GitHub**

2. **Go to**: https://share.streamlit.io

3. **Deploy**:
   - Connect GitHub repo
   - Select `frontend/streamlit_app.py` as main file
   - Set environment variable: `API_BASE_URL=https://your-api-url.com`

---

## 📊 Database Schema

### Users Table
```sql
- id (UUID, PK)
- email (VARCHAR)
- full_name (VARCHAR)
- company_name (VARCHAR)
- is_active (BOOLEAN)
- is_premium (BOOLEAN)
- credits_remaining (INTEGER)
- created_at (TIMESTAMPTZ)
```

### Jobs Table
```sql
- id (UUID, PK)
- user_id (UUID, FK)
- niche (VARCHAR)
- location (VARCHAR)
- max_results (INTEGER)
- status (VARCHAR: pending/queued/processing/completed/failed)
- progress (INTEGER: 0-100)
- total_leads (INTEGER)
- error_message (TEXT)
- created_at (TIMESTAMPTZ)
- started_at (TIMESTAMPTZ)
- completed_at (TIMESTAMPTZ)
```

### Leads Table
```sql
- id (UUID, PK)
- job_id (UUID, FK)
- business_name (VARCHAR)
- address (TEXT)
- phone (VARCHAR)
- email (VARCHAR)
- website (VARCHAR)
- rating (DECIMAL)
- review_count (INTEGER)
- category (VARCHAR)
- score (INTEGER: 0-100)
- score_reasons (TEXT[])
- social_links (JSONB)
- personalized_message (TEXT)
- created_at (TIMESTAMPTZ)
```

---

## 🔒 Security Features

- ✅ JWT-based authentication
- ✅ Row Level Security (RLS) in Supabase
- ✅ Rate limiting per user
- ✅ Input validation with Pydantic
- ✅ API key security (environment variables)
- ✅ CORS protection
- ✅ Non-root Docker containers

---

## 📈 Scalability

The platform is designed to scale to 100,000+ users:

### Horizontal Scaling
- **Stateless API**: Easy to replicate across multiple instances
- **Celery Workers**: Scale workers based on queue length
- **Redis**: Use managed Redis (Upstash/AWS ElastiCache)
- **Database**: Supabase handles scaling automatically

### Performance Optimizations
- Async/await throughout
- Batch database inserts
- Concurrent web scraping
- Connection pooling
- Result caching (Redis)

### Monitoring
- Celery Flower for task monitoring
- Structured logging with structlog
- Health check endpoints
- Prometheus metrics ready

---

## 🛠️ Development

### Project Structure
```
leadgen-saas/
├── backend/
│   ├── agents/           # Agent Swarm
│   │   ├── prospector.py
│   │   ├── deep_scraper.py
│   │   ├── intelligence.py
│   │   └── swarm.py
│   ├── api/              # FastAPI
│   │   ├── main.py
│   │   └── dependencies.py
│   ├── config/           # Configuration
│   │   ├── settings.py
│   │   └── logger.py
│   ├── models/           # Pydantic models
│   │   └── schemas.py
│   ├── services/         # Business logic
│   │   ├── database.py
│   │   ├── storage.py
│   │   └── auth.py
│   └── workers/          # Celery tasks
│       ├── celery_app.py
│       └── tasks.py
├── frontend/
│   └── streamlit_app.py
├── supabase/
│   └── migrations/
├── .env
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

### Running Tests

```bash
# Install test dependencies
pip install pytest pytest-asyncio pytest-cov

# Run tests
pytest

# With coverage
pytest --cov=backend --cov-report=html
```

### Code Quality

```bash
# Format code
black backend/

# Sort imports
isort backend/

# Lint
flake8 backend/

# Type check
mypy backend/
```

---

## 💰 Pricing Model (Suggested)

| Plan | Credits | Price | Features |
|------|---------|-------|----------|
| Free | 50/month | $0 | Basic lead gen |
| Starter | 500/month | $29 | Email scraping |
| Pro | 2,000/month | $99 | AI scoring + messages |
| Enterprise | Unlimited | $299 | Priority + API access |

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Commit changes: `git commit -m 'Add amazing feature'`
4. Push to branch: `git push origin feature/amazing-feature`
5. Open a Pull Request

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## 🆘 Support

- 📧 Email: support@leadgen-pro.com
- 💬 Discord: [Join our community](https://discord.gg/leadgen)
- 📚 Documentation: https://docs.leadgen-pro.com

---

## 🙏 Acknowledgments

- [FastAPI](https://fastapi.tiangolo.com/) - Web framework
- [Celery](https://docs.celeryproject.org/) - Task queue
- [Supabase](https://supabase.com/) - Database & Auth
- [Streamlit](https://streamlit.io/) - Frontend
- [SerpApi](https://serpapi.com/) - Google Maps data
- [Firecrawl](https://firecrawl.dev/) - Web scraping
- [OpenRouter](https://openrouter.ai/) - AI models

---

Built with ❤️ by the LeadGen Pro Team
