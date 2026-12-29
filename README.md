# Cloth Split

[한국어](README.ko.md) · [Live web demo](https://YOUR-ACCOUNT.github.io/YOUR-REPO/)

Turn a one-piece rigged character into a body plus real, simulated clothing.

Many character models, especially scanned or AI-generated ones, are a single mesh with the clothes fused to the body. When they move, skirts and capes bend like rubber. Cloth Split finds the loose clothing, cuts it off, fills in the body underneath with a virtual human ([Anny](https://github.com/naver/anny)), and simulates the cloth in Blender.

![Hanbok: original skinning, split with cloth physics, layers](docs/media/hanbok.webp)

![Nomad: original skinning, split with cloth physics, layers](docs/media/nomad.webp)

Left: original skinning. Middle: after splitting, with cloth physics. Right: the layers (orange = cloth, purple = ribbons and ornaments, green = filled-in body, gray = original mesh).
Full videos: [hanbok.mp4](docs/media/hanbok.mp4), [nomad.mp4](docs/media/nomad.mp4)

## Features

- Works on any rigged humanoid in a T-pose or A-pose, including stylized proportions
- Choose which regions count as cloth, or paint them on the model
- Separate parts (sleeves, sash, cape…) with their own fabric and motion
- Handles torn and layered garments: tears are stitched, touching layers do not push each other apart, hard ornaments keep their shape
- Browser dashboard in English and Korean, plus a full command line
- Exports a rigged GLB or FBX, or baked cloth as Alembic

## Install

You need Python 3.13. The Blender app is not required; Blender runs as a Python module (`bpy`).

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

On Windows, use `.venv\Scripts\pip` instead. Once `.venv` exists, `clothsplit.py` switches to it automatically, so you can start it with any Python 3. The install takes about 2 GB. If pymeshlab fails to load on Linux, run `apt install libopengl0`.

Developed and tested on macOS (Apple silicon). Windows and Linux are untested.

## Dashboard

```bash
python3 clothsplit.py ui
```

Your browser opens the dashboard. Drop in a `.glb`, `.fbx` or `.blend` file and work through the tabs. The server only accepts connections from your own computer.

| Tab | What it does |
|---|---|
| Model | Check the bone mapping. Yellow bones were guessed from the skeleton, red ones need to be assigned. |
| Body | Fit the virtual body and correct the width and depth of each body part. |
| Region | Choose regions to treat as cloth, paint by hand, and set the gap and cleanup options. |
| Parts | Correct the split by painting, add parts, and set motion and fabric for each. |
| Physics | Fabric, stiffness, collision, mesh density, test motion, playback. |
| Export | GLB, FBX, Alembic. |

The dot on each tab is green when the result is current and yellow when a setting changed. Only the stages affected by a change are recomputed. Switch language at the top right; the first visit follows your browser language.

As a guide, the nomad sample above (about 156,000 triangles) takes roughly two and a half minutes from import to finished physics on an Apple M5.

## Command line

```bash
python3 clothsplit.py run model.glb -o projects/name                  # whole pipeline
python3 clothsplit.py run model.glb --region lower --region cuff_l,cuff_r
python3 clothsplit.py run projects/name --set split.seed_cm=3 --set cloth.preset=silk
python3 clothsplit.py run projects/name --body thigh=1.15 --body chest.depth=0.9
python3 clothsplit.py run projects/name --bone LeftArm=arm_L_01 --bone-role tail_01=body
python3 clothsplit.py run projects/name --part "Sleeves:preset=silk,regions=sleeve_l+sleeve_r" --part "ribbon:motion=cloth"
python3 clothsplit.py run projects/name --until split --export glb,fbx
```

`params`, `regions`, `bones`, `parts` and `status` list settings and state; `-h` shows every option. The command line and the dashboard share the `config.json` in each project folder. To reuse settings on another model, pass `--config other/config.json`.

Messages follow your system language. Override it with `--lang en` or `--lang ko`, or set `CLOTHSPLIT_LANG`.

## How it works

1. **Import** cleans the mesh, finds the front, and maps the rig to standard bones by name or by structure.
2. **Body fitting** poses and shapes the virtual human to match the joints and the visible silhouette. Bodies more than 1.3× off human proportions are stretched per bone.
3. **Cloth split** marks surfaces that sit far from the virtual body or are thin walls with nothing behind them, grows them into garments, and separates ribbons. The hidden body is filled in from the virtual human, and pinning fades out from the cut line.
4. **Cloth physics** simulates a coarser remeshed copy, and the original detailed cloth follows it along the surface. Tears caused by remeshing are stitched. Faces that already touch at rest are left out of self-collision, because they would push each other apart. Hard ornaments move rigidly, and long hanging ends swing on their own.

All cm and mm settings assume a 170 cm person and are scaled to the character.

## Output

Each project folder contains:

| File | Contents |
|---|---|
| `input.blend` | Cleaned input. Your source file is never modified. |
| `split.blend` | `Body_kept` (original), `Body_proxy` (filled body), `Cloth`, `Ribbon`, `Collider` |
| `sim.blend` | The above plus the simulation meshes. Open in Blender 5.3 or later and play from frame 1 without skipping. |
| `export/` | GLB, FBX and Alembic at the original scale and orientation, and `parts.json` with the physics values. Pin weights are in the vertex color `Pin` (FBX) or the attribute `_PIN` (GLB). |

To use your own animation, change the rig's action in `sim.blend` and play it again.

To render a comparison video like the ones above, run this inside a project folder. It writes an MP4 and an animated WebP:

```bash
../../.venv/bin/python ../../s7_video.py name.mp4
```

## Web demo

`docs/` contains the dashboard as a static page with the precomputed hanbok sample. It needs no installation and no server-side code. You can switch views, play the simulation, and try painting parts. Processing new models needs Blender and PyTorch, so it only works in the installed version.

To publish it from a copy of this repository, open **Settings → Pages**, choose **Deploy from a branch**, and select your branch and the `/docs` folder. The demo appears at `https://<account>.github.io/<repository>/` after a minute or two.

To view it on your own computer, start a web server; opening `index.html` directly does not work:

```bash
python3 -m http.server 8000 --directory docs
```

Then open http://localhost:8000.

To rebuild it with your own projects, compute them first and list one or more:

```bash
.venv/bin/python build_web.py projects/name
```

Visitors can download the geometry of any model you include, so only include models you may share.

## Limitations

- Humanoids with two arms and two legs only, with three joints per limb, in a T-pose or A-pose.
- The thickness of body parts fully hidden by clothing is an estimate. Correct it in the Body tab if needed.
- Cut lines follow the original triangles and can look jagged on coarse meshes.
- Ribbon detection uses horizontal cross-sections and misses ribbons that lie horizontally. Paint those by hand.
- Filled-in body areas have a single color.
- Shape keys are lost on import, and quads become triangles.
- Very long limbs or floor-length skirts can leave a small share of cloth vertices inside the body (up to 1.1% in our tests).

## Code

| File | Role |
|---|---|
| `clothsplit.py`, `server.py`, `web/` | Command line, dashboard server, dashboard |
| `pipeline.py`, `params.py`, `regions.py` | Stage runner and change tracking, all settings, body regions |
| `s0_import.py` … `s6_export.py` | The stages, each runnable on its own |
| `follow.py`, `strips.py`, `shape.py`, `common.py` | Cloth binding and stitching, hanging ends, body shape, bone mapping |
| `s1_make_test.py` | Generates synthetic characters with known ground truth |
| `s7_video.py`, `build_web.py` | Comparison video, web demo builder |
| `docs/` | Web demo (GitHub Pages) and the media in this README |
| `i18n.py`, `web/i18n.js`, `web/en.json` | Translation. Text in the code is Korean; `en.json` maps it to English. |

Adding a line to the table in `params.py` adds that setting to both the command line and the dashboard. Code comments are in Korean.

## Third-party licenses

This project imports these packages and does not bundle them: `bpy` (GPL-3.0), `pymeshlab` (GPL-3.0), Anny (code Apache-2.0, MakeHuman-based assets CC0), PyTorch (BSD-style), `trimesh` and `rtree` (MIT), SciPy (BSD), `embreex` (BSD-style). Anny's optional `smplx` topology is non-commercial and is not used here.

The characters shown above are for demonstration only and are not covered by the license of this code. The original model files are not included, but the web demo contains the geometry of the hanbok sample.
