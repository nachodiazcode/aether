import sys


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        from .selftest import main as run_test
        run_test()
        return
    from .ui.app import main as run_app
    run_app()


if __name__ == "__main__":
    main()
