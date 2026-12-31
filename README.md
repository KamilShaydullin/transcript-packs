<a href="https://supadata.ai/r/50KDPRBN" rel="sponsored"><img src="assets/banner.svg" alt="Get your free Supadata API key (referral link)" width="100%"></a>

# transcript-packs

Turn a list of videos into a few readable Markdown files of timestamped transcripts.

<a href="https://supadata.ai/r/50KDPRBN" rel="sponsored" target="_blank"><img src="https://supadata.ai/badge/powered-by-supadata-light.svg" alt="Powered by Supadata" width="232" height="54" /></a>

Short videos make for tiny transcripts. Fifty of them are fifty files nobody opens, and fifty separate prompts if you
want a language model to read them. This tool joins them into packs of a size you choose. Every video keeps its title
and link, and every paragraph links back to its moment in the video.

```markdown
## Me at the zoo

https://www.youtube.com/watch?v=jNQXAC9IVRw

[0:01](https://youtu.be/jNQXAC9IVRw?t=1) All right, so here we are, in front of the elephants ...
```

## Install

Python 3.10 or newer.

```
pip install -r requirements.txt
```

Get a key at [supadata.ai](https://supadata.ai/r/50KDPRBN) (referral link) and set it:

```
export SUPADATA_API_KEY=your_key        # macOS, Linux
$env:SUPADATA_API_KEY = "your_key"      # Windows PowerShell
```

## Use

```
python transcript_packs.py examples/talks.txt --dry-run     # what would be requested
python transcript_packs.py examples/talks.txt               # writes packs/pack_001.md, ...
python transcript_packs.py --playlist PLAYLIST_LINK --pack-tokens 50000
```

A list file has one link per line, optionally followed by `|` and a title. Lines that start with `#` are skipped.

| Option | Meaning | Default |
|---|---|---|
| `--out` | folder for the packs and the cache | `packs` |
| `--pack-tokens` | size of a pack, estimated at 4 characters a token | 20000 |
| `--max-requests` | most transcript requests of one run | 100 |
| `--lang` | preferred caption language | `en` |

## Credits

- Only existing captions are requested (`mode=native`), one credit a video. A video without captions also costs a
  credit; it is remembered and not asked again. `--playlist` needs one more request to list the videos.
- Every transcript is stored in `packs/cache`. A second run, or a new pack size, requests nothing it already has.
- The run stops when the credits are used up. Run it again later and it continues with the rest.

## Limits

- A transcript is never split, so one very long video is a pack of its own, above the size you asked for.
- Automatic captions contain mistakes, above all in names and numbers. Check a quote against the video.
- Transcripts belong to the people who made the videos. Keep the packs for your own notes.

## Tests

```
pip install pytest
pytest
```

MIT licence.
