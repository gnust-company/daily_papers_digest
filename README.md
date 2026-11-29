# Daily Papers Tool

> [!WARNING]
> **Dự án đã tạm dừng hoạt động. Phiên bản này không còn được hỗ trợ** (từ 2026-11-28).
> Pipeline digest và trang GitHub Pages hiện tại sẽ không được cập nhật hay bảo trì nữa. Một hệ thống mới đang được xây dựng để thay thế.
>
> **This project is paused and this version is no longer supported** (as of 2026-11-28).
> The current digest pipeline and GitHub Pages site will no longer be updated or maintained. A new system is being built to replace it.
>
> **v2** (đang phát triển): `backend/`, `worker/`, `frontend/`, một `docker-compose.yml`. Xem [docs/v2/RUNBOOK.md](docs/v2/RUNBOOK.md). Stack v1 chuyển sang `docker-compose.v1.yml`.

An automated tool that fetches, downloads, summarizes, and manages daily trending papers from Hugging Face with database persistence and MinIO object storage integration.

## 🌟 Features

- **Automated Paper Fetching**: Retrieves daily trending papers from Hugging Face API with configurable upvote thresholds
- **Intelligent Database Storage**: PostgreSQL database for persistent storage of papers, summaries, and digest reports
- **PDF Processing**: Downloads and extracts text from ArXiv papers
- **AI-Powered Summarization**: Uses LangGraph + LangChain with NVIDIA NIM (OpenAI-compatible) and Pydantic structured output for reliable JSON responses
- **Parallel Processing**: Summarizes multiple papers concurrently with configurable batch limits
- **Quality Gates & Retry Logic**: Validates summary completeness and auto-retries failed papers with adjusted parameters
- **MinIO Integration**: Uploads generated markdown reports to MinIO object storage
- **Duplicate Prevention**: Skips papers that have already been summarized
- **Organized Storage**: Reports organized by year/month structure

## 📋 Table of Contents

- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [Database Schema](#database-schema)
- [Project Structure](#project-structure)
- [Environment Variables](#environment-variables)
- [Troubleshooting](#troubleshooting)

## 🏗️ Architecture

```mermaid
 graph TD
  
    subgraph "External Services/Tools"
        A[Hugging Face API]
        B[PyMuPDF Python SDK]
        C[PostgreSQL Database]
        D[MinIO Object Storage]
        E[LLM API<br/>OpenAI/Gemini]
    end

    subgraph "Daily Papers Digest Tool"
        B1[Fetch Papers] --> B2[Download PDFs]
        B2 --> B3[Filter Duplicates]
        B3 --> B4[Extract Text]
        B4 --> B5[Parallel LLM Summarization]
        B5 --> B6[Quality Gate]
        B6 -->|Retry| B5
        B6 --> B7[Save to PostgreSQL]
        B7 --> B8[Generate Markdown Report]
        B8 --> B9[Upload to MinIO]
        B9 --> B10[Cleanup]
    end

  
    A --> B1
    A --> B2
    B --> B3
    E --> B4
    D --> B6
    C --> B7
```

## 📦 Prerequisites

- Python 3.8 or higher
- PostgreSQL 12 or higher
- MinIO server (for object storage)
- NVIDIA NIM API key (from build.nvidia.com)

## 🔧 Installation

### 1. Clone the Repository

```bash
git clone https://github.com/kpollz/daily_papers_tool.git
cd daily_papers_tool
```

### 2. Set Up Python Virtual Environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Set Up PostgreSQL Database

```bash
# Create database
createdb daily_papers_db

# Or use psql
psql -U postgres
CREATE DATABASE daily_papers_db;
\q
```

### 5. Configure Environment Variables

Copy the example environment file and fill in your credentials:

```bash
cp .env.copy .env
```

Edit `.env` with your actual values (see [Configuration](#configuration) section).

## ⚙️ Configuration

Create a `.env` file in the project root with the following variables:

```env
NVIDIA_API_KEY=""
NVIDIA_BASE_URL="https://integrate.api.nvidia.com/v1"
LLM_MODEL="moonshotai/kimi-k2.5"
MAX_PAPERS_PER_BATCH=5
SUMMARY_MAX_RETRIES=2
MINIO_ACCESS_KEY=""
MINIO_SECRET_KEY=""
API_PASSWORD=""
DATABASE_URL=""
```

## 🚀 Usage

### Main Application

#### Basic Usage (Today's Date, Default Model)

```bash
python daily_papers_tool.py
```

#### Specific Date with Default Model

```bash
python daily_papers_tool.py --date 2026-01-02
```

#### Using NVIDIA NIM Model

```bash
python daily_papers_tool.py --model moonshotai/kimi-k2.5
```

#### Complete Example

```bash
python daily_papers_tool.py --date 2026-01-02 --model moonshotai/kimi-k2.5
```

#### Command-Line Arguments

| Argument    | Type   | Default              | Description                                              |
| ----------- | ------ | -------------------- | -------------------------------------------------------- |
| `--date`  | string | Today's date         | Date in YYYY-MM-DD format                                |
| `--model` | string | moonshotai/kimi-k2.5 | LLM model ID for NVIDIA NIM (e.g., moonshotai/kimi-k2.5) |

## 🗄️ Database Schema

### Papers Table

Stores basic information about papers from Hugging Face.

| Column           | Type        | Description           |
| ---------------- | ----------- | --------------------- |
| `id`           | String (PK) | ArXiv ID              |
| `title`        | String      | Paper title           |
| `authors`      | JSON        | List of authors       |
| `published_at` | DateTime    | Publication date      |
| `hf_url`       | String      | Hugging Face URL      |
| `arxiv_url`    | String      | ArXiv URL             |
| `pdf_url`      | String      | PDF download URL      |
| `github_url`   | String      | GitHub repository URL |
| `upvotes`      | Integer     | Number of upvotes     |
| `created_at`   | DateTime    | Record creation time  |

### PaperSummaries Table

Stores LLM-generated summaries in structured format.

| Column                      | Type         | Description                 |
| --------------------------- | ------------ | --------------------------- |
| `id`                      | Integer (PK) | Auto-increment ID           |
| `paper_id`                | String (FK)  | Reference to papers.id      |
| `tags`                    | JSON         | List of tags/keywords       |
| `main_problem`            | Text         | Core problem addressed      |
| `main_idea`               | Text         | Proposed solution           |
| `main_results`            | Text         | Key findings                |
| `conclusion_future_works` | Text         | Conclusion and future work  |
| `publish_papers`          | JSON         | List of research directions |
| `patent_ideas`            | JSON         | List of patent ideas        |
| `model_used`              | String       | LLM model used              |
| `processed_at`            | DateTime     | Processing timestamp        |
| `extracted_text_length`   | Integer      | Text length processed       |

### DigestReports Table

Stores metadata about generated digest reports.

| Column                | Type         | Description               |
| --------------------- | ------------ | ------------------------- |
| `id`                | Integer (PK) | Auto-increment ID         |
| `date_str`          | String       | Date in YYYY-MM-DD format |
| `report_path`       | String       | Local file path           |
| `minio_object_name` | String       | MinIO object name         |
| `paper_count`       | Integer      | Number of papers          |
| `model_used`        | String       | LLM model used            |
| `created_at`        | DateTime     | Creation timestamp        |

## 📊 Output Format

The tool generates a Markdown file named `daily_digest_YYYY-MM-DD.md` containing:

```markdown
# 🤗 Daily Hugging Face Paper Digest - 2026-01-02

Báo cáo được tạo tự động vào lúc 2026-01-02 10:30:00 bằng mô hình `gpt-4.1-mini`.

## 📰 Summary of Papers

---

## 1. Paper Title Here *(15 votes)*

**Tác giả:** Author One, Author Two, Author Three

**Xuất bản lúc:** 2025-12-30

**Tags:** tag1, tag2, tag3

### Main Problem
Core problem description...

### Main Idea
Proposed solution...

### Main Results
Key findings and metrics...

### Conclusion & Future Works
Final takeaway and next steps...

### Publish Papers (Research Directions)
1. Research direction 1
2. Research direction 2
3. Research direction 3

### Patent Ideas
1. Patent idea 1
2. Patent idea 2
3. Patent idea 3

### Các đường dẫn liên quan

| Nền tảng | Đường dẫn |
| :--- | :--- |
| Hugging Face | [link](url) |
| ArXiv Abstract | [link](url) |
| PDF Download | [link](url) |
| Github Repository | [link](url) |
```

## 📁 Project Structure

```
daily_papers_tool/
├── daily_papers_tool.py          # Main orchestration script
├── requirements.txt              # Python dependencies
├── .env                          # Environment variables (create this)
├── .env.copy                     # Environment variables template
├── .gitignore                    # Git ignore rules
├── README.md                     # This file
│
├── database/                     # Database layer
│   ├── __init__.py
│   ├── models.py                 # SQLAlchemy models
│   └── db_utils.py               # Database utility functions
│
├── summary_utils/                # Paper processing utilities
│   ├── __init__.py
│   ├── fetch_papers.py           # Fetch from Hugging Face API
│   ├── download_papers.py        # Download PDFs from ArXiv
│   ├── extract_figure.py         # Extract figures (experimental)
│   ├── summarize_papers.py       # LLM summarization
│   └── upload_minio.py           # Upload to MinIO storage
│
├── papers/                       # Temporary PDF storage
│   └── YYYY-MM-DD/              # Date-specific folders
│
└── summaries/                   # Generated markdown reports
    └── YYYY/                    # Year
        └── MM/                  # Month
            └── daily_digest_YYYY-MM-DD.md
```

## 🔌 Supported Models

### NVIDIA NIM (via LangChain OpenAI-compatible)

- **moonshotai/kimi-k2.5** (default) - Powerful open model hosted on NVIDIA NIM
- Supports any model available on your NVIDIA NIM endpoint

All models use LangGraph + LangChain with Pydantic structured output to ensure reliable JSON responses. Set the `NVIDIA_API_KEY` environment variable. Get your key at [build.nvidia.com](https://build.nvidia.com).

### Rate Limiting & Parallel Processing

The free tier of NVIDIA NIM allows **40 requests per minute (RPM)**. To stay safely within this limit:

- **Batch size**: Default `MAX_PAPERS_PER_BATCH=1` ensures at most 1 parallel worker
- **Retry backoff**: On 429/500 errors, exponential backoff (2s, 4s, 8s) up to 3 attempts

With these defaults, even 5 parallel papers only consume ~5 requests per minute, leaving plenty of headroom.

## 🔄 Workflow

1. **Fetch Papers**: Retrieves daily trending papers from Hugging Face API (filtered by upvotes ≥ 10)
2. **Download PDFs**: Downloads PDF files from ArXiv into date-specific folders
3. **Filter Duplicates**: Skips papers that already have summaries in the database
4. **Extract Text**: Extracts text content from PDF files (first 10 pages)
5. **Parallel Summarization**: Dispatches parallel workers (max 5 per batch) to summarize papers via NVIDIA NIM
6. **Quality Gate**: Validates summaries for completeness and minimum content requirements
7. **Retry Failed**: Re-attempts failed summaries with higher temperature (up to 2 retries)
8. **Save to Database**: Persists paper info and summary to PostgreSQL
9. **Generate Report**: Creates comprehensive Markdown report
10. **Upload to MinIO**: Stores the report in MinIO with organized structure (summaries/YYYY/MM/)
11. **Clean Up**: Deletes temporary PDF files and removes empty directories

## 📝 Environment Variables Reference

### Main Application (.env)

| Variable                 | Required | Description                                     | Example                                      |
| ------------------------ | -------- | ----------------------------------------------- | -------------------------------------------- |
| `NVIDIA_API_KEY`       | Yes      | NVIDIA NIM API key                              | `nvapi-...`                                |
| `NVIDIA_BASE_URL`      | No       | NVIDIA NIM endpoint                             | `https://integrate.api.nvidia.com/v1`      |
| `LLM_MODEL`            | No       | Default LLM model                               | `moonshotai/kimi-k2.5`                     |
| `MAX_PAPERS_PER_BATCH` | No       | Concurrent paper limit (respects 40 RPM)        | `5`                                        |
| `SUMMARY_MAX_RETRIES`  | No       | Max retry attempts for failed summaries         | `2`                                        |
| `MINIO_ACCESS_KEY`     | Yes      | MinIO access key                                | `minioadmin`                               |
| `MINIO_SECRET_KEY`     | Yes      | MinIO secret key                                | `minioadmin`                               |
| `MINIO_ENDPOINT`       | No       | MinIO server endpoint (default: localhost:9000) | `localhost:9000`                           |
| `MINIO_BUCKET`         | No       | MinIO bucket name (default: daily-papers)       | `daily-papers`                             |
| `MINIO_SECURE`         | No       | Use HTTPS (default: false)                      | `false`                                    |
| `DATABASE_URL`         | Yes      | PostgreSQL connection string                    | `postgresql://user:pass@localhost:5432/db` |
| `API_PASSWORD`         | No       | API password for future endpoints               | `secure_password`                          |

## ⚠️ Troubleshooting

### Issue: "DATABASE_URL not found in environment variables"

- Ensure `.env` file exists in the project root
- Verify `DATABASE_URL` is set correctly
- Check that the file is named `.env` (not `.env.copy`)

### Issue: "No papers found"

- Check internet connection
- Verify the date format is correct (YYYY-MM-DD)
- Try a different date to confirm API is working
- Ensure Hugging Face API is accessible

### Issue: "NVIDIA_API_KEY not found"

- Ensure `.env` file exists in the project root
- Verify `NVIDIA_API_KEY` is set with a valid key from build.nvidia.com
- Check that the file is named `.env` (not `.env.copy`)

### Issue: "Rate limit exceeded" or "429 error"

- Reduce `MAX_PAPERS_PER_BATCH` in your `.env` file
- Check your NVIDIA NIM tier limits at build.nvidia.com
- The tool automatically retries with exponential backoff

### Issue: "Permission denied" or "403 error"

- Verify API keys are correct
- Check that the API key has necessary permissions
- Ensure environment variables are properly set and loaded

### Issue: "PDF extraction failed"

- Some PDFs may have text extraction issues
- The tool will skip those papers and continue
- Check console output for specific errors

### Issue: "MinIO connection failed"

- Verify MinIO server is running
- Check `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, and `MINIO_SECRET_KEY`
- Ensure firewall allows connection to MinIO port (default: 9000)

### Issue: "PostgreSQL connection failed"

- Verify PostgreSQL server is running
- Check database connection string in `DATABASE_URL`
- Ensure the database exists (`createdb daily_papers_db`)
- Verify user has necessary permissions

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a pull request with improvements.

## 📄 License

This project is open source and available under the MIT License.

## 🆘 Support

For issues, questions, or suggestions, please open an issue on GitHub.

## 📚 Changelog

### Deprecated (2026-11-28)

- **Project paused**: this version is no longer supported; a new system is being built to replace it
- **Removed Wiki Sync Service**: the `wiki_sync_service/` add-on (Wiki.js integration) has been deleted

### Version 3.0

- **Added PostgreSQL Database**: Persistent storage for papers, summaries, and reports
- **Added MinIO Integration**: Object storage for markdown reports with organized structure
- **Added Duplicate Prevention**: Skips already-summarized papers to save time and costs
- **Improved Organization**: Year/month structure for summaries in both local storage and MinIO
- **Database Models**: Structured data storage with SQLAlchemy ORM
- **Wiki Sync Service**: Added as optional separate project for Wiki.js integration

### Version 2.0

- Added date-based folder organization
- Added Google Gemini support
- Added CLI arguments for date and model selection
- Improved report generation

### Version 1.0

- Initial release with basic functionality
- OpenAI GPT-4 mini support
- Markdown report generation
