#!/usr/bin/env python3
"""
run_ats_boards.py — Point d'entrée pour le sourcing & auto-apply direct Greenhouse + Lever (sans login).
"""

import sys
import argparse
from pathlib import Path

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from app.linkedin_automation.ats_board_sourcing import run_ats_boards_cycle


def main():
    parser = argparse.ArgumentParser(description="Sourcing & Auto-Apply Greenhouse + Lever (Startups IA Europe)")
    parser.add_argument("--max-apps", type=int, default=15, help="Nombre max de candidatures par cycle")
    parser.add_argument("--headless", action="store_true", help="Mode silencieux sans fenêtre")
    parser.add_argument("--dry-run", action="store_true", help="Simulation sans envoi réel")
    parser.add_argument("--prepare-only", action="store_true", help="Mode préparation uniquement (0 envoi auto)")
    parser.add_argument("--allow-france", dest="exclude_france", action="store_false", default=True)
    args = parser.parse_args()

    run_ats_boards_cycle(
        max_applications=args.max_apps,
        headless=args.headless,
        dry_run=args.dry_run,
        exclude_france=args.exclude_france,
        prepare_only=args.prepare_only,
    )


if __name__ == "__main__":
    main()
