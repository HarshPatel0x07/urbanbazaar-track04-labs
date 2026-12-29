# ub-loader

Load and check a partner order feed (one JSON order per line): validate each line, set the bad ones aside with a reason, and reconcile
valid plus rejected to the lines read. Built for Track 03, Module 08.

```
pip install .                              # from this folder, or install the wheel
ub-loader feed.jsonl --config config/ub_loader.toml
```

The summary's `rejected_reasons` counts why lines were rejected, such as `{"json_invalid": 1}`.
Exit code 0: within the limit of bad records. 2: over the limit. 1: an error such as an unreadable file, a bad setting or a mistyped option.
Settings come from, in order of priority: command-line options, environment variables `UB_LOADER_*`, the config file, the defaults.
The API token, if any, is read only from the environment (`UB_LOADER_API_TOKEN`) and never printed or logged. A config file that sets `api_token` is refused.
Exact versions for development are in `uv.lock` (`uv sync --locked`); the lock only uses releases uploaded on or before 5 Nov 2026.
