#!/usr/bin/env python3
"""
Check for truly free models on OpenRouter
"""
import requests
import json

def check_free_models():
    url = 'https://openrouter.ai/api/v1/models'
    headers = {'User-Agent': 'URL-Validator/1.0'}

    try:
        print("🔍 Checking OpenRouter for free models...")
        response = requests.get(url, headers=headers, timeout=10)

        if response.status_code == 200:
            data = response.json()
            models = data.get('data', [])

            print(f"📊 Found {len(models)} models total")

            # Find truly free models (completion cost = 0)
            free_models = []
            for model in models:
                pricing = model.get('pricing', {})
                completion_cost = pricing.get('completion', '0')

                if completion_cost == '0':
                    free_models.append(model)

            print(f"\n🆓 FREE MODELS (completion cost = 0):")
            print("-" * 50)

            if free_models:
                for model in free_models:
                    print(f"✅ {model['id']}")
            else:
                print("❌ No completely free models found")

            # Show very low-cost alternatives
            print("
💰 VERY LOW-COST MODELS (< $0.0001 per 1K tokens):")
            print("-" * 60)

            low_cost_models = []
            for model in models:
                pricing = model.get('pricing', {})
                completion_cost = pricing.get('completion', '0')

                try:
                    cost = float(completion_cost)
                    if 0 < cost < 0.0001:  # Less than $0.0001 per 1K tokens
                        low_cost_models.append((model, cost))
                except:
                    continue

            if low_cost_models:
                # Sort by cost
                low_cost_models.sort(key=lambda x: x[1])

                for model, cost in low_cost_models[:15]:  # Show top 15
                    print(".8f")
            else:
                print("❌ No very low-cost models found")

            # Show some popular models that might be free or low-cost
            print("
🔍 RECOMMENDED MODELS TO CHECK:")
            print("-" * 40)

            recommended = [
                'microsoft/wizardlm-2-8x22b',
                'meta-llama/llama-3.1-8b-instruct',
                'mistralai/mistral-7b-instruct',
                'google/gemma-7b-it',
                'anthropic/claude-3-haiku',
                'huggingface/zephyr-7b-beta',
                'openchat/openchat-7b',
                'phind/phind-codellama-34b-v2'
            ]

            for model_id in recommended:
                model = next((m for m in models if m['id'] == model_id), None)
                if model:
                    pricing = model.get('pricing', {})
                    completion_cost = pricing.get('completion', 'unknown')
                    print(f"• {model_id}: ${completion_cost}/1K tokens")
                else:
                    print(f"• {model_id}: not found")

        else:
            print(f"❌ API request failed: {response.status_code}")
            print(response.text[:500])

    except Exception as e:
        print(f"❌ Request failed: {e}")

if __name__ == "__main__":
    check_free_models()


