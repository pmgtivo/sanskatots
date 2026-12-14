import sys

from label_studio.console import make_safe

from .cli import main

make_safe()
sys.exit(main())
