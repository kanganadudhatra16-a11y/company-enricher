import os
import json
import time
import re
import urllib.parse
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl
import requests
from bs4 import BeautifulSoup
import tldextract
from openai import OpenAI

app = FastAPI(title="Company Data Enricher B2B App")

# CRITICAL: Allow your Frontend HTML file to communicate securely with your Backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global in-memory data store acting as our database
DATABASE = []

# OpenAI Client Setup (Reads automatically from Environment Variables on host platform)
client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

# Data validation structures
class EnrichRequest(BaseModel):
    website_name: str
    company_url: str

# --- WEB SCRAPER HOOKS ---
def fetch_and_clean_html(url):
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        res = requests.get(url, headers=headers, timeout=8)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, 'html.parser')
            for element in soup(["script", "style", "nav", "footer", "header", "form"]):
                element.decompose()
            return re.sub(r'\s+', ' ', soup.get_text()).strip()[:6000]
    except Exception:
        pass
    return ""

# --- MANDATORY ENDPOINT 1: POST /enrich ---
@app.post("/enrich")
async def enrich_company(payload: EnrichRequest):
    url = payload.company_url
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
        
    print(f"Scraping metadata details for target: {url}")
    raw_text = fetch_and_clean_html(url)
    
    system_prompt = (
        "You are an elite corporate research assistant. Extract B2B profile structures. "
        "Strictly avoid hallucinations. Use empty strings \"\" or empty lists [] if missing.\n"
        "Return a strictly compliant JSON object with keys: website_name, company_name, "
        "address, mobile_number, mail, core_service, target_customer, probable_pain_point, outreach_opener."
    )
    
    try:
        # Request extraction structure
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"URL: {url}\nContent: {raw_text}"}
            ],
            temperature=0.1
        )
        
        enriched_data = json.loads(response.choices[0].message.content)
        
        # Override or keep tracking parameters for user record keeping requirement
        if payload.website_name:
            enriched_data["website_name"] = payload.website_name
            
        # Append to system tracking data history array
        DATABASE.append(enriched_data)
        return enriched_data

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to extract profile: {str(e)}")

# --- MANDATORY ENDPOINT 2: GET /results ---
@app.get("/results")
async def get_results():
    return DATABASE