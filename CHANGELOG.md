# Changes

## 0.1.0 (first version)
- Compress GGUF models to a chosen size for everyday use, or for one of five specialist jobs
- Scan whole drives for models
- A simple first page (pick a model, pick a size, press Start) and a second page for people who want to choose more
- A starting size that should still answer well, and a slider to change it
- Small info buttons that explain every choice
- A check with 37 questions that shows which jobs a model is good at
- Start always works: a risky or impossible size asks once, then "Start anyway" uses it or the closest size that works
- Pause, stop and resume, with a waiting list
- Job maps that are used again for other sizes
- Dry run that prevents 2-bit parts
- A test with 24 to 27 questions, and an optional comparison with the original
- Opening a newer version replaces an older copy that is still running and has no work
- Three open questions in the report, side by side with the original
- All finished models stay in the list, and can be hidden
- If a graphics card mixes up a model's parts, the job map is made again on the processor
- Every finished model carries an open mark: AI Model Trim by Alaric
- Browse opens the normal Windows file window, and models in Downloads are found automatically
- Quality estimates corrected with a measured result: numbers are stored smaller first, experts are cut only when needed
- Remove is always there, and removes the finished model and its report together
- A result that isn't good now says what to do next, with a better size to try
- A ready-to-use Windows ZIP with everything inside: no Python to install
- Sizes are right for models such as gpt-oss, whose parts can't be stored in 3 bit. Parts that would grow stay as they are
- Files without a chat format inside are tested in the right format
- When a model is too big for the graphics card, part of it is used there to make the job map faster. If that fails, the processor does it
