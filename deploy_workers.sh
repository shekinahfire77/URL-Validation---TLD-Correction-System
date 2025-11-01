#!/bin/bash

# Cloudflare Workers Deployment Script
# Deploys reverse proxy workers for URL validation system

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}🚀 Deploying Cloudflare Workers for URL Validation Proxy Rotation${NC}"

# Function to deploy a worker
deploy_worker() {
    local worker_name=$1
    local worker_dir=$2

    echo -e "${YELLOW}📦 Deploying ${worker_name}...${NC}"

    if [ ! -d "cloudflare-workers/${worker_dir}" ]; then
        echo -e "${RED}❌ Worker directory ${worker_dir} not found!${NC}"
        return 1
    fi

    cd "cloudflare-workers/${worker_dir}"

    # Deploy the worker
    if wrangler deploy; then
        echo -e "${GREEN}✅ ${worker_name} deployed successfully!${NC}"

        # Get the worker URL
        worker_url=$(wrangler tail --format=json 2>/dev/null | head -1 | jq -r '.url' 2>/dev/null || echo "")
        if [ -n "$worker_url" ]; then
            echo -e "${GREEN}🌐 Worker URL: ${worker_url}${NC}"
        fi
    else
        echo -e "${RED}❌ Failed to deploy ${worker_name}!${NC}"
        cd ../..
        return 1
    fi

    cd ../..
}

# Check if wrangler is installed
if ! command -v wrangler &> /dev/null; then
    echo -e "${RED}❌ Wrangler CLI is not installed. Please install it first:${NC}"
    echo "npm install -g wrangler"
    echo "or"
    echo "yarn global add wrangler"
    exit 1
fi

# Check if user is logged in
if ! wrangler whoami &> /dev/null; then
    echo -e "${YELLOW}⚠️  You need to login to Cloudflare first:${NC}"
    wrangler auth login
fi

# Deploy all workers
echo -e "${YELLOW}🔧 Starting deployment of proxy workers...${NC}"

deploy_worker "Proxy Worker 1" "proxy-worker-1"
deploy_worker "Proxy Worker 2" "proxy-worker-2"
deploy_worker "Proxy Worker 3" "proxy-worker-3"

echo -e "${GREEN}🎉 All proxy workers deployed successfully!${NC}"
echo ""
echo -e "${YELLOW}📝 Next steps:${NC}"
echo "1. Update your CLOUDFLARE_WORKERS in settings.py with the actual worker URLs"
echo "2. Configure proxy servers in each worker's wrangler.toml PROXY_SERVERS variable"
echo "3. Test the proxy rotation system"
echo ""
echo -e "${GREEN}💡 Note: The workers are configured with placeholder proxy servers.${NC}"
echo -e "${GREEN}   Update the PROXY_SERVERS environment variable for each worker with real proxy URLs.${NC}"
