# URL Validation & TLD Correction System

A multi-layer async system for validating URLs and correcting incorrect TLDs using entirely free and open-source tools.

## 🌟 Features

- **Five-Layer Validation**: DNS → HTTP → WHOIS → Search → AI validation pipeline
- **Async Processing**: High-performance concurrent validation with rate limiting
- **TLD Correction**: Intelligent TLD variation testing and correction
- **AI-Powered Domain Correction**: OpenRouter integration for intelligent domain suggestions
- **Free & Open Source**: Optional API key for enhanced AI features
- **Comprehensive Results**: Detailed CSV exports with validation statistics
- **Configurable**: Extensive configuration options via Pydantic settings
- **Smart Optimizations**: Adaptive timeouts, regional DNS, business-type prioritization

## 📋 Table of Contents

- [Architecture](#architecture)
- [Installation](#installation)
- [Usage](#usage)
- [Configuration](#configuration)
- [Input Format](#input-format)
- [Output Files](#output-files)
- [Performance](#performance)
- [API Reference](#api-reference)
- [Troubleshooting](#troubleshooting)

## 🏗️ Architecture

### Five-Layer Validation Pipeline

```
Input URLs (1000)
    ↓
Layer 1: DNS Validation (filters to ~600)
    ↓
Layer 2: HTTP Validation (filters to ~400)
    ↓
Layer 3: WHOIS Validation (filters to ~300)
    ↓
Layer 4: Search Validation (for ~50 failures)
    ↓
Layer 5: AI Correction (for remaining failures)
    ↓
Output: Validated + Corrected URLs (85-90% success rate)
```

#### Layer 1: DNS Validator (`src/validators/dns_validator.py`)
- **Purpose**: Fast initial filtering using async DNS lookups
- **Features**:
  - Tests multiple TLD variants (.com, .net, .org, .io, .co, .us, .ai)
  - Uses `aiodns` for async DNS resolution
  - 100 concurrent requests with semaphore
  - 5-second timeout per lookup
  - ~50-100ms per domain

#### Layer 2: HTTP Validator (`src/validators/http_validator.py`)
- **Purpose**: Verifies websites are live and accessible
- **Features**:
  - Tests HTTP/HTTPS connectivity with `aiohttp`
  - Accepts status codes: 200, 301, 302
  - Follows redirects (max 3)
  - 50 concurrent requests via semaphore
  - 10-second timeout per request
  - User-Agent rotation

#### Layer 3: WHOIS Validator (`src/validators/whois_validator.py`)
- **Purpose**: Verifies domain registration
- **Features**:
  - Uses `asyncwhois.aio_lookup()` for async queries
  - Rate limiting: 10 queries/second
  - Extracts registrar, creation date, expiration
  - Built-in caching to avoid duplicate queries

#### Layer 4: Search Validator (`src/validators/search_validator.py`)
- **Purpose**: Intelligent verification using DuckDuckGo API
- **Features**:
  - Searches: "{business_name} official website"
  - Parses results to find correct domain
  - Rate limiting: 30 queries/minute
  - Domain extraction and scoring
  - No API key required

#### Layer 5: AI Validator (`src/utils/ai_corrector.py`)
- **Purpose**: AI-powered domain correction using OpenRouter API
- **Features**:
  - Uses Meta Llama 3.1 8B model (free/low-cost tier available)
  - Generates creative domain suggestions for failed URLs
  - Context-aware: considers business type and industry
  - Fallback protection: gracefully disables without API key
  - Optional: Get free API key from [OpenRouter](https://openrouter.ai/keys)

### Core Components

#### Coordinator (`src/core/coordinator.py`)
Main orchestration logic that processes URLs through all layers.

#### Rate Limiter (`src/core/rate_limiter.py`)
Adaptive rate limiting using deque-based tracking with burst handling.

#### Result Manager (`src/core/result_manager.py`)
Results aggregation and CSV export functionality.

#### URL Parser (`src/utils/url_parser.py`)
URL normalization and parsing utilities.

#### TLD Generator (`src/utils/tld_generator.py`)
TLD variation generator for domain testing.

## 🚀 Installation

### Prerequisites

- Python 3.8+
- pip package manager

### Setup

```bash
# Clone or navigate to the project directory
cd "URL Validation & TLD Correction System"

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Dependencies

```text
# Core async libraries
aiohttp==3.9.1
asyncio==3.4.3
aiofiles==23.2.1

# WHOIS functionality
asyncwhois==1.1.3
python-whois==0.8.0

# DNS resolution
aiodns==3.1.1
dnspython==2.4.2

# HTTP enhancements
aiohttp-retry==2.8.3

# URL parsing
validators==0.22.0
tldextract==5.1.1

# Search API
duckduckgo-search==3.9.6

# Data handling
pandas==2.1.4

# Configuration
python-dotenv==1.0.0
pydantic==2.5.3
pydantic-settings==2.1.0

# Logging
loguru==0.7.2
tqdm==4.66.1
```

## 🤖 AI Setup (Optional)

For enhanced domain correction with AI:

### 1. Get OpenRouter API Key
Visit [OpenRouter](https://openrouter.ai/keys) and create a free account to get your API key.

### 2. Configure API Key
Set the environment variable:
```bash
# Windows
set AI_API_KEY=sk-or-v1-your-api-key-here

# Linux/Mac
export AI_API_KEY=sk-or-v1-your-api-key-here
```

Or create a `.env` file:
```bash
AI_API_KEY=sk-or-v1-your-api-key-here
```

### 3. Choose Your Model
The system defaults to `meta-llama/llama-3.1-8b-instruct` which has a free/low-cost tier. You can change it in settings:
```python
AI_MODEL_NAME = "mistralai/mistral-7b-instruct"  # Alternative free option
```

### Benefits
- **Higher Success Rate**: AI can correct domains that other methods miss
- **Context-Aware**: Considers business type for better suggestions
- **Fallback Protection**: System works without AI if key not provided

## 💡 Usage

### Basic Usage

```bash
# Activate virtual environment
source venv/bin/activate  # or venv\Scripts\activate on Windows

# Validate URLs from CSV file
python main.py data/input/urls_to_validate.csv
```

### Advanced Usage

```bash
# Validate with custom batch size
python main.py data/input/urls_to_validate.csv --batch-size 50

# Validate single URL
python main.py --single-url "example.com" --business-name "Example Corp" --category "Technology"

# Validate configuration
python main.py --validate-config

# Verbose logging
python main.py data/input/urls_to_validate.csv --verbose

# Quiet mode (no progress bars)
python main.py data/input/urls_to_validate.csv --quiet

# Custom output directory
python main.py data/input/urls_to_validate.csv --output-dir "./custom_output"
```

### Command Line Options

```
positional arguments:
  input_file            Path to input CSV file containing URLs to validate

optional arguments:
  --single-url URL      Validate a single URL (requires --business-name)
  --business-name NAME  Business name for single URL validation
  --category CATEGORY   Business category for single URL validation
  --batch-size SIZE     Processing batch size (default: from config)
  --validate-config     Validate configuration and exit
  --config-file FILE    Path to custom configuration file
  --output-dir DIR      Output directory (default: from config)
  --verbose, -v         Enable verbose logging
  --quiet, -q           Suppress progress bars and non-error output
```

## ⚙️ Configuration

### Configuration Files

- **Settings**: `src/config/settings.py` (Pydantic-based configuration)
- **TLDs**: `src/config/tlds.json` (TLD categories and lists)
- **Environment**: `.env` (optional environment variables)

### Key Settings

```python
# Rate Limits
DNS_CONCURRENT = 100      # Concurrent DNS queries
WHOIS_QPS = 10           # WHOIS queries per second
HTTP_CONCURRENT = 50     # Concurrent HTTP requests
SEARCH_QPM = 30          # Search queries per minute

# Timeouts
DNS_TIMEOUT = 5          # DNS query timeout (seconds)
WHOIS_TIMEOUT = 15       # WHOIS query timeout (seconds)
HTTP_TIMEOUT = 10        # HTTP request timeout (seconds)

# Validation Layers
ENABLE_DNS_VALIDATION = True
ENABLE_HTTP_VALIDATION = True
ENABLE_WHOIS_VALIDATION = True
ENABLE_SEARCH_VALIDATION = True
ENABLE_AI_CORRECTION = True  # Requires API key

# AI Configuration (OpenRouter)
AI_MODEL_NAME = "meta-llama/llama-3.1-8b-instruct"  # Free/low-cost tier model
AI_API_KEY = None  # Set to enable AI correction
AI_BASE_URL = "https://openrouter.ai/api/v1"
AI_TIMEOUT = 30

# Output
OUTPUT_DIR = "data/output"
LOG_LEVEL = "INFO"
BATCH_SIZE = 100
```

### Environment Variables

Create a `.env` file to override settings:

```bash
# Rate limits
DNS_CONCURRENT=50
WHOIS_QPS=5

# Timeouts
HTTP_TIMEOUT=15

# AI Configuration
AI_API_KEY=sk-or-v1-...  # Your OpenRouter API key
AI_MODEL_NAME=meta-llama/llama-3.1-8b-instruct

# Output
OUTPUT_DIR=./results
LOG_LEVEL=DEBUG
```

## 📥 Input Format

### CSV Format

The input file must be a CSV with the following columns:

| Column | Required | Description |
|--------|----------|-------------|
| `url` | Yes | The URL to validate |
| `business_name` | Yes | Name of the business/company |
| `category` | No | Business category (Technology, Retail, etc.) |

### Sample Input (`data/input/urls_to_validate.csv`)

```csv
url,business_name,category
example.com,Example Corp,Technology
testsite.com,Test Site LLC,E-commerce
mybusiness.com,My Business Inc,Services
techstartup.io,Tech Startup Inc,Technology
```

## 📤 Output Files

The system generates four output files in `data/output/`:

### 1. `validated_urls.csv` - Successfully validated URLs
```csv
original_url,business_name,category,final_url,validation_method,confidence_score,processed_at
example.com,Example Corp,Technology,https://example.com,dns,1.0,2024-01-01T10:00:00
```

### 2. `corrections.csv` - URL corrections
```csv
original_url,business_name,category,corrected_url,correction_method,original_domain,corrected_domain,confidence_score,processed_at
example.com,Example Corp,Technology,https://example.co,search,example.com,example.co,0.8,2024-01-01T10:00:00
```

### 3. `failed_urls.csv` - Failed validations
```csv
original_url,business_name,category,failure_reason,last_attempted_url,validation_stage,error_details,processed_at
invalid-domain.com,Test Company,,DNS resolution failed,,dns,DNSError,2024-01-01T10:00:00
```

### 4. `processing_stats.json` - Processing statistics
```json
{
  "summary": {
    "total_processed": 1000,
    "valid_urls": 650,
    "corrected_urls": 150,
    "failed_urls": 200,
    "success_rate": 0.8,
    "correction_rate": 0.15
  },
  "processing_details": {
    "start_time": "2024-01-01T10:00:00",
    "end_time": "2024-01-01T10:15:30",
    "total_duration_seconds": 930.5,
    "layer_stats": {
      "dns": {
        "total_processed": 1000,
        "successful": 750,
        "failed": 250,
        "total_time": 45.2,
        "avg_time_per_item": 0.045
      }
    }
  }
}
```

## ⚡ Performance

### Benchmarks (for 1,000 URLs)

| Layer | Time | Success Rate | Notes |
|-------|------|-------------|--------|
| DNS | ~30 seconds | ~75% | 100 concurrent |
| HTTP | ~3 minutes | ~65% | 50 concurrent, 10s timeout |
| WHOIS | ~5 minutes | ~60% | 10 qps rate limit |
| Search | ~2 minutes | ~50% | 30 qpm rate limit |
| **Total** | **10-12 minutes** | **80%** | End-to-end |

### Optimization Strategies

- **Caching**: Redis integration for cross-run caching
- **Batch Processing**: Process in chunks of 500-1000 URLs
- **Parallel Execution**: Run DNS+HTTP in parallel where possible
- **Early Exit**: Skip layers for high-confidence results
- **Smart TLD Selection**: Prioritize .com, then .net, .org based on business type

## 🔧 API Reference

### Core Classes

#### URLValidationCoordinator

```python
from src.core.coordinator import URLValidationCoordinator
from src.config.settings import Settings

config = Settings()
coordinator = URLValidationCoordinator(config)

# Validate URLs from file
results = await coordinator.validate_urls("data/input/urls.csv")

# Validate single URL
result = await coordinator.validate_single_url("example.com", "Example Corp")
```

#### Individual Validators

```python
from src.validators.dns_validator import DNSValidator
from src.validators.http_validator import HTTPValidator

dns_validator = DNSValidator(concurrent_limit=100, timeout=5)
http_validator = HTTPValidator(concurrent_limit=50, timeout=10)

# Validate domains
dns_results = await dns_validator.validate_batch(["example.com", "test.com"])
http_results = await http_validator.validate_batch(["https://example.com"])
```

### Configuration

```python
from src.config.settings import Settings, get_settings

# Load settings
config = Settings()

# Get specific values
dns_limit = config.DNS_CONCURRENT
tlds = config.get_all_tlds()

# Modify settings
config.HTTP_TIMEOUT = 15
config.LOG_LEVEL = "DEBUG"
```

## 🔍 Troubleshooting

### Common Issues

#### 1. Import Errors
```
ModuleNotFoundError: No module named 'aiohttp'
```
**Solution**: Install dependencies
```bash
pip install -r requirements.txt
```

#### 2. DNS Resolution Failures
**Cause**: Local DNS issues or network restrictions
**Solution**: Check network connectivity and DNS settings

#### 3. Rate Limiting Errors
**Cause**: Too many requests to WHOIS/search services
**Solution**: Reduce rate limits in configuration
```python
WHOIS_QPS = 5  # Reduce from default 10
SEARCH_QPM = 15  # Reduce from default 30
```

#### 4. Memory Issues
**Cause**: Large datasets processed in memory
**Solution**: Reduce batch size
```bash
python main.py data/input/urls.csv --batch-size 50
```

#### 5. Permission Errors
```
PermissionError: [Errno 13] Permission denied: 'logs/validation.log'
```
**Solution**: Ensure write permissions for output directories

### Debug Mode

Enable verbose logging for detailed troubleshooting:

```bash
python main.py data/input/urls.csv --verbose
```

### Validation Testing

Test configuration before running:

```bash
python main.py --validate-config
```

## 📊 Validation Logic

### URL Processing Flow

1. **Input Parsing**: Read CSV, normalize URLs
2. **DNS Layer**: Test domain resolution with TLD variations
3. **HTTP Layer**: Verify website accessibility
4. **WHOIS Layer**: Check domain registration status
5. **Search Layer**: Find correct domains via DuckDuckGo search
6. **AI Correction**: Generate domain suggestions using OpenRouter (optional)
7. **Results Export**: Generate CSV and JSON outputs

### Confidence Scoring

- **DNS Valid**: 1.0 (highest confidence)
- **HTTP Valid**: 1.0 (confirmed working website)
- **WHOIS Valid**: 0.9 (registered domain)
- **Search Corrected**: 0.8 (search-based correction)
- **AI Corrected**: 0.7 (AI-generated suggestions)

### Error Handling

- **Timeout Handling**: Automatic retry with exponential backoff
- **Rate Limit Adaptation**: Dynamic rate limiting based on errors
- **Graceful Degradation**: Continue processing despite individual failures
- **Detailed Logging**: Comprehensive error tracking and reporting

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🙏 Acknowledgments

- **aiohttp**: Async HTTP client
- **asyncwhois**: Async WHOIS lookups
- **aiodns**: Async DNS resolution
- **duckduckgo-search**: Free search API
- **tldextract**: TLD parsing library
- **pydantic**: Configuration management
- **OpenRouter**: AI model API for domain correction
- **Meta Llama**: AI model for intelligent domain suggestions

---

**Note**: This system uses free, public APIs and services. The AI correction feature is optional and requires a free API key from OpenRouter. Please respect rate limits and terms of service for all external services used.

