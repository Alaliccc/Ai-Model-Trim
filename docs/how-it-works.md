# How it works

| Step | What happens | After Stop |
|---|---|---|
| 1. Find what this job uses | The model reads about 65,000 tokens of typical text. `llama-imatrix` records how strongly each expert works. | Carries on from the last saved part (32 parts) |
| 2. Cut | In every layer, the hardest-working experts are copied byte for byte into a new file. The router is cut to match. | Carries on from the last saved piece |
| 3. Compress | `llama-quantize` stores the rest with fewer bits, guided by the map. | Starts this step again |
| 4. Check | File size, number of experts, and no 2-bit parts. | Takes seconds |
| 5. Test | 17 general questions and 7 to 10 for the job, checked by fixed rules. Then three open questions without a score, for you to read. | Carries on with the next question |

Every layer keeps the same number of experts, because GGUF stores one number for the whole model.

## How the size is reached
The app compares recipes from about 3 bit to 8 bit. For each one it works out how many experts fit, and picks the mix with the lowest expected loss. When everything fits, it uses more bits. "Keep more detail" allows only 4 bit or more, with fewer experts.

The quality risk is a rule of thumb from tests on two large models. In one of them, keeping half of the experts at 3 bit scored the same as at 4 bit, and 2 bit broke the model.

## The verdict
| Verdict | Meaning |
|---|---|
| Good to use | At least 80% right, or at least 95% of the original's score with 60% right. No mistakes in the chat and tool tests. |
| Use with care | At least 60% right, or good but with chat or tool mistakes |
| Don't use this one | Under 60% right, stuck more than twice, or tool mistakes in the Using tools job |

It is a small exam. Try your own questions too.

## Your own example text
The best map comes from your own work. Save at least 300 KB of typical text as `data/focus/my-general.txt` for Everyday use (or `my-brain.txt` for Planning, `my-coder.txt` for Coding, `my-researcher.txt` for Research, `my-installer.txt` for Computer help, `my-hand.txt` for Using tools). It is used instead of the public texts and never leaves your computer.

## Heat guard
At 90 °C the work rests, and at 78 °C it carries on. Linux reports the temperature by itself. On Windows, let a monitoring tool write the CPU temperature to a file at least once a minute, and add its path to `data/settings.json`:

```json
{"temp_file": "C:\\path\\to\\cpu-temp.txt"}
```

The last line must be the number, or a CSV line with the number in the second column.

## Folders
| Folder | Content | Safe to delete? |
|---|---|---|
| `Finished models` | Your new models | Only if you don't need them |
| `data/maps` | Job maps | Yes, but the next run of the same job is slow again |
| `projects` | Notes, logs and answers | Use Remove in the app |
| `work` | Temporary files | Use Remove in the app |
| `engine`, `.venv` | Tools and Python parts | Yes. The next start downloads them again |
