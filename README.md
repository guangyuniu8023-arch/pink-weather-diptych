# pink-weather-diptych (粉色天气双拼)

In-app Agent skill: pink lavender weather-offline cloud diptych video (粉色天气双拼, 30fps 3s MP4) with 1:1 cloud window and falling color-flipping stars

- **Effect ID**: `b5-01`
- **Output**: MP4 720×960 · 3.0s
- **In-App Compliant**: 100% offline deterministic rendering (Python stdlib + Pillow + NumPy + ffmpeg), bundled OFL fonts, zero external APIs or runtime downloads, validated with `creation-skill-creator` 7-gate strict preflight (`0 errors, 0 warnings`).

## Quick Usage

See [SKILL.md](SKILL.md) for the full in-app execution contract and [references/params.md](references/params.md) for all JSON parameters.

```bash
python3 scripts/render.py --out outputs --config-json '{"source": "input.jpg"}'
```

## License

MIT (see [LICENSE](LICENSE); bundled fonts licensed under SIL OFL 1.1 in `assets/fonts/OFL.txt`).
