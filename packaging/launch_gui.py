import multiprocessing

if __name__ == "__main__":
    # The GUI runs the analysis in a child process: in a frozen app the child
    # re-runs this executable, and freeze_support() hands it over to the worker.
    multiprocessing.freeze_support()

    from uctscaffold.gui import main

    main()
