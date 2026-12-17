"""One command: regenerate the sample data, run the SQL, print the comparisons and refresh outputs.

    python -m retention_lab            # data + results + playground fixture
    python -m retention_lab --charts   # also rebuild assets/ (needs matplotlib)
"""
import sys

from . import generate, results

generate.write()
results.main()
if "--charts" in sys.argv:
    from . import charts
    charts.main()
