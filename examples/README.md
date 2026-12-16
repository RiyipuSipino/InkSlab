# Examples

These files are small integration examples, not font deliverables.  The
`fonts/` directory is intentionally absent and ignored.

## Single master

```powershell
inkslab init-config examples/inkslab.json --force
inkslab build fonts/ExampleMing-Regular.ttf -o build/ExampleMing-SongHei-Regular.ttf `
  --config examples/inkslab.json `
  --family "Example Ming SongHei" --style Regular --weight 400 --jobs 2 `
  --report build/example-regular.json
inkslab audit fonts/ExampleMing-Regular.ttf build/ExampleMing-SongHei-Regular.ttf
inkslab audit-terminals fonts/ExampleMing-Regular.ttf build/ExampleMing-SongHei-Regular.ttf
inkslab specimen fonts/ExampleMing-Regular.ttf build/ExampleMing-SongHei-Regular.ttf `
  --out-png build/example-specimen.png
```

`examples/inkslab.json` is the full default configuration.  The example uses
automatic target calibration; add `"mode": "fixed", "value": 142` to the
`target` section (or pass `--target-v 142`) for an explicit target.

## Four-master family

`family.example.json` demonstrates one shared configuration and four source
masters.  It expects the source fonts under `fonts/` and writes to
`build/family/`.

```powershell
python examples/build_family.py --manifest examples/family.example.json `
  --config examples/inkslab.json --jobs 2
```

Each member can override `target`, `params`, `weight`, `version`, and `style`.
The script resolves paths relative to the manifest and writes one build report
per member plus a family summary.  It is a thin wrapper around
`inkslab.build_master`; a production family manager can use the same API.

## Variable source fonts

InkSlab deliberately refuses variable fonts instead of silently using only
their default instance.  Instantiate the weights first with fontTools:

```python
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

font = TTFont("fonts/NotoSerifSC-VF.ttf")
static = instantiateVariableFont(font, {"wght": 400}, updateFontNames=True)
static.save("fonts/NotoSerifSC-Regular-static.ttf")
```

Then run `inkslab` on the static instance.  See `docs/OPEN_SOURCE.md` for the
license implications of generated masters.
