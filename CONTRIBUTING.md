# Contributing

## Reporting Bugs

Use the "Failed Run" issue template. Include:

- Run URL
- Error message from logs
- Stage that failed

## Suggesting Features

Open a regular issue with:

- Use case
- Proposed solution
- Alternatives considered

## Development Setup

```bash
git clone https://github.com/o4727527-hash/Video-.git
cd Video-
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-factory.txt
cp .env.example .env
# Fill in .env with your keys
```

## Code Style

- Black formatter (line length 88)
- isort import ordering: stdlib → third-party → local, separated by blank lines
- Type hints required on every function signature
- Google-style docstrings for all public functions
- Module-level docstring at the top of every Python file
- Double quotes for strings
- No `# TODO`, no dead/commented-out code, no silent `except: pass`
- All credentials read from environment variables; never hardcode secrets
- All external calls wrapped in `try/except` with `logger.exception(...)`; retries capped at 3 with exponential backoff

## Pull Requests

1. Fork the repo
2. Create a feature branch
3. Make your changes
4. Run tests: `pytest -q`
5. Run the dry-run pipeline: `DRY_RUN=true python scripts/main_long.py`
6. Submit PR with a short description and screenshots/logs when relevant
