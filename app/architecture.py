"""Entrypoint for the architecture and design patterns app: streamlit run app/architecture.py"""

import os
import runpy
from pathlib import Path

os.environ["COLLECTION"] = "architecture-patterns"
runpy.run_path(str(Path(__file__).with_name("main.py")), run_name="__main__")
