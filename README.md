# RetainIQ — AI-Powered Customer Retention Intelligence Platform

**Turn customer signals into retention actions.**

RetainIQ is an AI-powered customer retention platform designed to help businesses identify at-risk customers, understand customer frustration, and recommend proactive retention actions.

It analyzes customer conversations using Large Language Models (LLMs), identifies sentiment and churn indicators, retrieves relevant company knowledge using Retrieval-Augmented Generation (RAG), and uses AI agent workflows to recommend actions and assist support teams.

The platform combines AI engineering, backend development, information retrieval, and human-in-the-loop automation into one application.

---

## Table of Contents

- [Problem Statement](#problem-statement)
- [Project Objectives](#project-objectives)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [RAG Pipeline](#rag-pipeline)
- [AI Agent Workflow](#ai-agent-workflow)
- [Customer Churn Risk Scoring](#customer-churn-risk-scoring)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Database Design](#database-design)
- [API Endpoints](#api-endpoints)
- [Installation and Setup](#installation-and-setup)
- [Environment Variables](#environment-variables)
- [AI Evaluation](#ai-evaluation)
- [Security and Reliability](#security-and-reliability)
- [Development Roadmap](#development-roadmap)
- [Future Improvements](#future-improvements)

---

## Problem Statement

Businesses interact with hundreds or thousands of customers through support messages, feedback, complaints, and service requests.

However, identifying unhappy customers and understanding their reasons for leaving can be difficult when customer interactions are handled manually.

Important warning signals such as repeated complaints, unresolved issues, negative sentiment, and cancellation requests may go unnoticed.

RetainIQ aims to solve this problem by using AI to analyze customer interactions, identify churn indicators, and help support teams take appropriate action before customers leave.

## Project Objectives

- Analyze customer conversations using LLMs.
- Identify customer sentiment and intent.
- Detect potential customer churn indicators.
- Calculate explainable customer risk scores.
- Retrieve relevant information from company documents using RAG.
- Generate context-aware customer responses.
- Use AI agents and tools to recommend retention actions.
- Enable human approval before executing important actions.
- Provide a centralized dashboard for customer intelligence.

---

## Key Features

### 1. AI-Powered Conversation Analysis
- Sentiment classification: Positive, Neutral, Negative.
- Customer intent detection.
- Issue identification and extraction.
- Customer frustration detection.
- Structured AI responses using Pydantic.

### 2. Customer Churn Risk Assessment
- Identify churn-related indicators.
- Calculate customer risk scores.
- Categorize customers into Low, Medium, and High risk.
- Display the factors contributing to each risk score.

### 3. Retrieval-Augmented Generation (RAG)
- Upload company knowledge documents.
- Extract and process PDF and TXT files.
- Split documents into smaller chunks.
- Generate vector embeddings.
- Store embeddings in ChromaDB.
- Retrieve relevant information using semantic search.
- Generate responses grounded in company knowledge.

### 4. AI Agent and Tool Calling
- Retrieve customer information.
- Access conversation history.
- Search the company knowledge base.
- Calculate customer risk scores.
- Create support tickets.
- Recommend appropriate retention actions.

### 5. Human-in-the-Loop Approval
- Review AI-generated recommendations.
- Approve or reject proposed actions.
- Execute approved workflows.
- Maintain action and approval history.

### 6. Customer Intelligence Dashboard
- Total customers.
- High-risk customer overview.
- Customer sentiment distribution.
- Customer conversation history.
- Support ticket management.
- AI-generated recommendations.

---

## System Architecture

RetainIQ follows a modular architecture that separates the frontend, backend, AI processing, and data storage layers.

```mermaid
flowchart TD
    A[React Frontend] --> B[FastAPI Backend]

    B --> C[Customer Management]
    B --> D[Conversation Management]
    B --> E[AI Processing Layer]

    E --> F[Gemini API]
    E --> G[RAG Pipeline]
    E --> H[AI Agent Workflow]

    G --> I[Document Processing]
    I --> J[Embedding Generation]
    J --> K[ChromaDB]

    H --> L[Agent Tools]
    L --> M[Customer History]
    L --> N[Knowledge Search]
    L --> O[Ticket Management]

    C --> P[(MongoDB)]
    D --> P
    E --> P
    O --> P
```

### Architecture Explanation

| Component | Responsibility |
|---|---|
| React | User interface and dashboard |
| FastAPI | REST API and backend business logic |
| Gemini API | LLM-based analysis and generation |
| RAG Pipeline | Knowledge retrieval and contextual generation |
| ChromaDB | Vector embeddings and semantic search |
| MongoDB | Application data and conversation history |
| AI Agent | Tool orchestration and action recommendations |

---

## RAG Pipeline

RetainIQ uses Retrieval-Augmented Generation (RAG) to provide responses based on company-specific information rather than relying only on the LLM's general knowledge.

For example, when a customer asks about a refund, the system retrieves relevant refund policies before generating a response.

### RAG Architecture

```mermaid
flowchart TD
    A[Company Documents] --> B[Document Upload]
    B --> C[Text Extraction]
    C --> D[Text Cleaning]
    D --> E[Document Chunking]
    E --> F[Embedding Generation]
    F --> G[(ChromaDB)]

    H[Customer Question] --> I[Query Embedding]
    I --> J[Semantic Similarity Search]
    G --> J
    J --> K[Relevant Document Chunks]
    K --> L[Context Construction]
    L --> M[Gemini LLM]
    M --> N[Grounded AI Response]
    N --> O[Source References]
```

### RAG Workflow

**1. Document Ingestion**

Company documents such as refund policies, FAQs, subscription policies, and support guidelines are uploaded.

**2. Text Extraction**

Text is extracted from PDF and TXT documents.

**3. Chunking**

Large documents are divided into smaller text segments to make retrieval more effective.

**4. Embedding Generation**

Each chunk is converted into a numerical vector representation using an embedding model.

**5. Vector Storage**

The embeddings and associated metadata are stored in ChromaDB.

**6. Semantic Retrieval**

When a customer question is received, the system converts it into an embedding and searches for semantically relevant document chunks.

**7. Context Construction**

The retrieved chunks are combined with the customer's question and relevant context.

**8. Response Generation**

Gemini generates an answer using the retrieved information.

**9. Source Attribution**

The response includes references to the documents used to generate the answer.

### RAG Technologies

- Gemini Embedding Model
- ChromaDB
- Document Processing
- Semantic Similarity Search
- Retrieval-Augmented Generation

---

## AI Agent Workflow

RetainIQ uses an AI agent workflow to move beyond simple text generation.

The agent analyzes customer situations, retrieves relevant information, calls backend tools, and recommends appropriate actions.

### Agent Architecture

```mermaid
flowchart TD
    A[Customer Message] --> B[Conversation Analysis]
    B --> C[Retrieve Customer History]
    C --> D[Churn Risk Assessment]
    D --> E[Search Knowledge Base]
    E --> F[AI Decision Making]

    F --> G{Action Required?}

    G -->|No| H[Save Analysis]
    G -->|Yes| I[Prepare Action Recommendation]

    I --> J{Human Approval}

    J -->|Approved| K[Execute Authorized Tool]
    J -->|Rejected| L[Record Rejection]

    K --> M[Create Support Ticket]
    M --> N[Save Execution Result]

    H --> O[Update Dashboard]
    N --> O
    L --> O
```

### Agent Execution Example

**Customer Message:**

"I'm frustrated. My payment issue hasn't been resolved, and I am thinking about cancelling my subscription."

The agent workflow:

1. Analyze customer sentiment and intent.
2. Retrieve the customer's previous conversations.
3. Calculate the customer's churn-risk score.
4. Search the knowledge base for payment and billing policies.
5. Generate a recommended retention action.
6. Prepare a personalized response.
7. Request human approval for the proposed action.
8. Execute the approved support-ticket workflow.
9. Store the results in MongoDB.

**Important:** The AI agent recommends actions, while the backend enforces permissions and approval requirements. Sensitive operations are never executed solely on an LLM's decision.

---

## Customer Churn Risk Scoring

RetainIQ initially uses an explainable rule-based scoring system to identify customers who may be at risk of leaving.

Example scoring rules:

| Churn Indicator | Score |
|---|---:|
| Cancellation mentioned | +35 |
| Repeated complaints | +20 |
| Negative sentiment | +15 |
| Unresolved issue | +20 |
| Payment problem | +10 |

### Risk Categories

| Risk Score | Category |
|---|---|
| 0–30 | Low Risk |
| 31–60 | Medium Risk |
| 61–100 | High Risk |

The score is a heuristic indicator, not a statistically calibrated churn probability.

Each assessment stores its contributing factors so that support teams can understand why a customer was flagged.

---

## Technology Stack

| Category | Technology |
|---|---|
| Frontend | React.js |
| Build Tool | Vite |
| Styling | Tailwind CSS |
| Backend | Python |
| API Framework | FastAPI |
| LLM | Google Gemini API |
| AI SDK | google-genai |
| Data Validation | Pydantic |
| Primary Database | MongoDB |
| Database Driver | PyMongo |
| Vector Database | ChromaDB |
| Embeddings | Gemini Embedding Model |
| Testing | Pytest |
| API Testing | HTTPX |
| Frontend Hosting | Vercel |
| Backend Hosting | Render |
| Version Control | Git and GitHub |

---

## Database Design

RetainIQ uses MongoDB as its primary application database and ChromaDB for vector storage.

### MongoDB Collections

| Collection | Description |
|---|---|
| `customers` | Customer profiles and subscription details |
| `conversations` | Customer messages and interaction history |
| `analyses` | Sentiment, intent, and churn-risk results |
| `tickets` | Customer support tickets |
| `approvals` | AI action approval records |

### ChromaDB

Stores:
- Document embeddings.
- Text chunks.
- Document identifiers.
- Source metadata.

MongoDB and ChromaDB have separate responsibilities: MongoDB manages application records, while ChromaDB supports semantic document retrieval.

---

## Installation and Setup

### Prerequisites

Install the following:

- Python 3.11 or a compatible supported Python version.
- Node.js and npm.
- MongoDB local installation or MongoDB Atlas account.
- Google Gemini API key.
- Git.

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/RetainIQ.git
cd RetainIQ
```

### 2. Backend Setup

Open PowerShell:

```powershell
cd backend

python -m venv .venv

.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

Start the backend:

```powershell
uvicorn app.main:app --reload --port 8000
```

Backend URL:

```text
http://127.0.0.1:8000
```

FastAPI Swagger documentation:

```text
http://127.0.0.1:8000/docs
```

### 3. Frontend Setup

Open another terminal:

```powershell
cd frontend

npm install

npm run dev
```

Frontend URL:

```text
http://localhost:5173
```

---

## Environment Variables

Create a `.env` file inside the backend directory.

Example:

```env
# --- Backend Application ---
APP_NAME=RetainIQ API
APP_VERSION=0.1.0
ENVIRONMENT=development
LOG_LEVEL=INFO
CORS_ORIGINS=http://localhost:5173

# --- Google Gemini AI (Configured in later steps) ---
GEMINI_API_KEY=your_gemini_api_key_here

# --- Databases (Configured in later steps) ---
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB_NAME=retainiq
CHROMA_PERSIST_DIR=./chroma_data

# --- Frontend (Vite exposes variables prefixed with VITE_) ---
VITE_API_BASE_URL=http://localhost:8000
```

Use `.env.example` as a template and never commit actual API keys or credentials to GitHub.

---

## AI Evaluation

RetainIQ aims to evaluate AI reliability instead of relying only on successful API responses.

The evaluation dataset will contain sample customer conversations with expected sentiment, intent, and churn indicators.

### Evaluation Metrics

| Metric | Purpose |
|---|---|
| Sentiment Accuracy | Measures sentiment classification correctness |
| Intent Accuracy | Measures customer intent classification |
| Structured Output Validity | Checks whether AI responses match the expected schema |
| Retrieval Relevance | Evaluates retrieved document chunks |
| Response Grounding | Checks whether generated responses are supported by retrieved context |
| Response Latency | Measures AI processing time |
| API Error Rate | Tracks failed AI requests |

Evaluation results will be documented after running actual experiments.

---

## Security and Reliability

- Store API keys in environment variables.
- Never expose Gemini API credentials in the frontend.
- Validate uploaded documents and file sizes.
- Validate LLM-generated structured outputs.
- Apply backend authorization to sensitive operations.
- Require human approval for sensitive business actions.
- Handle API rate limits and failures.
- Log AI tool executions and approval events.
- Prevent duplicate ticket or action execution.

---

## Future Improvements

- Machine learning-based churn prediction using historical customer data.
- MCP integration for external tools.
- Email and CRM integrations.
- Advanced AI agent orchestration.
- Real-time customer conversation monitoring.
- AI observability and tracing.
- Multi-tenant business support.

---

## Project Goals

RetainIQ is being developed as an AI Engineering portfolio project to demonstrate practical implementation of:

- Large Language Model integration.
- Prompt engineering and structured outputs.
- Retrieval-Augmented Generation.
- Vector databases and semantic search.
- AI agents and function calling.
- Human-in-the-loop workflows.
- REST API development.
- Database integration.
- AI evaluation and reliability.

---

**RetainIQ — Turn customer signals into retention actions.**