#!/usr/bin/env python3
"""Convert characters.json to batch import format"""
import json

# Read the source file
with open('characters.json', 'r') as f:
    data = json.load(f)

# Flatten all characters into a single array
characters = []

for category, chars in data.items():
    for char in chars:
        # Map fields to our schema
        character = {
            "name": char.get("name"),
            "hero_name": char.get("hero_name"),
            "quirk": char.get("quirk"),
            "personality": char.get("personality"),
            "background": char.get("background"),
            "speech_patterns": char.get("speech_patterns")
        }
        
        # Remove None values
        character = {k: v for k, v in character.items() if v is not None}
        
        characters.append(character)

# Write to import format
with open('characters_import.json', 'w') as f:
    json.dump(characters, f, indent=2)

print(f"Converted {len(characters)} characters to characters_import.json")
