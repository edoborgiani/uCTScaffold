import multiprocessing
import sys

if __name__ == "__main__":
    # The GUI runs the analysis in a child process: in a frozen app the child
    # re-runs this executable, and freeze_support() hands it over to the worker.
    multiprocessing.freeze_support()

    from uctscaffold.render_check import FLAG, render_test

    if FLAG in sys.argv[1:]:  # the app re-runs itself to test 3D rendering
        render_test()
        sys.exit(0)

    from uctscaffold.gui import main

    main()
