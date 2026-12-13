# Voice scenario suite

Every voice workflow in the app (home commands, recording, naming the voices, the conversation page, People,
Search, Promises, Settings, hands-free, spoken replies, failures), in English, Hindi and Telugu, with and without
a working key. It drives the real app in headless Chromium with Playwright.

Run against a WhoSaid server (Docker, `docker compose up --build`, or any port):

```sh
cd scripts/voice && npm install && npx playwright install chromium   # once
node run.mjs --base http://127.0.0.1:3000                            # logic layer, about 10 minutes
node e2e.mjs --base http://127.0.0.1:3000 --corpus <clips dir>       # real clips through the real server
```

`run.mjs` options: `--only name.,conv.ask` (scenario id prefixes), `--mode key,offline`, `--lang hi`,
`--jobs 4`, `--headed`, `--json results.json`. Each run prints `PASS` or `FAIL` with the reason, then a
summary. Exit code 0 only when everything passed.

## Two layers

**Logic (`run.mjs`, `scenarios.mjs`, `utterances.mjs`).** The app is real; the microphone, the browser's
speech recogniser and speech-to-text are test doubles. Each utterance in `utterances.mjs` says what the server's
speech-to-text returns, what the browser's recogniser writes in each app language, and what a working language
model answers. Understanding is either stubbed or the server's real rules, by mode:

| mode | what it stands for |
|---|---|
| `key` | Sarvam key working: server words, model understanding (stubbed as the contract says) |
| `offline` | key set but Sarvam refuses it (no credit) or no internet: words from the models on this computer, the server's real rules, no spoken replies. The finale fallback. |
| `nokey` | no key: words from the models on this computer, the server's real rules |
| `bare` | no key and no speech models: the browser's words only |
| `old` | the understanding endpoint as it was before 12 Dec (`{intent, name}` only) |
| `down` | understanding and speech-to-text both failing (500/502): the browser's words and its own rules |

Every run also fails when two browser recognisers were live at once, on any page error, and when the app
listened while it was speaking aloud.

Scenarios are data (`scenarios.mjs`): steps such as `['tap']`, `['say', 'nameRahul']`, `['silence']`,
`['wake', 'who said go home']`, `['expect', { hash, bar, askAll, speaker, person }]`. Scenarios that use the
demo conversation (the server keeps a single copy of it) or save voices run one at a time after the rest.

**End-to-end (`e2e.mjs`).** Recorded clips (WAV, with a `manifest.json` listing `file` and `dur`) are played
into the app's microphone; nothing is stubbed. With a working Sarvam key this spends credit: about 1 to 3
seconds of audio per clip and at most one model call per clip; the run prints the seconds sent.

The suite creates demo conversations and deletes them (and any voice it saved) when each run ends. Point it at
a test server, not one holding real conversations.

Start that test server with `RATE_LIMIT_SCALE=1000` (for example `docker run -d -e RATE_LIMIT_SCALE=1000 -p 3093:3000
whosaid`): the suite loads the demo a few hundred times, and the default limits answer 429 long before the end.
