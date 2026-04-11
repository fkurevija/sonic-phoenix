# PHASE 3: Sorting & Organization
# Purpose: Agentic Common Sense Sort for manual-map assisted sorting.

import os
import shutil
from pathlib import Path

# Configuration
SORTED_ROOT = Path(r"t:\Music\Sorted")
AUDID_ROOT = SORTED_ROOT / "Unidentified" / "Audit_Needed"
ENGLISH_ROOT = SORTED_ROOT / "English"
HINDI_ROOT = SORTED_ROOT / "Hindi"

# Manual "Common Sense" Map for Hindi/Punjabi Artists in the Audit List
HINDI_LIST = {
    "Aasma Group", "Abhijeet", "Abhijeet Sawant & Biddu", "Aima Baig", "Akriti Kakar & Shahid Mallya", 
    "Alisha Chinai et al", "Ameen Sayani", "Amir Jamal", "Amitabh Bhattacharya & Anusha Mani", "Amrinder Gill", 
    "Anand Raj Anand et al", "Anuradha Paudwal", "Bali Brahmbhatt", "Bally Sagoo", 
    "Bally Sagoo, Bela Sulakhe, MC Chan & Vandana Prohra", "Bappi Lahiri", "Bappi Lahiri & Anuradha Paudwal", 
    "Bappi Lahiri & Nandu Bhende", "Benny Dayal et al", "Bhavatharini & Shravan", "Bohemia & Sha One", 
    "Bombay Rockers", "Chaitali, Debashish Dasgupta & Jojo", "Chinmayi Sripada & Gopi Sundar", "Chithra & KK", 
    "Chitra", "Clinton Cerejo et al", "Craig Pruess", "Daler Mehndi", "Daler Mehndi & Sudesh Bhonsle", 
    "Daler Mehndi, Ramya Behara, Sanjeev Chimmalgi & Manoj Muntashir", "Deep Bajwa", "Des Raj Lachkani", 
    "Dr Zeus, Master Rakesh, Shortie & Deepti", "Falguni Pathak", "Gurdas Maan, Anuradha Paudwal, Daler Mehndi & Bhushan Dua", 
    "Harry Anand", "Hema Sardesai & Malaysia Vasudevan", "Hemlata et al", "Ilaiyaraaja & K. J. Yesudas", 
    "Ilaiyaraaja & Suresh Wadkar", "Jatin-Lalit et al", "Jawad Ahmed, Sharib Toshi & Alia Bhatt", "Jaz Dhami", 
    "Jazzy B", "Jubin Nautiyal & Palak Muchhal", "Junoon", "K. Mohan & Yashita Sharma", "K.S. Chithra & KK", 
    "KK", "KK & Goldeyy", "KK & Hema Sardesai", "KK & Jayesh Gandhi", "KK & Salim Merchant", "KK & Shilpa Rao", 
    "KK et al", "KK, Dj A-Myth & DJ Kiran", "KK, Harris Jayaraj & Sameer", "Kaala Bhairava", 
    "Kaala Bhairava & Manoj Muntashir", "Kavita Krishnamurthy", "Kavita Subrahmanyam", "Kay Kay", "Khaled", 
    "Kshitij & Shilpa Rao", "Kshitij Tarey & Chinmayi Sripada", "Kshitij Tarey, Saim Bhat & Mithoon", 
    "M.M. Kareem & K.S. Chithra", "M.M. Keeravani", "Mamta Sharma et al", "Masala Mix", "Megha Sriram", 
    "Midival Punditz", "Mithoon", "Monty Sharma & Parthiv Gohil", "Monty Sharma & Shail Hada", "Nikhil D'Souza et al", 
    "Panjabi Hit Squad", "Panjabi MC", "Pankaj Udhas", "Pramit", "Pranay M. Rijia & KK", 
    "Priyanka Chopra & Farhan Akhtar", "Qadir", "RDB", "Raftaar & Payal Dev", "Raghubir Yadav & Bhadwai Village Mandali", 
    "Rajesh Roshan et al", "Rap Robert Bob Omulo, Salim Merchant & Shweta Pandit", "Rekha Bhardwaj", "Richa Sharma", 
    "Rishi Rich", "Roop Johrie", "Runa", "S.P. Balasubrahmanyam & Jonita Gandhi", "Sachin-Jigar et al", 
    "Sachin-Jigar, Varun Dhawan & D Soldierz", "Salim Merchant", "Salim Merchant & Salim-Sulaiman", 
    "Salim Merchant et al", "Salim-Sulaiman et al", "Sapna", "Shilpa Rao", "Shravan", "Shruti Pathak & Naresh Kamath", 
    "Shruti Pathak & Salim Merchant", "Silk Route", "Soham, Rana Mazumdar & Ashish Pandit", "Srinivas", 
    "Sukhbir, Ikka & Abhijit Vaghani", "Sukshinder Shinda", "Suresh Wadkar et al", "Tanishk Bagchi et al", 
    "Tanishk-Vayu et al", "Taz (Stereo Nation)", "Udit Narayan", "Udit Narayan & Alka Yagnik", 
    "Udit Narayan & K.S. Chithra", "Udit Narayan & Sadhana Sargam", "Udit Narayan & Shreya Ghoshal", 
    "Udit Narayan, Alka Yagnik & Sapna Awasthi", "Udit Narayan, Hariharan & Kailash Kher", 
    "Udit Narayan, Mahalaxmi & Altaf Raja", "Udit Narayan, Prashant Samaddar & Alka Yagnik", "Udesh Indula", 
    "Upendra Verma", "Usha Uthup et al", "Ustad Sultan Khan & K.S. Chithra", "Vaishali", "Vaishali Samant", 
    "Various Artists Feat", "Veronica Mehta", "Veronica Mehta & Juggy D", "Vijay Benedict", "Vinod Rathod & Alka Yagnik", 
    "Vishal & Shekhar & Benny Dayal", "Vishal & Shekhar & Shankar Mahadevan", "Vishal & Shekhar & Vishal Dadlani", 
    "Vishal & Shekhar et al", "Vishal & Shekhar, Kunal Ganjawala & Vasundhara Das", 
    "Vishal & Shekhar, Vishal Dadlani, Shalmali Kholgade, Isheeta & Badshah", "Vishal Bhardwaj & Shreya Ghoshal", 
    "Vishal Bhardwaj & Sunidhi Chauhan", "Vishal Dadlani", "Vishal Dadlani & Dominique Cerejo", 
    "Vishal Dadlani & Hamsika Iyer", "Vishal Dadlani et al", "Wajid & Amrita Kak", 
    "Wajid, Master Saleem & Shabab Sabri", "Wajid, Sunidhi Chauhan & Suzanne D'Mello", "Wes", 
    "Yo Yo Honey Singh", "Yo Yo Honey Singh & Neha Kakkar", "Yo Yo Honey Singh & Nehu Kakkar", 
    "Yo Yo Honey Singh et al", "Zaar & Dev", "Zeb & Alia Bhatt", "ishQ Bector"
}

def common_sense_sort():
    print("--- Phase 13.4: Agentic Common Sense Sort Started ---")
    
    stats = {"hindi": 0, "english": 0, "moved": 0}
    
    if not AUDID_ROOT.exists():
        print("Audit root not found.")
        return

    # Process every artist folder in Audit_Needed
    for artist_dir in AUDID_ROOT.iterdir():
        if not artist_dir.is_dir(): continue
        
        artist_name = artist_dir.name
        
        # 1. Determine Target
        is_hindi = artist_name in HINDI_LIST
        target_root = HINDI_ROOT if is_hindi else ENGLISH_ROOT
        
        target_artist_dir = target_root / artist_name
        target_artist_dir.mkdir(exist_ok=True)
        
        # 2. Iterate and Move (Flattening)
        # Walk and collect all music files
        for root, dirs, files in os.walk(artist_dir):
            for file in files:
                current_file = Path(root) / file
                if current_file.suffix.lower() not in {'.mp3', '.flac', '.m4a', '.txt'}: continue
                
                dest_path = target_artist_dir / file
                if dest_path.exists():
                    dest_path = dest_path.with_stem(f"{dest_path.stem}_dup")
                
                try:
                    shutil.move(current_file, dest_path)
                    stats["moved"] += 1
                    if is_hindi: stats["hindi"] += 1
                    else: stats["english"] += 1
                except Exception as e:
                    print(f"  [ERROR] {artist_name}/{file}: {e}")

    # 3. Final Pruning
    print("\n[CLEANUP] Pruning Audit_Needed...")
    for root, dirs, files in os.walk(AUDID_ROOT, topdown=False):
        if not os.listdir(root):
            try: os.rmdir(root)
            except: pass

    print(f"\n--- Common Sense Sort Complete ---")
    print(f"Moved to Hindi:   {stats['hindi']}")
    print(f"Moved to English: {stats['english']}")
    print(f"Total Files:      {stats['moved']}")

if __name__ == "__main__":
    common_sense_sort()
