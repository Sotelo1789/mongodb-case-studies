"""
Certificate of Authorship:
I have not discussed the Python language code in my program with anyone
other than my instructor or the teaching assistants assigned to this course.
I have not used Python language code obtained from another student,
or any other unauthorized source, either modified or unmodified.
If any Python language code or documentation used in my program
was obtained from another source, such as a textbook or course notes,
that has been clearly noted with a proper citation in the comments of my program.

GenAI Usage Declaration:
I used generative AI tools in completing this work, and I disclose my use below.
  Tool(s) used:       OpenAI Codex
  When / where used:  Midterm - Food Delivery and Mobile Game
  How used:           Assistance with drafting MongoDB models, PyMongo
                      code and design papers; debugging, checking
                      execution results and preparing the PDFs.
I verified all AI-assisted output and I take full ownership of the submitted work.

References: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/

Run the entire VM-backed demonstration and capture its real output.
"""

import os
import subprocess
import sys
from pathlib import Path

from common import parser


def main():
    options = parser("Run the complete Food Delivery demonstration on the replica set")
    options.add_argument("--reset", action="store_true", help="Reset only the dedicated case's mock collections")
    args = options.parse_args()
    root = Path(__file__).resolve().parent
    folder = root / "evidence"
    folder.mkdir(exist_ok=True)
    environment = dict(os.environ, MONGODB_URI=args.uri)
    steps = [
        ("seed_data.py", "01-seed.txt", ["--reset"] if args.reset else []),
        ("migrate_data.py", "02-migration.txt", []),
        ("queries.py", "03-queries.txt", []),
        ("verify_receipts.py", "04-receipt-check.txt", []),
        ("checkout.py", "05-checkout.txt", []),
    ]
    for script, filename, extra in steps:
        # Capture into memory first so a failed seed does not overwrite the last
        # successful evidence file with an empty or partial replacement.
        result = subprocess.run([sys.executable, str(root / script), *extra],
                                env=environment, capture_output=True, text=True)
        if result.returncode:
            print(result.stdout)
            print(result.stderr, file=sys.stderr)
            raise SystemExit(result.returncode)
        (folder / filename).write_text(result.stdout)
        print(script + ": passed", flush=True)
    subprocess.run([sys.executable, str(root / "capture_state.py")], env=environment, check=True)
    print("All five stages passed. Actual output is in evidence/.")


if __name__ == "__main__":
    main()
