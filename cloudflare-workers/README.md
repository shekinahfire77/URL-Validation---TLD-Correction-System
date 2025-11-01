# Cloudflare Workers - Reverse Proxy System

This directory contains Cloudflare Workers that serve as reverse proxies for the URL validation system's search functionality. Instead of using direct proxy servers, requests are routed through these Cloudflare Workers which then forward them through rotating proxy servers.

## Architecture

```
Search Request → Cloudflare Worker → Proxy Server → Target Website
       ↑                                        ↓
   Rotation Logic                    Search Results
```

## Workers

- **proxy-worker-1**: Primary reverse proxy worker
- **proxy-worker-2**: Secondary reverse proxy worker
- **proxy-worker-3**: Tertiary reverse proxy worker

Each worker rotates through a different set of proxy servers for load balancing and redundancy.

## Configuration

### Environment Variables

Each worker can be configured with the following environment variables:

- `PROXY_SERVERS`: Comma-separated list of proxy server URLs
  - Format: `https://proxy1.example.com:8080,https://proxy2.example.com:8080,socks5://proxy3.example.com:1080`
- `ROTATION_ENABLED`: Enable/disable proxy rotation (default: `true`)
- `TIMEOUT`: Request timeout in seconds (default: `30`)

### Example Configuration

```toml
[vars]
PROXY_SERVERS = "https://proxy1.example.com:8080,https://proxy2.example.com:8080"
ROTATION_ENABLED = "true"
TIMEOUT = "30"
```

## Deployment

### Prerequisites

1. Install Wrangler CLI:
   ```bash
   npm install -g wrangler
   ```

2. Login to Cloudflare:
   ```bash
   wrangler auth login
   ```

### Deploy Workers

Use the deployment script:

```bash
chmod +x ../deploy_workers.sh
../deploy_workers.sh
```

Or deploy manually:

```bash
cd proxy-worker-1
wrangler deploy
cd ../proxy-worker-2
wrangler deploy
cd ../proxy-worker-3
wrangler deploy
```

## Integration with URL Validation System

### Update Settings

After deployment, update `src/config/settings.py`:

```python
CLOUDFLARE_WORKERS = [
    "https://proxy-worker-1.your-account.workers.dev",
    "https://proxy-worker-2.your-account.workers.dev",
    "https://proxy-worker-3.your-account.workers.dev"
]
ENABLE_CLOUDFLARE_PROXY = True
```

### How It Works

1. **Search Request**: The `SearchValidator` sends search queries through Cloudflare Workers
2. **Proxy Rotation**: Each worker rotates through its configured proxy servers
3. **Request Forwarding**: Workers forward requests to DuckDuckGo or other search engines through proxies
4. **Result Processing**: Search results are returned through the proxy chain

### Fallback Logic

The system uses a three-tier fallback approach:

1. **Primary**: SearXNG (meta-search engine)
2. **Secondary**: Cloudflare Workers with proxy rotation
3. **Fallback**: Direct DuckDuckGo (no proxy)

## Security Considerations

- Workers include CORS headers for cross-origin requests
- All proxy configurations are stored as environment variables
- Request timeouts prevent hanging connections
- Failed proxy requests automatically fallback to direct connections

## Monitoring

Each worker logs proxy usage and errors. Monitor your Cloudflare dashboard for:

- Request volume and success rates
- Error rates and timeout occurrences
- Geographic distribution of requests

## Troubleshooting

### Common Issues

1. **Worker Deployment Fails**: Check Wrangler authentication and account permissions
2. **Proxy Requests Fail**: Verify proxy server URLs and credentials
3. **Timeout Errors**: Increase timeout values or check proxy server performance
4. **CORS Issues**: Ensure proper CORS headers are configured

### Logs

View worker logs:
```bash
wrangler tail proxy-worker-1
```

### Testing

Test individual workers:
```bash
curl "https://proxy-worker-1.your-account.workers.dev?url=https://httpbin.org/get"
```
