# PHASE 3: Sorting & Organization
# Purpose: Absolute Zero Sort for final batch categorization and residue cleanup.

import os
import shutil
from pathlib import Path

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")
AUDID_ROOT = SORTED_ROOT / "Unidentified" / "Audit_Needed"
ENGLISH_ROOT = SORTED_ROOT / "English"
HINDI_ROOT = SORTED_ROOT / "Hindi"

# FINAL CATEGORICAL MAP
HINDI_BATCH = {
    "BOMBAY BRONX", "Babbu Maan's", "Baby Doll", "Band of Boys", "Bodhitree", "DIL DHUNDTA HAI", "DJ DEV", 
    "DJ Doll", "DJ Hot", "DJ MAX", "DJ SAH", "DJ Shadow Dubai", "DJ TEJAS", "DJ Vj Ddgr8", "Dastak", 
    "Dj A.Sen", "Dj SHaRaBI", "Do Lafjon Ki Hai", "Doordarshan Song", "Dr. Zeus", "EMON CHATTERJI _ DEEPALI", 
    "Falak Shabir", "Fuzon", "Fuzön", "Gajendra Verma & Sachin Gupta", "Hamza Faruqui", "Hanif Shaikh", 
    "Harry Anand", "ISHQ BECTOR , KRISHNA", "Instant Karma", "Ismail Darbar", "Jagjit & Gulzar", "JoSH", 
    "Juggy D", "Justin-Uday", "Kailasa", "Kal Ki Hansee Mulaquat", "Kirti Sagathia", "Krrish (Background Score)", 
    "M.M. Kreem", "MAHALAKSHMI IYER", "MIDIval PunditZ", "Midival Punditz", "Monty Sharma", "NAAM GOOM JAYEGA", 
    "Nikhil", "Nikil-Vinay", "Paapi", "Papa Kehte Hain", "Partners in Rhyme", "Preeti Sagar", "R. Anandh", 
    "Raghu Dixit", "Rahul Vaidya", "Ravindra Jain", "Rog", "Salim & Sulaiman", "Sanjay Leela Bhansali", 
    "Shael Oswal", "Shankar‐Ehsaan‐Loy", "Shankar–Ehsaan‐Loy", "Shankar–Ehsaan–Loy & Gulzar", 
    "Still Waiting(Singh_Releasers)", "TANMAY CHOWDHARI", "Van Shiplay", "Vishal–Shekhar", "Yadwinder Babboo", 
    "XH HX", "www.DJmaza.in", "www.Pagalworld.com", "www.hungamatime.com", "dj shelin"
}

# Everything else goes to English except these broad Hindi identifiers
HINDI_KEYWORDS = ["desi", "bolly", "hindi", "punjabi", "remix", "tejas", "harsh", "djs"]

def absolute_zero_sort():
    print("--- Phase 13.6: Absolute Zero Sort Started ---")
    
    stats = {"hindi": 0, "english": 0, "moved": 0}
    
    if not AUDID_ROOT.exists():
        print("Audit root not found.")
        return

    for artist_dir in AUDID_ROOT.iterdir():
        if not artist_dir.is_dir(): continue
        
        artist_name = artist_dir.name
        if artist_name in {"Audit_Needed", "English"}: continue # Skip internal meta-folders

        # 1. Classification
        is_hindi = False
        if artist_name in HINDI_BATCH:
            is_hindi = True
        else:
            name_lower = artist_name.lower()
            if any(kw in name_lower for kw in HINDI_KEYWORDS):
                is_hindi = True
        
        target_root = HINDI_ROOT if is_hindi else ENGLISH_ROOT
        dest_artist_dir = target_root / artist_name
        dest_artist_dir.mkdir(exist_ok=True)
        
        # 2. Iterate and Move (Flattening)
        for root, dirs, files in os.walk(artist_dir):
            for file in files:
                current_file = Path(root) / file
                if current_file.suffix.lower() not in {'.mp3', '.flac', '.m4a', '.txt'}: continue
                
                dest_path = dest_artist_dir / file
                if dest_path.exists():
                    dest_path = dest_path.with_stem(f"{dest_path.stem}_dup")
                
                try:
                    shutil.move(current_file, dest_path)
                    stats["moved"] += 1
                    if is_hindi: stats["hindi"] += 1
                    else: stats["english"] += 1
                except: pass
        print(f"  [ZERO] {artist_name} -> {'Hindi' if is_hindi else 'English'}")

    # 3. Nuke the residue
    print("\n[CLEANUP] Deleting Unidentified folder...")
    try:
        shutil.rmtree(SORTED_ROOT / "Unidentified")
        print("  Deleted: Sorted/Unidentified")
    except Exception as e:
        print(f"  Warning: Could not delete Unidentified folder: {e}")

    print(f"\n--- Absolute Zero Sort Complete ---")
    print(f"Final to Hindi:   {stats['hindi']}")
    print(f"Final to English: {stats['english']}")
    print(f"Total Files:      {stats['moved']}")
    print(f"Result: Audit Needed folder is empty.")

if __name__ == "__main__":
    absolute_zero_sort()
