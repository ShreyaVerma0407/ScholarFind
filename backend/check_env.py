"""Stage 1: verify that Python, libraries and project paths are set up correctly."""

import sys


def main() -> None:
    print(f"Python version : {sys.version.split()[0]}")
    print("-" * 40)

    libraries = ["fastapi", "uvicorn", "requests", "nltk", "sklearn", "numpy", "sqlite3"]
    all_ok = True
    for name in libraries:
        try:
            module = __import__(name)
            version = getattr(module, "__version__", None) or getattr(
                module, "sqlite_version", "built-in"
            )
            print(f"[OK]   {name:<10} {version}")
        except ImportError as exc:
            all_ok = False
            print(f"[FAIL] {name:<10} {exc}")

    print("-" * 40)
    try:
        from app import config

        print(f"[OK]   config loaded, DB path = {config.DB_PATH}")
    except Exception as exc:  # noqa: BLE001
        all_ok = False
        print(f"[FAIL] could not import app.config: {exc}")

    print()
    print("Environment is READY." if all_ok else "Environment has problems. Fix the [FAIL] lines.")


if __name__ == "__main__":
    main()