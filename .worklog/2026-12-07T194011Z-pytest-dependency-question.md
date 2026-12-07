**Their words:**

can we add pytest as dependecy to install when tests are being ran

**What I did:**

- I checked how the tests are meant to run. `tests/ACCEPTANCE.md` says `cd tests && python3 -m unittest discover -s . -p 'test_*.py'`, and the design doc says the project is "Python 3 stdlib only". The suite is plain `unittest` and doesn't need pytest. The "No module named pytest" error in my last reply came from me trying pytest first.
- I explained this and suggested a `./test` script that runs the suite with nothing to install. I'm waiting on their choice. I didn't change anything.

**Files changed:** none, apart from this entry.

**Where it stands:** Waiting for them to choose between a stdlib `./test` script and adding pytest anyway.
