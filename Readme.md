# ScholarFind – Academic Research Paper Search Engine

**ScholarFind** is an academic research paper search engine designed to collect, preprocess, index, and retrieve research papers from arXiv. It provides intelligent search capabilities using Information Retrieval (IR) techniques, including TF-IDF, Cosine Similarity, and BM25, along with spell correction, query suggestions, paper classification, and similar-paper recommendations.

The project demonstrates the practical implementation of core Information Retrieval concepts through a full-stack web application.

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [System Architecture](#system-architecture)
3. [Features](#features)
4. [Technology Stack](#technology-stack)
5. [Information Retrieval Pipeline](#information-retrieval-pipeline)
6. [Supported Research Categories](#supported-research-categories)
7. [Project Structure](#project-structure)
8. [Installation and Setup](#installation-and-setup)
9. [Running the Application](#running-the-application)
10. [API Documentation](#api-documentation)
11. [Database](#database)
12. [Testing and Verification](#testing-and-verification)
13. [Future Enhancements](#future-enhancements)

---

## 1. Project Overview

ScholarFind aims to simplify academic literature discovery by providing an organized and intelligent platform for searching research papers.

Instead of relying only on basic keyword matching, the system implements multiple Information Retrieval algorithms to improve the relevance and accuracy of search results.

The application collects research papers from arXiv, processes their textual content, creates an inverted index, and retrieves relevant papers based on user queries.

**Current Dataset:**
- Total research papers: 1,000
- Research categories: 5
- Papers per category: 200

---

## 2. System Architecture

ScholarFind follows a full-stack client-server architecture in which the React frontend communicates with the FastAPI backend through HTTP requests and JSON responses.

```text
┌──────────────────────┐     HTTP/JSON     ┌───────────────────────────────┐
│                      │ ───────────────►  │                               │
│   React + Vite + TW  │                   │       FastAPI (Uvicorn)       │
│                      │ ◄───────────────  │                               │
│      (Stage 11)      │                   │          /api/...             │
└──────────────────────┘                   │                               │
                                           │  ├── arXiv Collector (S2)     │
                                           │  ├── Preprocessing (S4)       │
                                           │  ├── Inverted Index (S5)     │
                                           │  ├── Query Processor (S6)    │
                                           │  ├── TF-IDF / Cosine / BM25  │
                                           │  │   Ranking (S7)             │
                                           │  ├── Spell Correction /      │
                                           │  │   Suggestions (S8)        │
                                           │  └── NB / KNN / Similar      │
                                           │      Papers (S9)              │
                                           │                               │
                                           └───────────────┬───────────────┘
                                                           │
                                                           ▼
                                           ┌───────────────────────────────┐
                                           │       SQLite Database         │
                                           │       scholarfind.db          │
                                           └───────────────────────────────┘
```

### Architecture Components

| Component | Responsibility |
|---|---|
| React + Vite | Frontend interface |
| Tailwind CSS | Frontend styling |
| FastAPI | Backend API development |
| Uvicorn | ASGI server |
| arXiv Collector | Research paper collection |
| Preprocessing | Text cleaning and normalization |
| Inverted Index | Efficient document retrieval |
| Query Processor | User query processing |
| TF-IDF / Cosine Similarity / BM25 | Search and relevance ranking |
| Spell Correction | Correction of misspelled queries |
| Naive Bayes / KNN | Paper classification |
| SQLite | Persistent paper and index storage |

---

## 3. Features

### A. Research Paper Collection
- Fetches research papers from arXiv.
- Supports multiple research categories.
- Collects a configurable number of papers per category.
- Prevents duplicate paper entries.
- Stores paper metadata in SQLite.

### B. Text Preprocessing
- Text normalization.
- Tokenization.
- Removal of unnecessary characters.
- Stop-word removal.
- Preparation of documents for indexing and retrieval.

### C. Information Retrieval
- Inverted index construction.
- Query processing.
- TF-IDF-based document representation.
- Cosine Similarity for document relevance.
- BM25-based ranking.

### D. Intelligent Search Assistance
- Spell correction for user queries.
- Query suggestions.
- Improved retrieval through processed queries.

### E. Machine Learning Features
- Naive Bayes classification.
- K-Nearest Neighbors (KNN) classification.
- Similar research paper recommendations.

### F. Web Interface
- React-based user interface.
- Communication with backend APIs.
- Display of retrieved research papers and relevant metadata.

---

## 4. Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React.js, Vite |
| Styling | Tailwind CSS |
| Backend | Python, FastAPI |
| Server | Uvicorn |
| Database | SQLite |
| Data Source | arXiv |
| Information Retrieval | TF-IDF, Cosine Similarity, BM25 |
| Machine Learning | Naive Bayes, KNN |
| Communication | REST API, HTTP, JSON |
| Version Control | Git, GitHub |

---

## 5. Information Retrieval Pipeline

The project implements the following Information Retrieval workflow:

1. **Data Collection:** Research papers are collected from arXiv.
2. **Preprocessing:** Paper titles, abstracts, and other textual fields are cleaned and normalized.
3. **Indexing:** An inverted index is constructed to map terms to documents.
4. **Query Processing:** User queries are processed before retrieval.
5. **Retrieval and Ranking:** TF-IDF, Cosine Similarity, and BM25 are used to retrieve and rank relevant papers.
6. **Search Assistance:** Spell correction and query suggestions help improve search queries.
7. **Classification and Recommendations:** Naive Bayes and KNN support classification, while similarity-based retrieval helps identify related papers.

---

## 6. Supported Research Categories

ScholarFind currently collects research papers from five arXiv categories:

| Category | Research Area | Papers |
|---|---|---:|
| cs.AI | Artificial Intelligence | 200 |
| cs.LG | Machine Learning | 200 |
| cs.CV | Computer Vision | 200 |
| cs.CL | Computation and Language | 200 |
| cs.IR | Information Retrieval | 200 |
| **Total** | | **1,000** |

---

## 7. Project Structure

```text
ScholarFind/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── routes/
│   │   ├── services/
│   │   └── ...
│   │
│   ├── collect_papers.py
│   ├── scholarfind.db
│   ├── requirements.txt
│   └── ...
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   ├── vite.config.js
│   └── ...
│
└── README.md
```

*Note: The structure above is representative. Adjust folder names to match the actual implementation.*

---

## 8. Installation and Setup

### Prerequisites

Make sure the following are installed:

- Python 3.10 or later
- Node.js and npm
- Git
- Visual Studio Code (recommended)

### Step 1: Clone the Repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd ScholarFind
```

### Step 2: Set Up the Backend

Navigate to the backend directory:

```powershell
cd backend
```

Create a virtual environment:

```powershell
python -m venv venv
```

Activate it:

```powershell
.\venv\Scripts\Activate
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

### Step 3: Collect Research Papers

To collect 200 papers from each supported category:

```powershell
python collect_papers.py --all --count 200
```

To collect papers from a specific category:

```powershell
python collect_papers.py --category cs.IR --count 20
```

To view database statistics:

```powershell
python collect_papers.py --stats
```

---

## 9. Running the Application

### Start the Backend

From the backend directory:

```powershell
uvicorn app.main:app --reload
```

The backend will run at:

```text
http://127.0.0.1:8000
```

### Start the Frontend

Open another terminal:

```powershell
cd frontend
```

Install frontend dependencies:

```powershell
npm install
```

Start the development server:

```powershell
npm run dev
```

Vite will display the local frontend URL in the terminal, usually:

```text
http://localhost:5173
```

Open that URL in your browser to access ScholarFind.

---

## 10. API Documentation

ScholarFind uses FastAPI to expose backend functionality through REST API endpoints.

Interactive API documentation is available through Swagger UI:

```text
http://127.0.0.1:8000/docs
```

Alternative ReDoc documentation:

```text
http://127.0.0.1:8000/redoc
```

The API supports communication between the frontend and backend using HTTP requests and JSON responses.

---

## 11. Database

ScholarFind uses SQLite for persistent storage.

**Database file:** `scholarfind.db`

The database stores research paper records and supports the retrieval and indexing workflow.

Current database statistics:

| Metric | Value |
|---|---:|
| Total papers | 1,000 |
| Categories | 5 |
| Papers per category | 200 |
| Database type | SQLite |

---

## 12. Testing and Verification

The following tests have been performed during development:

| Test | Description | Status |
|---|---|---|
| Data Collection | Collect papers from arXiv | Passed |
| Duplicate Prevention | Prevent duplicate paper storage | Passed |
| Bulk Collection | Collect 200 papers per category | Passed |
| Database Statistics | Verify total records and category counts | Passed |
| Backend Startup | Start FastAPI using Uvicorn | Passed |

*Note: These results reflect the tests performed during development. Individual API endpoint and frontend integration tests should be verified separately.*

---

## 13. Future Enhancements

Potential improvements include:

- Advanced semantic search using sentence embeddings.
- LLM-powered research paper summarization.
- Citation-based recommendations.
- Author-based and publication-date filtering.
- Advanced research trend analysis.
- Personalized paper recommendations.
- Exporting search results and research references.

---

## Author

**Shreya Verma**

**IRM**

B.Tech – Computer Science and Engineering


---

**ScholarFind – Making Academic Research Discovery Smarter.**
