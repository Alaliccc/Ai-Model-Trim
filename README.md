<img src="app/web/logo.png" alt="AI Model Trim logo" width="110">

# AI Model Trim

**Make big AI models smaller, on your own computer. Pick a model, pick a size, press Start.**

### [⬇ Download for Windows](../../releases/latest)

No account and nothing else to install. Extract the ZIP and open the gold icon.

> **Please read this first.** This is an early version (0.1.0), made by one person.
>
> - **A smaller model can be worse.** It can make more mistakes than the original, and it will not be smarter.
> - **Results are different for every model.** One 25.5 GB model became 9.4 GB with the same test score. The same model with some of its experts removed became bad.
> - **The test at the end is small.** Try your own questions before you trust a model. Don't rely on it alone for health, legal, money or safety questions.
> - **Keep your original model** until you are happy with the new one.
> - **Big jobs work your computer hard** and can take hours. Make sure it has good cooling and enough free disk space.
> - **Check the license of the model** before you share a compressed copy.
> - **Not tested on every computer.** So far: compression on one Windows PC with an NVIDIA card, and on Linux with small practice models. There is no warranty. Please [report problems](../../issues).

Big "mixture of experts" (MoE) models are made of thousands of small experts, and each ability uses only some of them. AI Model Trim finds the experts that matter most, keeps those, compresses what is left, and then tests the result.

![The first page: pick a model and a size, see the estimate and press Start](docs/screenshot.png)

*Example screen. The numbers are the app's estimates.*

## What it does

1. **Pick a model**: any GGUF file on your computer. **Scan a drive** finds them for you.
2. **Pick a size.** The app marks a good one for you. Models without experts only have a few possible sizes.
3. **See the estimate**: quality, speed and time.
4. **Press Start.** It keeps a bit of every ability.
5. **Get an honest answer** at the end: 24 to 27 questions with fixed rules, and a verdict of *Good to use*, *Use with care* or *Don't use this one*.

**Want more control?** Open *Choose more yourself* to keep one ability best: Planning, Coding, Research, Computer help or Using tools.

## Why use it

- **Stop and resume at any time**, even after a restart or power cut. The long steps carry on where they were.
- **Never 2-bit.** Some "3-bit" recipes quietly store a few parts in 2 bit. The app finds them first and keeps them higher.
- **Your original is only read.** It is never changed or deleted.
- **Try many sizes quickly.** The slow part, the job map, is made once and used again.
- **Private.** Everything runs on your computer. It goes online only to download public example texts, once for each job, and the tools if you start from the source code.

## Install

You need Windows 10 or 11 (or Linux), a 64-bit Intel or AMD computer, free disk space, and an AI model as a GGUF file. An NVIDIA card is optional.

### Windows: the easy way

1. **Download the ZIP** from [Releases](../../releases/latest): `AI-Model-Trim-0.1.0-Windows.zip`, about 680 MB. Most of that is NVIDIA's files for the graphics card.
2. **Extract it.** Right-click the ZIP and choose **Extract All**. Put it on a drive with plenty of free space.
3. **Open `AI Model Trim.exe`**, the gold icon. Keep all files in the folder together.

Python and the tools are already inside. Windows may warn about an unknown publisher, because the app is not signed. If you downloaded it from this page and trust it, click **More info**, then **Run anyway**. You can compare the ZIP with the `.sha256.txt` file next to it.

Is your NVIDIA card not used? Update its driver. The ZIP needs a driver with CUDA 13 (version 580 or newer).

**To remove the app**, move your finished models to another place and delete the folder.

### Windows: from the source code

1. Get Python 3.10 or newer from [python.org](https://www.python.org/downloads/). In the installer, tick **Add python.exe to PATH**.
2. On this page, click **Code**, then **Download ZIP**, and extract it.
3. Double-click `start.bat`. The first start downloads the tools (25 to 830 MB). It also has a version for older NVIDIA drivers.
4. For a desktop icon, double-click `make-desktop-icon.bat` once.

### Linux

Download and unzip it, open a terminal in the folder, and run `./start.sh`.

### Use it

Pick a model and a size, and press **Start**. The new model appears in the `Finished models` folder. Closing the window does not stop the work. To stop everything, click **Close app**.

### Update or remove

- **Update:** click **Close app**, then copy the new files over the old ones. Your projects and finished models stay.
- **Remove:** click **Close app**, move your finished models somewhere safe, and delete the folder. If you made a desktop icon, delete that too.

### If something goes wrong

| Problem | Try this |
|---|---|
| "Python 3.10 or newer is needed" (only with `start.bat`) | Install Python again and tick **Add python.exe to PATH** |
| The download stopped | Check your internet and open `start.bat` again |
| No models found | Click **Scan a drive** or **Browse**. The app only reads `.gguf` files |
| "The app is closed" | Open the app again. Your work is saved |

The tools are the official [llama.cpp](https://github.com/ggml-org/llama.cpp) programs, checked with SHA-256. Everything the app needs stays in its own folder.

## What to expect

- **It takes time.** As a rough guess, a 15 GB model takes about an hour, and an 800 GB model most of a day. You can pause it.
- **Disk space.** You need room for a temporary cut copy and the finished model. The app checks before it starts.
- **Smaller is not always faster.** Speed improves most when the whole model fits in your memory.
- **Cutting costs quality.** Keeping under half of the experts is risky. That is why there is a test at the end.

## How it knows your model

Every GGUF file carries information about itself: name, family, size, number of experts and chat format. The app reads that, so it can work with models it has never seen. There is no fixed list of models.

**Want to know what a model is good at?** Open "Choose more yourself" and press **Check what this model is good at**. The app runs the original model and asks it 37 questions: planning, coding, research, computer help and using tools. Every job then shows its own result, such as "7 of 8 right". You can stop and carry on later. The result is remembered for that file. With 7 or 8 questions per job, treat it as a hint, not a proof.

Some of what it shows is a **guess or an estimate**:

- **"Made for"** comes from the model's name and labels. It can be wrong. The job map, made after you press Start, does not use it: there the app really runs the model.
- **Quality, speed and time** before the start are rough estimates, fitted to one computer.
- **The test at the end is measured**, but it is a small exam of 24 to 27 questions. A good score does not promise good answers to everything. Try your own questions too.
- **"How it talks"** shows three open answers next to the original's, without a score. Read them yourself. The app can keep a model's quality, but it can't make a model smarter or more talkative than the original.

## The mark on every model

Every finished model carries a small, open mark, so people can see which tool made it:

- its file name ends with `AlaricTool`
- its file information has `general.compressed_with = AI Model Trim by Alaric`

It is only text. It sends nothing, tracks nobody and doesn't change the answers. Please leave it in when you share a model.

## Limits

- **Cutting experts can cost a lot of quality.** In our test, a 64-expert model with 16 experts removed (25.5 GB to 9.8 GB) got 16 of 27 questions right, the original 25 of 27. The app marked it "Don't use this one". It now cuts experts only when the size can't be reached another way.
- Models must be GGUF files that are already on your computer.
- The model family must be supported by llama.cpp b13565. Very new families may need a newer version of this app.
- Models without experts can be compressed but not cut.
- Picture models: only the text part is handled. The app can't make the picture part (the mmproj file) smaller.
- The CPU heat guard works on Linux. On Windows it needs a monitoring tool ([how](docs/how-it-works.md#heat-guard)).
- macOS and ARM are not supported yet.

[How it works](docs/how-it-works.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changes](CHANGELOG.md)

## License

AI Model Trim is **free and open source** under the [Apache License 2.0](LICENSE). Anyone can use, change and share it, at home or in a company of any size. If you share it, keep the license and the [NOTICE](NOTICE) file with it.

**Do you use it in your company?** You don't need to ask or pay. If it helps you, I would be happy to [hear from you](FOR-COMPANIES.md). It is your choice.

**The models are not ours.** A compressed model still follows the license of the original model. Check it before you share or sell anything.

It uses llama.cpp, gguf and NumPy. See [THIRD_PARTY.md](THIRD_PARTY.md). Parts of the code were written with AI help.
