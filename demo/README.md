# Concordyn demo

A small Streamlit app that shows what Concordyn does, using only the reference packs that ship
inside the package and agent runs recorded once.

- **Calls no model and no outside service.** There is no API key anywhere in the app.
- **Takes no uploads and saves nothing.** All data is synthetic or was recorded on synthetic patients.
- **Runs on the released package.** `requirements.txt` here installs Concordyn from PyPI.

Pages: Start here, Score a run, Were the planted faults found?, Check one agent run, Real agent runs.

## Run it on your computer

```
pip install "concordyn[plots]" "streamlit>=1.50,<2"
streamlit run demo/app.py
```

## Tests

`tests/test_demo.py` checks every number the pages compute, then opens every page, pack, run and
filter with network connections blocked. The page tests need Streamlit and are skipped without it;
CI runs them in the "demo" job.

## Hosting

Streamlit Community Cloud: repository `certivyn/concordyn`, branch `main`, main file
`demo/app.py`. It reads `demo/requirements.txt` and the theme in `.streamlit/config.toml`.
No secrets are needed.
