"""Install a persistent Sound terrain and imagery pack."""
from pathlib import Path
import sys

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'graphics'),str(pocket/'shell')]
from pnw.terrain_pack import main

if __name__=='__main__':
    main()
