# Contributing

Bug reports and ideas are welcome. Please open an issue first for bigger changes.

**A good bug report has:** your system, the model's name and size, what you clicked, and what happened. Attach `data/selfcheck.txt` if the first start failed. Logs are in `projects/<name>/`. They can contain folder names, so check them before you share.

**Before a pull request:** run the tests. They need no model and take a few seconds.

```
pip install -r requirements.txt
python -m unittest discover tests
```

**Rules for the code**
- Never write to the original model.
- Never produce 2-bit parts.
- Every long step must survive being stopped at any moment.
- Explain problems to the user in plain words.
- Don't invent results. Estimates are called estimates.

**License of your contribution:** by sending a pull request you confirm that it is your own work, and you share it under this project's license, the Apache License 2.0. You keep your copyright.

## Make the Windows ZIP

On Linux with mingw-w64 installed: `python release/build_windows.py`, and `--cpu` for the small version. The result is in `build/`.
