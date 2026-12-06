# Setup Instructions — Problem A (The Reconciler)

## Requirements

- **Python 3** (`python3`, version 3.8+ — standard library only, no third-party packages required).
- No internet access required.
- Single CPU core execution (single-threaded Python).

## Install Steps (Clean Linux Environment)

No `pip install` or external dependencies are needed. On a minimal Linux machine where `python3` is not yet installed:

```bash
sudo apt-get update && sudo apt-get install -y python3
```

Make `run.sh` executable if permissions were stripped when unpacking:

```bash
chmod +x run.sh
```

## Running

```bash
./run.sh register_a.csv register_b.csv matches.csv
```

Verify output format:

```bash
python3 check_format.py matches.csv
```
