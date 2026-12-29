# Flow manual-download requirement

The standalone `flow_download_zip.mjs` browser/download helper must be removed. Agents must use the Google Flow skill's browser steps and the Flow project UI to operate and download images. The skill may point to a pure evidence/manifest validator, but that module must not connect to CDP, click Flow controls, download or extract files.

The render gate must remain fail-closed. A valid run still needs a fresh project URL, the current run's browser lease, captured generation completion/model evidence, a recorded attachment of the requested reference, a completed project download, exact scene-to-file mapping, and matching per-scene source and landed-byte hashes. Missing, ambiguous, hand-authored, or contradictory evidence must not pass.

Update the source and installed skill together, remove the downloader source and installed copy, update the content-studio receipt contract and tests, then verify both repositories before reporting completion.
