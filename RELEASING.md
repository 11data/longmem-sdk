# Releasing LongMem packages

LongMem ships five installable packages. They are kept at a **single shared version**
(`tests/test_sdk_versions.py` enforces this) and are currently **install-from-source** —
publishing to PyPI / npm is **deferred until a registry token exists**. This file is the
checklist for when that day comes.

| Package | Path | Registry | Name |
|---|---|---|---|
| Python SDK | `sdk/python` | PyPI | `longmem` |
| JS/TS SDK | `sdk/js` | npm | `longmem` |
| LangChain adapter | `sdk/langchain` | PyPI | `longmem-langchain` |
| Vercel AI adapter | `sdk/vercel-ai` | npm | `@longmem/vercel-ai` |
| dlt destination | `connectors/dlt-longmem` | PyPI | `dlt-longmem` |

Current version: **0.2.0** (MIT).

## Bump the version (all packages together)

Update the version string in every spot, then run the check:

- `sdk/python/pyproject.toml` + `sdk/python/longmem/__init__.py` (`__version__`)
- `sdk/langchain/pyproject.toml` + `sdk/langchain/longmem_langchain/__init__.py`
- `connectors/dlt-longmem/pyproject.toml` (+ `dlt_longmem/__init__.py` if present)
- `sdk/js/package.json` + `sdk/js/src/index.ts` (`export const VERSION`)
- `sdk/vercel-ai/package.json` + `sdk/vercel-ai/src/index.ts` (`VERSION`)

```bash
pytest -q tests/test_sdk_versions.py   # must pass — all versions equal
```

Add a dated entry to the docs changelog (`landing/docs/_build.py`) and rebuild.

## Publish (once a token exists — NOT yet)

**Python (PyPI)** — for each of `sdk/python`, `sdk/langchain`, `connectors/dlt-longmem`:

```bash
cd <pkg> && python -m build && twine upload dist/*    # needs TWINE_* / PyPI token
```

**npm** — for each of `sdk/js`, `sdk/vercel-ai`:

```bash
cd <pkg> && npm run build && npm publish --access public   # @longmem scope needs --access public; needs npm token
```

## Until then — install from source

```bash
pip install -e sdk/python
pip install "git+https://github.com/11data/longmem-sdk#subdirectory=connectors/dlt-longmem"
npm i github:11data/longmem-sdk#path:sdk/js   # or build locally
```

## Pre-publish checklist

- [ ] `pytest -q` green (incl `tests/test_sdk_versions.py`), `ruff check app tests evals` clean
- [ ] JS builds: `cd sdk/js && npm run build`; `cd sdk/vercel-ai && npm run build`
- [ ] Each package has a `README.md` + `LICENSE`
- [ ] Versions equal across all five; changelog updated
- [ ] Tag the release: `git tag vX.Y.Z && git push --tags`
