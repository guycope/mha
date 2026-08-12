"""MHA RP Chatbot - Wiki Integration Router"""
from fastapi import APIRouter, HTTPException, UploadFile, File, Depends
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import httpx
import re
import json
from app.database import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Character, User
from sqlalchemy import select
from bs4 import BeautifulSoup
from app.auth import get_current_user, is_admin

router = APIRouter(prefix="/api/wiki", tags=["wiki"])


class WikiImportRequest(BaseModel):
    url: str
    css_selector: Optional[str] = None


class CharacterImportData(BaseModel):
    name: str
    hero_name: Optional[str] = None
    quirk: Optional[str] = None
    personality: Optional[str] = None
    background: Optional[str] = None
    speech_patterns: Optional[str] = None


class WikiImportResponse(BaseModel):
    success: bool
    message: str
    characters_imported: int
    characters: List[Dict[str, Any]]


@router.post("/import")
async def import_from_wiki(
    request: WikiImportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Import characters from a wiki URL. Only admins can import characters."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Only admins can import characters")
    
    try:
        # Fetch the wiki page with browser-like headers
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
        
        async with httpx.AsyncClient(follow_redirects=True) as client:
            response = await client.get(request.url, headers=headers, timeout=30.0)
            response.raise_for_status()
        
        html_content = response.text
        
        # Parse character data from HTML
        characters = parse_wiki_content(html_content, request.css_selector)
        
        # Import characters to database
        imported_count = 0
        for char_data in characters:
            # Check if character already exists (case-insensitive)
            result = await db.execute(
                select(Character).where(
                    Character.name.ilike(char_data['name'])
                )
            )
            existing = result.scalar_one_or_none()
            
            if not existing:
                character = Character(
                    name=char_data['name'],
                    hero_name=char_data.get('hero_name'),
                    quirk=char_data.get('quirk'),
                    personality=char_data.get('personality'),
                    background=char_data.get('background'),
                    speech_patterns=char_data.get('speech_patterns'),
                    current_state={"location": "Unknown", "mood": "neutral"},
                    is_active=True
                )
                db.add(character)
                imported_count += 1
        
        await db.commit()
        
        return WikiImportResponse(
            success=True,
            message=f"Successfully imported {imported_count} characters",
            characters_imported=imported_count,
            characters=characters
        )
        
    except httpx.HTTPError as e:
        raise HTTPException(status_code=400, detail=f"Failed to fetch wiki: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Import failed: {str(e)}")


def parse_wiki_content(html: str, css_selector: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Parse character data from wiki HTML content using BeautifulSoup.
    """
    characters = []
    
    try:
        soup = BeautifulSoup(html, 'html.parser')
        
        # Try to find character links in the wiki
        # Fandom wikis typically have character lists in tables or lists
        character_links = []
        
        # Look for links to character pages
        if css_selector:
            # Use custom CSS selector if provided
            elements = soup.select(css_selector)
            for element in elements:
                links = element.find_all('a', href=True)
                character_links.extend(links)
        else:
            # Default: look for links in the main content area
            # Fandom wikis often have character lists in tables or category pages
            content = soup.find('div', class_='mw-parser-output') or soup.find('div', id='mw-content-text')
            if content:
                # Look for links to character pages (usually in /wiki/CharacterName format)
                links = content.find_all('a', href=re.compile(r'/wiki/[A-Z][a-zA-Z_]+'))
                character_links = links
        
        # Extract character names from links
        seen_names = set()
        for link in character_links:
            name = link.get_text(strip=True)
            
            # Filter out non-character links
            if (name and 
                len(name) > 2 and 
                name not in seen_names and
                not name.startswith('Category:') and
                not name.startswith('List of') and
                not name.startswith('Template:') and
                'edit' not in name.lower() and
                'source' not in name.lower()):
                
                seen_names.add(name)
                characters.append({
                    'name': name,
                    'hero_name': None,
                    'quirk': None,
                    'personality': None,
                    'background': None,
                    'speech_patterns': None
                })
                
                # Limit to 100 characters for now
                if len(characters) >= 100:
                    break
        
    except Exception as e:
        print(f"Error parsing wiki content: {e}")
        # Fallback to simple regex parsing
        name_pattern = r'<a[^>]*href="[^"]*"[^>]*>([^<]+)</a>'
        names = re.findall(name_pattern, html)
        
        for name in names[:100]:
            name = name.strip()
            if name and len(name) > 2 and name not in [c['name'] for c in characters]:
                characters.append({
                    'name': name,
                    'hero_name': None,
                    'quirk': None,
                    'personality': None,
                    'background': None,
                    'speech_patterns': None
                })
    
    return characters


@router.post("/import/fandom")
async def import_from_fandom(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Import characters from the MHA Fandom Wiki. Only admins can import characters."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Only admins can import characters")
    
    from app.services.character_database import MHA_CHARACTERS
    
    try:
        imported_count = 0
        
        for char_data in MHA_CHARACTERS:
            # Check if character already exists
            result = await db.execute(
                select(Character).where(Character.name == char_data['name'])
            )
            existing = result.scalar_one_or_none()
            
            if not existing:
                character = Character(
                    name=char_data['name'],
                    hero_name=char_data.get('hero_name'),
                    quirk=char_data.get('quirk'),
                    personality=char_data.get('personality'),
                    background=char_data.get('background'),
                    speech_patterns=char_data.get('speech_patterns'),
                    current_state={"location": "U.A. High", "mood": "neutral"},
                    is_active=True
                )
                db.add(character)
                imported_count += 1
        
        await db.commit()
        
        return {
            "success": True,
            "message": f"Successfully imported {imported_count} characters",
            "characters_imported": imported_count,
            "characters": MHA_CHARACTERS
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Import failed: {str(e)}")


@router.post("/import/json")
async def import_from_json(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
):
    """Import characters from a JSON file."""
    try:
        # Read and parse the JSON file
        content = await file.read()
        characters_data = json.loads(content)
        
        if not isinstance(characters_data, list):
            raise HTTPException(status_code=400, detail="JSON must be an array of character objects")
        
        imported_count = 0
        skipped_count = 0
        
        for char_data in characters_data:
            if 'name' not in char_data:
                skipped_count += 1
                continue
            
            # Check if character already exists (case-insensitive)
            result = await db.execute(
                select(Character).where(
                    Character.name.ilike(char_data['name'])
                )
            )
            existing = result.scalar_one_or_none()
            
            if not existing:
                character = Character(
                    name=char_data['name'],
                    hero_name=char_data.get('hero_name'),
                    quirk=char_data.get('quirk'),
                    personality=char_data.get('personality'),
                    background=char_data.get('background'),
                    speech_patterns=char_data.get('speech_patterns'),
                    current_state={"location": "Unknown", "mood": "neutral"},
                    is_active=True
                )
                db.add(character)
                imported_count += 1
            else:
                skipped_count += 1
        
        await db.commit()
        
        return {
            "success": True,
            "message": f"Successfully imported {imported_count} characters, skipped {skipped_count} duplicates",
            "characters_imported": imported_count,
            "characters_skipped": skipped_count
        }
        
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON format: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Import failed: {str(e)}")
