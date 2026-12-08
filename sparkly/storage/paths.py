import os
from pathlib import Path

DATA = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'SparkButton'
