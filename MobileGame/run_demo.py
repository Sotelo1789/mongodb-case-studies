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

Source: supplied CSCI 112 case requirements.
"""

import os
import subprocess
import sys
from pathlib import Path

from common import parser


def main():
    options = parser("Run and capture the Mobile Game demonstration")
    options.add_argument("--reset", action="store_true", help="Reset only this case's nine mock collections")
    args = options.parse_args()
    root = Path(__file__).resolve().parent
    folder = root / "evidence"
    folder.mkdir(exist_ok=True)
    env = dict(os.environ, MONGODB_URI=args.uri)
    stages = [("seed_data.py", "01-seed.txt", ["--reset"] if args.reset else []),
              ("migrate_data.py", "02-migration.txt", []), ("queries.py", "03-queries.txt", [])]
    for script, name, extra in stages:
        result = subprocess.run([sys.executable, str(root / script), *extra], env=env, capture_output=True, text=True)
        if result.returncode:
            print(result.stdout)
            print(result.stderr, file=sys.stderr)
            raise SystemExit(result.returncode)
        (folder / name).write_text(result.stdout)
        print(script + ": passed", flush=True)
    subprocess.run([sys.executable, str(root / "capture_state.py")], env=env, check=True)
    print("All three stages passed. Actual VM-backed output is in evidence/.")


if __name__ == "__main__":
    main()
