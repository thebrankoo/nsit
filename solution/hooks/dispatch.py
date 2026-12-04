"""Hook dispatcher: reads the hook payload on stdin, prints hook output JSON or nothing, always exits 0."""
import os
import sys

sys.dont_write_bytecode = True


def _run():
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "lib"))
        from nsit.hooks import main
        main(sys.stdin, sys.stdout)
    except BaseException:  # fail silent: a broken plugin must never break the session
        pass
    sys.exit(0)


_run()
