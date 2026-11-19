"""Launch the Miami Real Estate Advisor UI (Dark Soft UI Evolution + Thinking Orbs).

    python run_ui.py [--port 8501]
"""
import sys
from ui.server import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
