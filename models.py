# Schema für die JSONs auf dem Swagger Server
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

class Article(BaseModel):
    title: Optional[str] = None
    url: Optional[str] = None
    hostname: Optional[str] = None
    timestamp: Optional[datetime] = None
    description: Optional[str] = None
    keywords: Optional[str] = None
    lang: Optional[str] = None
    h1: Optional[str] = None
    h2: Optional[List[str]] = None
    text: Optional[str] = None

    model_config = {
        "json_schema_extra": {
            "example": {
                "title": "Testartikel",
                "url": "https://example.com",
                "hostname": "example.com",
                "timestamp": "2025-08-08T13:55:40Z",
                "description": "Kurzbeschreibung",
                "keywords": "test, weaviate",
                "lang": "de",
                "h1": "Hauptüberschrift",
                "h2": ["Abschnitt A", "Abschnitt B"],
                "text": "Langer Beispieltext…"
            }
        }
    }
