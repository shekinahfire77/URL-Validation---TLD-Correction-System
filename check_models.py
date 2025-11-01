#!/usr/bin/env python3
"""
Check available OpenRouter models
"""
import requests
import json

def check_openrouter_models():
    try:
        print("Fetching OpenRouter models...")
        response = requests.get('https://openrouter.ai/api/v1/models', timeout=10)

        if response.status_code == 200:
            data = response.json()
            models = data.get('data', [])

            print(f"\nFound {len(models)} total models")

            # Look for free or low-cost models
            free_models = []
            for model in models:
                pricing = model.get('pricing', {})
                # Check if completion cost is 0 (free)
                if pricing.get('completion') == '0':
                    free_models.append(model)

            print(f"\nFree models ({len(free_models)}):")
            for model in free_models[:15]:  # Show first 15
                print(f"  - {model['id']}")

            # Also show some popular models that might have free tiers
            popular_free = [
                'microsoft/wizardlm-2-8x22b',
                'meta-llama/llama-3.1-8b-instruct',
                'mistralai/mistral-7b-instruct',
                'google/gemma-7b-it',
                'anthropic/claude-3-haiku'
            ]

            print("
Recommended models to try:")
            for model_id in popular_free:
                model = next((m for m in models if m['id'] == model_id), None)
                if model:
                    pricing = model.get('pricing', {})
                    completion_cost = pricing.get('completion', 'unknown')
                    print(f"  - {model_id} (completion: ${completion_cost})")
                else:
                    print(f"  - {model_id} (not found)")

        else:
            print(f"Error: HTTP {response.status_code}")

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_openrouter_models()


