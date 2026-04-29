# KAG/OpenSPG Research

## Executive Summary

KAG (Knowledge Augmented Generation) is a logical form-guided reasoning and retrieval framework built on the OpenSPG engine and Large Language Models (LLMs), designed to overcome traditional RAG limitations in professional domain knowledge bases. OpenSPG is a knowledge graph engine developed by Ant Group in collaboration with OpenKG, based on the SPG (Semantic-enhanced Programmable Graph) framework, which provides the foundational infrastructure for knowledge representation, construction, and reasoning that KAG leverages for enhanced question-answering and logical reasoning tasks.

## OpenSPG Framework

### Overview
OpenSPG is an open-source knowledge graph engine developed by Ant Group in collaboration with OpenKG, based on the SPG (Semantic-enhanced Programmable Graph) framework. SPG is a semantic representation framework that integrates Property Graph (LPG) structural simplicity with RDF semantic expressiveness, overcoming the industrial deployment challenges of complex RDF/OWL semantics while maintaining compatibility with big data systems.

**Core Concepts:**
- **Knowledge Graph (KG)**: A graph-based representation of knowledge with entities, relationships, and attributes
- **Property Graph**: Graph model where nodes and edges can have properties (attributes)
- **Schema**: Formal definition of entity types, relation types, and their constraints
- **SPG (Semantic-enhanced Programmable Graph)**: A framework that defines knowledge semantics through subject models, evolutionary models, and predicate models

### Key Components

- **SPG-Schema (Schema Center)**: Semantic modeling framework responsible for enhancing property graphs with formal semantics
- **SPG-Builder (Knowledge Center)**: Knowledge construction supporting both structured and unstructured data, with entity linking, concept standardization, and entity normalization operators
- **SPG-Reasoner (Reasoning Center)**: Logical rule reasoning using KGDSL (Knowledge Graph Domain Specific Language) for programmable symbolic representation
- **KNext (Programmable Framework)**: Extensible, procedural framework that abstracts core KG capabilities into componentized, framework-oriented, engine-built-in capabilities
- **Cloudext (Cloud Adaptation Layer)**: Extensible layer for adapting customized graph storage/calculation engines and ML frameworks

### Architecture

OpenSPG follows a layered architecture:

```
┌─────────────────────────────────────────────────────────┐
│                    Business Applications                 │
├─────────────────────────────────────────────────────────┤
│                      KNext Layer                        │
│  (Componentized KG capabilities, engine-business isolation)│
├─────────────────────────────────────────────────────────┤
│         SPG-Reasoner    │    SPG-Builder    │  SPG-Schema│
│      (Logic Rules)     │  (Construction)   │ (Modeling)  │
├─────────────────────────────────────────────────────────┤
│                   Cloudext Layer                        │
│        (Engine adapters, storage, ML framework)          │
├─────────────────────────────────────────────────────────┤
│              Storage & Compute Engines                   │
│         (Neo4j, other graph DBs, vector stores)        │
└─────────────────────────────────────────────────────────┘
```

The architecture enables:
- Isolation between engine and business logic
- Pluggable adaptation of basic engines and algorithmic services
- Progressive knowledge graph construction from incomplete data states
- Integration of symbolic reasoning with neural approaches

### API Surface

OpenSPG provides APIs through:
- **REST APIs**: HTTP endpoints for knowledge graph management (via openspg-server)
- **SDK**: Java/Scala SDK for programmatic access
- **KNext Framework**: Python-interfacing components for developers
- **MCP Protocol**: Model Context Protocol support for integration with AI agents (added in v0.8.0)

**Authentication**: Default credentials for product mode:
- Username: `openspg`
- Password: `openspg@kag`

**Key Endpoints** (product mode, default port 8887):
- `http://127.0.0.1:8887` - Main web interface
- Knowledge base management APIs
- Reasoning and Q&A APIs (HTTP API mode)

## KAG (Knowledge Augmented Generation)

### What is KAG?

KAG is a logical form-guided reasoning and retrieval framework that extends standard RAG (Retrieval-Augmented Generation) by addressing two key limitations:
1. **Gap between vector similarity and knowledge reasoning relevance**
2. **Insensitivity to knowledge logic** (numerical values, temporal relations, expert rules)

Unlike traditional RAG which relies primarily on vector similarity search, KAG integrates knowledge graph structures with LLMs through five key aspects:
1. LLM-friendly knowledge representation
2. Mutual-indexing between knowledge graphs and original chunks
3. Logical-form-guided hybrid reasoning engine
4. Knowledge alignment with semantic reasoning
5. Model capability enhancement for KAG

### Core Features

- **Knowledge and Chunk Mutual Indexing**: Integrates knowledge graph structures with original text chunks, enabling cross-index representation between graph structures and raw text blocks
- **Schema-Constrained Knowledge Construction**: Supports both schema-free information extraction and schema-constrained expert knowledge construction on the same knowledge type
- **Knowledge Alignment using Conceptual Semantic Reasoning**: Leverages semantic reasoning to align and disambiguate extracted knowledge, reducing noise from OpenIE (Open Information Extraction)
- **Logical Form-Guided Hybrid Reasoning**: Combines planning, reasoning, and retrieval operators to transform natural language problems into processes that integrate retrieval, KG reasoning, language reasoning, and numerical calculation
- **MCP Protocol Integration** (v0.8.0): Enables integration with external data sources (LBS, WebSearch) and symbolic solvers via Model Context Protocol
- **Multi-Mode Operation**: Supports "Simple Mode" and "Deep Reasoning" modes with streaming output capability
- **Lightweight Construction Mode** (v0.7): Reduces knowledge construction token costs by up to 89%

### Integration Points

**LLM Integration:**
- Supports various LLM backends through configuration
- Default/base model in benchmarks: Qwen2.5-72B
- Also supports smaller models (7B) for cost-efficient construction
- Compatible with OpenAI API, Ollama, DashScope (Alibaba), and custom endpoints

**Vector Database Integration:**
- Embedding models: bge-m3 (default in benchmarks)
- Configurable vectorizer through `vectorizer` configuration
- Supports vector similarity search as part of hybrid retrieval

**Graph Database Integration:**
- Primary support: **Neo4j** (through `neo4j` Python package)
- Graph structure storage for knowledge representation
- Cypher query support via `cypher_executor`

**Other Integrations:**
- **MCP Protocol** (v0.8.0): Integration with external tools and data sources
- **Document Processing**: PDF (`pypdf`, `pdfminer.six`), Word (`python-docx`), Markdown
- **Reranking Models**: Configurable through `kag.common.rerank_model`

### Python SDK / API

**Installation:**
```bash
# Clone repository
git clone https://github.com/OpenSPG/KAG.git
cd KAG

# Install in development mode
pip install -e .
```

**Python Version Support:** Python 3.10+ (recommended: Python 3.10 via conda or venv)

**Key Python Packages** (from requirements.txt):
- `neo4j` - Graph database driver
- `openai` - OpenAI API compatibility
- `ollama` - Local LLM support
- `dashscope` - Alibaba DashScope API
- `numpy>=1.23.1` - Numerical computations
- `pandas` - Data manipulation
- `pydantic` - Data validation
- `Jinja2>=3.0.3` - Template engine
- `networkx==3.1` - Graph algorithms
- `mcp==1.6.0` - Model Context Protocol support
- `httpx` - HTTP client
- `pypdf`, `pdfminer.six`, `python-docx` - Document processing
- `nltk==3.8.1`, `jieba==0.42.1` - NLP utilities

**Configuration** (kag_config.yaml example):
```yaml
# Project configuration
project:
  name: "your_project"
  base_dir: "./data"

# Model configuration
builder_model:
  type: "openai"  # or "ollama", "dashscope"
  model: "qwen2.5-72b"
  api_base: "http://localhost:11434/v1"  # for ollama
  api_key: "your_key"

solver_model:
  type: "openai"
  model: "qwen2.5-72b"
  api_base: "http://localhost:11434/v1"
  api_key: "your_key"

# Vectorizer configuration
vectorizer:
  type: "bge-m3"
  model_path: "BAAI/bge-m3"

# Knowledge base configuration
knowledge_base:
  type: "neo4j"
  uri: "bolt://localhost:7687"
  user: "neo4j"
  password: "your_password"
```

**Usage Modes:**
1. **Product Mode**: Docker-based deployment with web UI at `http://127.0.0.1:8887`
2. **Developer Mode (Toolkit)**: Python SDK for programmatic usage and customization
3. **MCP Mode** (v0.8.0): Integration into agent workflows via MCP protocol

## Version Analysis

- **OpenSPG version**: 0.8.0 (released June 29, 2025)
- **KAG version**: 0.8.0 (released June 27, 2025, matching KAG_VERSION file)
- **Python support**: Python 3.10+ (recommended)
- **Key dependencies**:
  - **Graph Database**: Neo4j (primary), with extensible adapters via Cloudext
  - **LLM Frameworks**: OpenAI API compatible, Ollama, DashScope
  - **Vector Stores**: Configurable through vectorizer component
  - **Deep Learning**: PyTorch-compatible (mentioned in literature, implicit in requirements)
  - **Web Framework**: Dash (for visualization), Flask/FastAPI (implied for APIs)
  - **NLP**: NLTK, jieba (Chinese segmentation)
  - **Document Processing**: PyPDF2, pdfminer.six, python-docx

**Release History:**
| Version | Date | Key Features |
|---------|------|--------------|
| 0.8.0 | 2025-06-27/29 | MCP protocol, public/private KB modes, KAG-Thinker model support |
| 0.7.1 | 2025-04-25 | Bug fixes, performance optimizations |
| 0.7 | 2025-04-17 | Static/iterative planning, multi-executor, lightweight build mode |
| 0.6 | 2025-01-07 | Schema management, domain knowledge injection, summary tasks |
| 0.5.1 | 2024-11-21 | Word docs support, concurrency settings |
| 0.5 | 2024-10-25 | Initial KAG release |

## Our Use Case Fit

**How KAG/OpenSPG fits Documentador's needs:**

### Document Ingestion
- ✅ **Excellent fit**: KAG supports multiple document formats (PDF, Word, Markdown)
- ✅ Built-in layout analysis that respects document structure (sections, chapters)
- ✅ Mutual indexing between chunks and knowledge graph structures
- ✅ Lightweight build mode reduces token costs by 89% for large document sets

### Code Understanding
- ⚠️ **Partial fit**: KAG is designed for general knowledge graphs, not specifically code
- ✅ Schema-constrained extraction can be adapted for code entities (functions, classes, modules)
- ✅ Custom extractors can be implemented via IndexManager extension
- ❌ No built-in code parser/AST analysis (would need custom development)

### Documentation Generation
- ✅ **Good fit**: KAG's hybrid reasoning can combine retrieved knowledge with LLM generation
- ✅ Logical form-guided reasoning helps maintain consistency in technical documentation
- ✅ Knowledge alignment reduces hallucinations when generating docs from source material
- ✅ Streaming output support for real-time documentation generation

### Source Attribution
- ✅ **Excellent fit**: Mutual indexing enables tracing generated content back to source chunks
- ✅ Knowledge graph structure preserves relationships between concepts and sources
- ✅ KAG v0.7+ includes linking generated content to original references
- ✅ Graph visualization capabilities for exploring knowledge provenance

**Overall Assessment**: KAG/OpenSPG provides a strong foundation for Documentador's knowledge management needs, with particularly strong capabilities in document ingestion, attribution, and structured knowledge representation. Code understanding would require custom schema and extractors, but the framework is extensible enough to support this.

## Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| **High token costs for knowledge construction** | High | Use Lightweight Build mode (89% cost reduction); use 7B models for construction, 72B for Q&A |
| **Complex setup (Neo4j, Docker, multiple services)** | Medium | Use product mode with docker-compose; document setup in KAG_INSTALLATION_GUIDE.md |
| **KAG primarily designed for Chinese/English, limited multilingual support** | Medium | Test with Spanish documentation; leverage multilingual LLMs (Qwen supports multiple languages) |
| **Rapid version changes (0.5 to 0.8 in ~8 months)** | Medium | Pin to specific version (0.8.0); document version in requirements.txt |
| **Limited documentation for custom extractors/retrievers** | Medium | Reference built-in examples (KnowledgeUnit, Chunk, AtomicQuery); engage with Discord community |
| **No built-in code understanding capabilities** | High (for code docs) | Develop custom schema for code entities; implement custom extractors via IndexManager |
| **MCP protocol is new (v0.8.0)** | Low | Monitor MCP ecosystem development; start with HTTP API mode for stability |
| **Dependency on external LLM APIs (cost/latency)** | Medium | Support local LLMs via Ollama; implement caching strategies |

## Recommended Configuration

Based on research, here is the recommended configuration for Documentador:

### KAG Mode Selection
- **Primary Mode**: `sdk` (Developer Mode / Toolkit)
  - Rationale: Documentador needs programmatic control for integration
  - Fallback: `http` mode for testing via product UI

### Environment Setup
```bash
# Create conda environment
conda create -n documentador-kag python=3.10
conda activate documentador-kag

# Clone and install KAG
git clone https://github.com/OpenSPG/KAG.git
cd KAG
pip install -e .

# Start dependent services (Neo4j, etc.) via docker-compose
curl -sSL https://raw.githubusercontent.com/OpenSPG/openspg/refs/heads/master/dev/release/docker-compose-west.yml -o docker-compose-west.yml
docker compose -f docker-compose-west.yml up -d
```

### KAG Configuration (kag_config.yaml)
```yaml
# Documentador KAG Configuration
project:
  name: "documentador"
  base_dir: "./kag_data"

# Use local LLM for cost control
builder_model:
  type: "ollama"
  model: "qwen2.5:14b"  # Balance between cost and quality
  api_base: "http://localhost:11434/v1"
  api_key: "ollama"  # Not used but required

solver_model:
  type: "ollama"
  model: "qwen2.5:72b"  # Higher quality for reasoning
  api_base: "http://localhost:11434/v1"
  api_key: "ollama"

# Embedding model
vectorizer:
  type: "bge-m3"
  model_path: "BAAI/bge-m3"
  device: "cuda"  # or "cpu"

# Neo4j configuration
knowledge_base:
  type: "neo4j"
  uri: "bolt://localhost:7687"
  user: "neo4j"
  password: "documentador_kag"  # Change in production

# Enable lightweight mode for cost efficiency
builder:
  lightweight: true
  model:
    execute:
      num: 5  # Concurrency

# Index types for documentation
index_manager:
  types:
    - "Chunk"        # Raw text chunks
    - "KnowledgeUnit" # Enhanced graph triples
    - "Outline"       # Document structure
    - "Summary"       # Document summaries
```

### Project Structure in KAG
```
documentador-kag/
├── kag_config.yaml          # Main configuration
├── schema/                  # SPG schema definitions
│   ├── document_schema.json # Document entity types
│   └── code_schema.json     # Code entity types (custom)
├── data/
│   ├── raw/                # Original documentation files
│   ├── processed/          # Processed chunks
│   └── kb/                 # Knowledge base data
├── custom/
│   ├── extractors/          # Custom index extractors
│   └── retrievers/         # Custom retrievers
└── output/                  # Generated documentation
```

### Authentication Method
- **Product Mode**: Username/password (openspg/openspg@kag)
- **API Mode**: No authentication by default (use network isolation or add reverse proxy with auth)
- **Developer Mode**: No authentication needed (local SDK usage)

## References

1. **OpenSPG GitHub Repository**: https://github.com/OpenSPG/openspg
2. **KAG GitHub Repository**: https://github.com/OpenSPG/KAG
3. **OpenSPG Official Documentation**: https://openspg.github.io/v2/
4. **KAG Paper (arXiv)**: https://arxiv.org/abs/2409.13731
   - Title: "KAG: Boosting LLMs in Professional Domains via Knowledge Augmented Generation"
   - Authors: Lei Liang, Mengshu Sun, Zhengke Gui, et al.
   - Date: September 2024 (v3: September 26, 2024)
5. **KAG Releases**: https://github.com/OpenSPG/KAG/releases
6. **OpenSPG Releases**: https://github.com/OpenSPG/openspg/releases
7. **KAG User Guide (Yuque)**: https://openspg.yuque.com/ndx6g9/docs_en
8. **SPG White Paper**: https://openspg.github.io/v2/blog/design_philosophy/white_paper/openspg
9. **KAG Discord Community**: https://discord.gg/PURG77zhQ7
10. **OpenKG Platform**: http://openkg.cn/

---

**Research Date**: April 28, 2026  
**KAG Version Researched**: 0.8.0  
**OpenSPG Version Researched**: 0.8.0  
**Paper Version**: arXiv:2409.13731v3
