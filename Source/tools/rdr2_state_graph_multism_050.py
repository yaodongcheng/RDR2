#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""050 source-driven multism entrypoint; build/check via the shared source ledger."""
import sys
from rdr2_state_graph_build import main
if __name__ == '__main__':
    sys.exit(main('050'))
