
import os
import requests
from dotenv import load_dotenv

# Load .env file
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

print("Checking Gemini AI...")

if not API_KEY:
    print("FAILED: GEMINI_API_KEY not found!")
    raise SystemExit

print("API KEY: Found")
print("MODEL:", MODEL)

url = (
    f"https://generativelanguage.googleapis.com/"
    f"v1beta/models/{MODEL}:generateContent"
)

try:
    response = requests.post(
        url,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": API_KEY
        },
        json={
            "contents": [
                {
                    "parts": [
                        {"text": "Reply only: Gemini is working!"}
                    ]
                }
            ]
        },
        timeout=90
    )

    print("HTTP STATUS:", response.status_code)

    if response.ok:
        data = response.json()
        answer = data["candidates"][0]["content"]["parts"][0]["text"]
        print("\nSUCCESS:", answer)
    else:
        print("\nFAILED:")
        print(response.text[:1500])

except requests.RequestException as error:
    print("CONNECTION ERROR:", error)

