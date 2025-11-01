/**
 * Cloudflare Worker - Search Request Distributor (Worker 2)
 * Distributes search requests to reduce rate limiting effects from single IP
 */

// Configuration
let requestTimeout = 30000; // 30 seconds
let maxRetries = 3;

/**
 * Initialize configuration from environment variables
 */
function initializeConfig() {
  requestTimeout = parseInt(TIMEOUT || '30') * 1000;
  maxRetries = parseInt(MAX_RETRIES || '3');

  console.log(`Worker 2 initialized with timeout: ${requestTimeout}ms, max retries: ${maxRetries}`);
}

/**
 * Handle search requests by forwarding to DuckDuckGo
 */
async function handleSearchRequest(request) {
  try {
    // Extract search query from URL parameters
    const url = new URL(request.url);
    const query = url.searchParams.get('q');
    const format = url.searchParams.get('format') || 'json';

    if (!query) {
      return new Response('Missing search query parameter "q"', { status: 400 });
    }

    console.log(`Worker 2 processing search query: ${query}`);

    // Forward to DuckDuckGo API
    const ddgUrl = `https://api.duckduckgo.com/?q=${encodeURIComponent(query)}&format=${format}&no_html=1&skip_disambig=1`;

    let lastError;
    for (let attempt = 1; attempt <= maxRetries; attempt++) {
      try {
        console.log(`Worker 2 attempt ${attempt} for query: ${query}`);

        const searchRequest = new Request(ddgUrl, {
          method: 'GET',
          headers: {
            'User-Agent': 'Mozilla/5.0 (compatible; Cloudflare-Worker-2/1.0)',
            'Accept': 'application/json, text/plain, */*',
          },
          cf: {
            timeout: requestTimeout,
            // Use Cloudflare's cache to reduce external requests
            cacheTtl: 300, // 5 minutes
          }
        });

        const response = await fetch(searchRequest, {
          timeout: requestTimeout
        });

        if (response.ok) {
          // Get the response text
          const responseText = await response.text();

          // Check if it's JavaScript callback format (DuckDuckGo sometimes returns this)
          let jsonData;
          if (responseText.startsWith('ddg_spice_') || responseText.includes('(')) {
            // Try to extract JSON from JavaScript callback
            const jsonMatch = responseText.match(/\{[\s\S]*\}/);
            if (jsonMatch) {
              try {
                jsonData = JSON.parse(jsonMatch[0]);
              } catch (parseError) {
                console.error('Failed to parse JSON from JavaScript callback');
                jsonData = { error: 'Failed to parse response' };
              }
            } else {
              jsonData = { error: 'No JSON found in response' };
            }
          } else {
            // Try to parse as direct JSON
            try {
              jsonData = JSON.parse(responseText);
            } catch (parseError) {
              console.error('Failed to parse JSON response');
              jsonData = { error: 'Invalid JSON response' };
            }
          }

          // Return the parsed JSON data
          const responseHeaders = new Headers();
          responseHeaders.set('Content-Type', 'application/json');
          responseHeaders.set('X-Processed-By', 'Cloudflare-Worker-Proxy-2');
          responseHeaders.set('X-Query', query);
          responseHeaders.set('X-Attempt', attempt.toString());
          responseHeaders.set('Access-Control-Allow-Origin', '*');
          responseHeaders.set('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
          responseHeaders.set('Access-Control-Allow-Headers', 'Content-Type');

          return new Response(JSON.stringify(jsonData), {
            status: 200,
            headers: responseHeaders
          });
        } else {
          lastError = `HTTP ${response.status}: ${response.statusText}`;
          console.log(`Worker 2 attempt ${attempt} failed: ${lastError}`);

          // If not the last attempt, wait before retrying
          if (attempt < maxRetries) {
            await new Promise(resolve => setTimeout(resolve, attempt * 1000));
          }
        }

      } catch (error) {
        lastError = error.message;
        console.log(`Worker 2 attempt ${attempt} error: ${lastError}`);

        // If not the last attempt, wait before retrying
        if (attempt < maxRetries) {
          await new Promise(resolve => setTimeout(resolve, attempt * 1000));
        }
      }
    }

    // All attempts failed
    console.error(`Worker 2: All ${maxRetries} attempts failed for query: ${query}`);
    return new Response(`Search failed after ${maxRetries} attempts: ${lastError}`, {
      status: 502,
      headers: {
        'X-Error': lastError,
        'Access-Control-Allow-Origin': '*'
      }
    });

  } catch (error) {
    console.error(`Worker 2: Search request processing error: ${error.message}`);
    return new Response(`Request processing error: ${error.message}`, { status: 500 });
  }
}

/**
 * Handle other types of requests (fallback)
 */
async function handleOtherRequest(request) {
  // For any other requests, return a simple info response
  const url = new URL(request.url);
  return new Response(`Cloudflare Worker Proxy 2 - Search Distributor\n\nUsage: ${url.origin}?q=search+query&format=json`, {
    headers: {
      'Content-Type': 'text/plain',
      'Access-Control-Allow-Origin': '*'
    }
  });
}

/**
 * Handle CORS preflight requests
 */
function handleOptions(request) {
  return new Response(null, {
    status: 200,
    headers: {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET, POST, PUT, DELETE, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type, Authorization',
      'Access-Control-Max-Age': '86400'
    }
  });
}

/**
 * Main request handler
 */
export default {
  async fetch(request, env, ctx) {
    // Initialize configuration on first request
    if (typeof globalThis.initialized === 'undefined') {
      // Set global variables from environment
      globalThis.TIMEOUT = env.TIMEOUT || TIMEOUT;
      globalThis.MAX_RETRIES = env.MAX_RETRIES || MAX_RETRIES;
      initializeConfig();
      globalThis.initialized = true;
    }

    // Handle CORS
    if (request.method === 'OPTIONS') {
      return handleOptions(request);
    }

    // Route requests based on path/query parameters
    const url = new URL(request.url);

    // If it has a search query parameter, treat it as a search request
    if (url.searchParams.has('q')) {
      return await handleSearchRequest(request);
    }

    // Otherwise, handle as other request
    return await handleOtherRequest(request);
  }
};
