# Reproduction instructions

## Local Python

The package uses the Python standard library only. From the package root:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) "src")
python --version
python -B -m unittest discover -s tests -p "test_*.py" -v
python examples\build_fixture.py
python examples\run_example.py
```

On a POSIX shell, use `PYTHONPATH=src` before the Python commands. The example
fixture is synthetic, deterministic, and disposable.

## Pinned offline validation boundary

The release audit used Linux/AMD64, Python 3.12.16, 1,536 MiB memory, and no
network access in this pinned image:

```text
minerva-data-eng-bench-base@sha256:6f9a6ebcb57bf1c11cd2715a1050fe70e576649ce8dfa2cd38a084ad72f11a9a
```

Run the tests from a checkout of this package, replacing `<package>` with its
absolute path:

```text
docker run --rm --network none --memory 1536m \
  -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/work/src \
  -v <package>:/work -w /work --entrypoint python \
  minerva-data-eng-bench-base@sha256:6f9a6ebcb57bf1c11cd2715a1050fe70e576649ce8dfa2cd38a084ad72f11a9a \
  -B -m unittest discover -s tests -p "test_*.py" -v
```

No model API, account, external database, or network service is required. The
container is a validation environment, not a package dependency.
