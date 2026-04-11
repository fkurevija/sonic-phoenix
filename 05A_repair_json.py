"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 5: Cleaning
Script Name : repair_json.py
Status      : HISTORICAL EVOLUTION
Description : Script to fix trailing commas and corruptions in the 2MB data stores.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

import json
import os
from pathlib import Path

RESULTS_FILE = Path(r"t:\Music\sonic-phoenix\shazam_hash_results.json")

def repair_json():
    print(f"Attempting to repair {RESULTS_FILE}...")
    
    if not RESULTS_FILE.exists():
        print("File does not exist.")
        return

    # 1. Read the file content
    with open(RESULTS_FILE, 'r', encoding='utf-8') as f:
        content = f.read()

    # 2. Try to find the last valid closure
    print("Searching for last valid JSON block...")
    
    # We look for the last '},' or '}' and try to close the main object
    # If it's a dictionary, it should end with '}'
    
    # Simple strategy: keep removing characters from the end until it's valid JSON
    # (Starting from the end of the content)
    
    test_content = content.strip()
    
    # If it already ends with a closing brace, it might still have a trailing comma inside a block
    # or be truncated.
    
    # We'll try to find the last occurrence of '    },' which is how our script indents
    last_block_end = test_content.rfind('    },')
    if last_block_end != -1:
        # Cut it there and add closing brace
        fixed = test_content[:last_block_end + 6] # Up to '    },'
        fixed = fixed.rstrip(',') + "\n}"
        
        try:
            json.loads(fixed)
            with open(RESULTS_FILE, 'w', encoding='utf-8') as f:
                f.write(fixed)
            print("Successfully repaired by truncating to last full block!")
            return
        except:
            pass

    # Fallback: Aggressive truncation character by character (slow but certain for small corruptions)
    print("Fallback: Attempting character-by-character repair...")
    for i in range(len(test_content), len(test_content) - 1000, -1):
        candidate = test_content[:i].strip()
        if not candidate.endswith('}'):
            candidate += "\n}"
        
        try:
            json.loads(candidate)
            with open(RESULTS_FILE, 'w', encoding='utf-8') as f:
                f.write(candidate)
            print("Successfully repaired by aggressive truncation!")
            return
        except:
            continue

    print("Could not repair JSON automatically. Manual intervention may be needed.")

if __name__ == "__main__":
    repair_json()
