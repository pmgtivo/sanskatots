import sys

from .cli import main
from .console import make_safe

make_safe()
sys.exit(main())
