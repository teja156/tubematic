# Voicing with Chatterbox

How to voice your videos with Chatterbox, a free open source voice model, through a speech server you run yourself. Voicing with Chatterbox is experimental. ElevenLabs keeps working, and you can use both in one install.

## What it is and when to pick it

Chatterbox is a text-to-speech model family from Resemble AI. Its code and its model weights are under the MIT licence. Its own repository calls it retired research that has not been maintained since August 2026: it works, and nobody fixes it.

Chatterbox has no server and no login of its own. People run community servers that copy OpenAI's speech route (`POST /v1/audio/speech`). Tubematic talks to that route, so any server that answers it works, whether it runs Chatterbox or another model.

Pick it when you want voiceovers that cost nothing per video, or when you want to clone a voice from a short clip. Keep ElevenLabs when you want delivery tags in the script, exact pronunciation control, or the most reliable caption timing.

Every Chatterbox recording carries an inaudible watermark (Resemble's PerTh). You cannot turn it off.

### Why it is experimental

Onboarding lists the choice as `chatterbox (experimental)`, and **Settings** shows an **Experimental** tag beside the server address and beside every voice on your server. Three things stand behind the label:

- Captions and scene timing come from a speech recogniser, so they are less exact than with ElevenLabs, and exact only for English. See [Caption timing](#caption-timing).
- Voicing is slow without a GPU on the server.
- Nobody maintains Chatterbox, and each community server behaves a little differently.

An ElevenLabs voice is the dependable choice for a video you plan to publish without checking its captions.

## What you need

You need a speech server that you run yourself. Tubematic does not install or bundle one. These community servers are examples, and none of them belongs to Tubematic:

| Server | Notes |
|---|---|
| `devnen/Chatterbox-TTS-Server` on GitHub | MIT licence, ready CPU and NVIDIA Docker images. Tubematic was tested against this one |
| `travisvn/chatterbox-tts-api` | Has no key |
| LocalAI | Has an API key of its own |

Most Chatterbox servers have no key at all.

A GPU is what Chatterbox is meant for. On a busy 6-core CPU with no GPU, a 30 second narration took about two minutes.

## The server address

Tubematic needs two settings: the address of your server, and an optional key. When you set a key, Tubematic sends it as a Bearer token.

These address forms work, with or without a trailing slash:

- `http://host:8004`
- `http://host:8004/v1`

The address must start with `http://` or `https://`. It cannot hold a user name, a password, a `?` or a `#`.

Tubematic's services run in Docker containers. `localhost` in the address would mean the container itself, so it cannot reach a server on your machine. Use one of these instead:

| Where the server runs | Address to enter |
|---|---|
| The same machine as Tubematic | `http://host.docker.internal:8004` (this works on Linux too) |
| Another machine | `http://192.168.1.50:8004`, with that machine's network address |
| A server behind HTTPS | `https://speech.example.com` |

The server must listen on an address the containers can reach. A server bound only to 127.0.0.1 is out of reach.

## Setting it up

### During onboarding

1. Run `python3 onboard.py` from the install directory.
2. At the first question of the keys step, **Voice provider**, choose `chatterbox (experimental)`.
3. Enter the **Chatterbox server address**.
4. Enter the **Chatterbox server key**, or leave it blank if your server has none.
5. Pick the **Voice on your server**. The wizard contacts your server once to check the address and read its voice names. It shows a pick list when the server lists its voices, and asks you to type the name otherwise.

That voice becomes the default voice. A fresh Chatterbox install starts without the two pre-loaded ElevenLabs voices. `--full-questionnaire` also asks for the **Model name on your server**, which defaults to `chatterbox`.

### On an existing install

1. Open **Settings → API Keys**.
2. Enter the **Chatterbox server address**, which sits right after the ElevenLabs field.
3. Enter the **Chatterbox server key** if your server has one.
4. Open **Settings → Voice** and add a voice. Open its model menu and choose **Own server (Chatterbox)**.
5. Type the voice's name on your server into the voice ID field. On the common Chatterbox server this is a file name such as `Emily.wav`.
6. Set the **model name**. It defaults to `chatterbox`, and Tubematic sends it to the server as the model.
7. Press **▶** to hear a sample.

The Voice tab shows a warning when the list holds a server voice and no address is set. The preview button costs nothing for a server voice, and the first play waits for the server. The ID of a voice you preview may hold only letters, digits, dot, dash and underscore.

## Voices and cloning

There is one voice list, on **Settings → Voice**. Each voice has a model. A voice on an ElevenLabs model is spoken by ElevenLabs. A voice on **Own server (Chatterbox)** is spoken by your server. Both kinds can sit in one list, and a script can use one of each, with a voice for each speaker. See [Settings](05-settings.md#voice).

Chatterbox clones a voice from a short reference clip of about 10 seconds. Chatterbox Turbo needs more than 5 seconds. You upload the clip to your own server, because every community server handles uploads in its own way and Tubematic has no upload button. The common server has an upload button in its own web page.

1. Upload the clip to your server.
2. Open **Settings → Voice** in Tubematic and add a voice on **Own server (Chatterbox)**.
3. Enter the clip's name on the server as the voice ID, for example `my-voice.wav`.

Clone only a voice you have the right to use.

## What differs from ElevenLabs

These rows apply to a video voiced by a server voice.

| Area | With your own server |
|---|---|
| Cost | Nothing. The video's **Cost** panel shows an **Own speech server** line at $0.00 and no ElevenLabs credits |
| Captions and scene timing | Timed by a speech recogniser, and slightly less exact than ElevenLabs. See [Caption timing](#caption-timing) |
| Pauses | Explicit pauses work and are exact, because Tubematic inserts the silence itself. The agent writes them |
| Pronunciation | The pronunciation lexicon and respellings work. Exact phoneme and IPA pronunciation are ElevenLabs only |
| Delivery tags | Emotion or delivery tags in brackets are ElevenLabs only. The agent is told so, and writes no tags for a server voice |
| Speed | Voice speed works with the same range as for ElevenLabs voices. Tubematic stretches the recording and keeps the pitch |
| Pace | It depends on the voice. One stock Chatterbox voice read in 30 seconds what an ElevenLabs voice read in 38. A cloned voice kept the pace of its clip. Change the voice's speed to adjust it |

### Caption timing

ElevenLabs returns the time of every word. A speech server returns only audio. Tubematic asks the server for one sentence at a time and times the words with a small English speech recogniser that ships inside Tubematic. Against ElevenLabs' own timings it is about 0.06 seconds off at the median.

For narration in a language other than English, or when the recogniser hears nothing it recognises, Tubematic places words by their length. That is about twice as far off, so captions can run slightly ahead of or behind the voice.

## Using both

Keep your ElevenLabs key and add the server address. Voices on ElevenLabs models use ElevenLabs. Voices on **Own server (Chatterbox)** use your server. You can mix them in one video by giving each speaker a voice. See [Read and approve scripts](03-using-tubematic.md#3-read-and-approve-scripts).

The agent writes the script for the voice's model, so pick the voice before you approve the script.

## When it does not work

The agent posts the error as a comment on the video, and the video stays at Voicing. Fix the cause, and the next scheduled run voices it. If the video is also marked STUCK, press **Retry agent**.

| Symptom | Cause | Fix |
|---|---|---|
| The comment says the server address is not set | **Chatterbox server address** is empty | Enter it on **Settings → API Keys** |
| The comment says the server did not answer | Wrong address, the server is down, or the containers cannot reach it | Check the address, start the server, and use `host.docker.internal` or the machine's network address instead of `localhost` |
| The server answered 401 or 403 | The key is wrong or missing | Enter the key on **Settings → API Keys** |
| The server answered 404 | The address, the voice name or the model name is wrong | Check each against what your server lists |

## Going back to an older version

Tubematic 2.4.x reads a voice list that holds a server voice as empty. Remove the server voices before you go back, or add your voices again afterwards. See [Upgrading](07-upgrading.md).

For how the voice engine works inside, see [Scripting and Voice](../developer/08-scripting-and-voice.md).
