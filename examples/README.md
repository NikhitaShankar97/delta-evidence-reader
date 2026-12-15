# Minimal example

Run `python examples/build_fixture.py` once, then run
`python examples/run_example.py`. The fixture contains 12 deterministic
certificate prefixes generated from the frozen Phase 2 evidence contract. The
example compares the selected bounded LRU reader with the uncached reference;
it is not a benchmark or a claim of universal performance.
