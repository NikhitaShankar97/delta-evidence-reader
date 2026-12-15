# Reproducing the example and tests

These instructions use the source code in this repository. No third-party Python packages are required at runtime. Python 3.12 is the version used for validation.

## Run locally

Open a terminal in the repository root (the folder containing `src`, `tests`, and `examples`).

**PowerShell (Windows):**

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) "src")
python --version
python -B -m unittest discover -s tests -p "test_*.py" -v
python examples/build_fixture.py
python examples/run_example.py
```

**bash (macOS/Linux):**

```bash
export PYTHONPATH="$PWD/src"
python3 --version
python3 -B -m unittest discover -s tests -p 'test_*.py' -v
python3 examples/build_fixture.py
python3 examples/run_example.py
```

The tests should pass. The example reads 12 synthetic records using both implementations and checks they agree. Look for `"integrity_pass": true` in the final JSON output. The fixture builder replaces the `examples/fixture` folder, so keep personal data elsewhere.

An integrity pass means the stored representation was read and reconstructed consistently with the *supplied* expected records. It does not verify the business correctness of the underlying computation.

## Pinned offline environment

The release-candidate validation also used Python 3.12.16 on Linux/AMD64, a 1,536 MiB memory limit, and a container with networking disabled. The recorded image reference was:

```text
minerva-data-eng-bench-base@sha256:6f9a6ebcb57bf1c11cd2715a1050fe70e576649ce8dfa2cd38a084ad72f11a9a
```

If you already have access to that exact image locally, the command below reruns the tests. Replace `<package>` with the absolute path to this repository. On Windows, use the Docker-compatible absolute path for your setup.

```bash
docker run --rm --network none --memory 1536m \
  -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/work/src \
  -v "<package>:/work" -w /work --entrypoint python \
  minerva-data-eng-bench-base@sha256:6f9a6ebcb57bf1c11cd2715a1050fe70e576649ce8dfa2cd38a084ad72f11a9a \
  -B -m unittest discover -s tests -p 'test_*.py' -v
```

That image is an external validation environment; it is not bundled with this project and may not be publicly pullable. If you cannot obtain it, use the local Python instructions above. Do not substitute an unrelated image and describe the result as the same pinned reproduction.

The example and tests make no model API calls and do not require a database or online service.
