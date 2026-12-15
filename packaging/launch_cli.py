import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()

    from uctscaffold.render_check import FLAG, render_test

    if FLAG in sys.argv[1:]:  # the app re-runs itself to test 3D rendering
        render_test()
        sys.exit(0)

    from uctscaffold.cli import main

    sys.exit(main())
