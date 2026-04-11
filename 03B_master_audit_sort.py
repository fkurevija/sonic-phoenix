"""
=============================================================================
GEKRO BLOG ARCHIVE HEADER
=============================================================================
Phase       : Phase 3: Hierarchical Audit
Script Name : master_audit_sort.py
Status      : HISTORICAL EVOLUTION
Description : Broad pass scanner looking for empty folders or orphaned site-branded mp3s.

Use this script as a technical reference for the engineering blog post.
=============================================================================
"""

# PHASE 3: Sorting & Organization (Internal Phase 13.5)
# Purpose: Master Agentic Sort using curated artist lists.

import os
import shutil
from pathlib import Path

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")
AUDIT_ROOT = SORTED_ROOT / "Unidentified" / "Audit_Needed"
ENGLISH_ROOT = SORTED_ROOT / "English"
HINDI_ROOT = SORTED_ROOT / "Hindi"

# MASTER LIBRARIAN LIST (Common Sense Identification)
HINDI_LIST = {
    "Aasma Group", "Abhijeet", "Abhijeet Sawant", "Aadesh Shrivastava", "Adnan Sami", "Aima Baig", 
    "Akriti Kakar", "Alisha Chinai", "Alka Yagnik", "Amaal Mallik", "Amit Trivedi", "Amir Jamal", 
    "Amrinder Gill", "Anand Raj Anand", "Anuradha Paudwal", "Anu Malik", "Arijit Singh", "A.R. Rahman", 
    "Atif Aslam", "Babul Supriyo", "Badshah", "Bali Brahmbhatt", "Bally Sagoo", "Bappi Lahiri", 
    "Benny Dayal", "Bhupinder Singh", "Bombay Rockers", "Daler Mehndi", "Diljit Dosanjh", "Guru Randhawa", 
    "Ghanshyam Vaswani", "Ghulam Ali", "Gippy Grewal", "Hardy Sandhu", "Hariharan", "Hema Sardesai", 
    "Himesh Reshammiya", "Honey Singh", "Ilaiyaraaja", "Indian Ocean", "Jagjit Singh", "Jasleen Royal", 
    "Jassi Gill", "Jassi Sidhu", "Jatin-Lalit", "Jawad Ahmed", "Jaz Dhami", "Jazzy B", "Jigar Saraiya", 
    "Jubin Nautiyal", "Junoon", "K.S. Chithra", "KK", "Kailash Kher", "Kavita Krishnamurthy", "Kishore Kumar", 
    "Kumar Sanu", "Lata Mangeshkar", "Lucky Ali", "M.M. Keeravani", "Mahendra Kapoor", "Malkauns", 
    "Mamta Sharma", "Mika Singh", "Mithoon", "Mohammed Rafi", "Mohit Chauhan", "Mukesh", "Nadeem-Shravan", 
    "Neeraj Shridhar", "Neha Kakkar", "Nusrat Fateh Ali Khan", "Pankaj Udhas", "Palak Muchhal", 
    "Panjabi Hit Squad", "Panjabi MC", "Parthiv Gohil", "Pathiv Gohil", "Pritam", "R.D. Burman", "Rabbi Shergill", 
    "Raftaar", "Rahat Fateh Ali Khan", "Rajesh Roshan", "Rani Randeep", "Rashid Ali", "RDB", "Rekha Bhardwaj", 
    "Richa Sharma", "Rishi Rich", "S.D. Burman", "S.P. Balasubrahmanyam", "Sachin-Jigar", "Sajid-Wajid", 
    "Salil Chowdhury", "Salim-Sulaiman", "Salim Merchant", "Sandeep Chowta", "Sandesh Shandilya", "Shandilya", 
    "Shamil Tandon", "Shamir Tandon", "Shaan", "Shankar-Ehsaan-Loy", "Shankar Mahadevan", "Shantanu Moitra", 
    "Sharib-Toshi", "Shilpa Rao", "Shiv-Hari", "Shreya Ghoshal", "Sidarth Suhas", "Silk Route", "Sona Mohapatra", 
    "Sonu Nigam", "Sukhbir", "Sukhwinder Singh", "Sunidhi Chauhan", "Suresh Wadkar", "Tanishk Bagchi", 
    "Udit Narayan", "Usha Uthup", "Uttam Singh", "Vaishali Samant", "Vijay Benedict", "Vinod Rathod", 
    "Vishal-Shekhar", "Vishal Bhardwaj", "Vishal Dadlani", "Wajid", "Yo Yo Honey Singh", "Zubin Garg",
    "Zubeen Garg", "Bad Meets Evil", "Bohemia", "Salaam-E-Ishq", "Xulfi", "Zindegi Mere Ghar"
}

ENGLISH_LIST = {
    "50 Cent", "AC/DC", "ARH", "AWOLNATION", "Alicia Keys", "Amy Winehouse", "Angels & Agony", 
    "Anna Kendrick", "Arctic Monkeys", "Ariana Grande", "Avicii", "Avril Lavigne", "Backstreet Boys", 
    "Badfinger", "Baha Men", "Baltimora", "Bebe Rexha", "Bell Biv DeVoe", "Benassi Bros.", "Blake Shelton", 
    "Blue", "Bob James", "Bobby Brown", "Bon Jovi", "Boyz II Men", "Britney Spears", "Bruno Mars", 
    "Bryan Adams", "Busta Rhymes", "C Breezy", "Calvin Harris", "Camila Cabello", "Carly Rae Jepsen", 
    "Carrie Underwood", "Cascada", "Cash Cash", "Charlie Puth", "Cher Lloyd", "Cheryl", "Chris Brown", 
    "Ciara", "Coldplay", "Céline Dion", "David Guetta", "Daft Punk", "Demi Lovato", "Disclosure", 
    "DJ Antoine", "DJ Aligator", "Don Omar", "Drake", "Eminem", "En Vogue", "Evanescence", "Fall Out Boy", 
    "Fergie", "Flo Rida", "Florence + the Machine", "Foo Fighters", "French Montana", "Fun", "GOW", 
    "Good Charlotte", "Gorillaz", "Green Day", "Guns N' Roses", "Halsey", "Imagine Dragons", "Inna", 
    "J Balvin", "Jason Aldean", "Jay-Z", "Jennifer Lopez", "Jeremih", "Jessie J", "John Legend", 
    "Jonas Blue", "Justin Bieber", "Justin Timberlake", "Katy Perry", "Kelly Clarkson", "Kesha", 
    "Khalid", "Lady Gaga", "Lana Del Rey", "Liam Payne", "Linkin Park", "Lorde", "Luis Fonsi", 
    "Luke Bryan", "Maroon 5", "Mary J. Blige", "Metallica", "Michael Jackson", "Miley Cyrus", 
    "Mumford & Sons", "My Chemical Romance", "Nelly", "Nelly Furtado", "Nirvana", "One Direction", 
    "OneRepublic", "Owl City", "Paramore", "Passenger", "Pink Floyd", "Pitbull", "Prince", "Queen", 
    "Red Hot Chili Peppers", "Rihanna", "Robbie Williams", "Robin Thicke", "Ronan Keating", "Sia", 
    "Simple Plan", "Skrillex", "Snoop Dogg", "Snow Patrol", "Sum 41", "System of a Down", "Taio Cruz", 
    "Taylor Swift", "The Beatles", "The Black Keys", "The Game", "The Killers", "The Lumineers", 
    "The Offspring", "The Prodigy", "The Weeknd", "Timbaland", "Tiësto", "Tove Lo", "Train", 
    "twenty one pilots", "Tyga", "U2", "Usher", "Vengaboys", "Wiz Khalifa", "will.i.am", "Zara Larsson", "Zedd"
}

def master_audit_sort():
    print("--- Phase 13.5: Master Agentic Sort Started ---")
    
    stats = {"hindi": 0, "english": 0, "moved": 0, "uncertain": 0}
    
    if not AUDIT_ROOT.exists():
        print("Audit root not found.")
        return

    # 1. Broad Identification based on Artist folder names
    for artist_dir in AUDIT_ROOT.iterdir():
        if not artist_dir.is_dir(): continue
        
        artist_name = artist_dir.name
        
        # Heuristic: Check if part of the name matches our lists
        is_hindi = False
        is_english = False
        
        name_lower = artist_name.lower()
        
        # Check Hindi List
        for h in HINDI_LIST:
            if h.lower() in name_lower:
                is_hindi = True
                break
        
        # Check English List
        if not is_hindi:
            for e in ENGLISH_LIST:
                if e.lower() in name_lower:
                    is_english = True
                    break
        
        # 2. Execute Move
        if is_hindi or is_english:
            target_root = HINDI_ROOT if is_hindi else ENGLISH_ROOT
            dest_artist_dir = target_root / artist_name
            dest_artist_dir.mkdir(exist_ok=True)
            
            # Flatten to artist root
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
            print(f"  [CLEARED] {artist_name} -> {'Hindi' if is_hindi else 'English'}")
        else:
            stats["uncertain"] += 1
            # print(f"  [UNCERTAIN] {artist_name}")

    # 3. Final Pruning
    print("\n[CLEANUP] Pruning Audit_Needed...")
    for root, dirs, files in os.walk(AUDIT_ROOT, topdown=False):
        if not os.listdir(root):
            try: os.rmdir(root)
            except: pass

    print(f"\n--- Master Sort Complete ---")
    print(f"Cleared to Hindi:   {stats['hindi']}")
    print(f"Cleared to English: {stats['english']}")
    print(f"Total Files:        {stats['moved']}")
    print(f"Remaining Uncertain Artists: {stats['uncertain']}")

if __name__ == "__main__":
    master_audit_sort()
