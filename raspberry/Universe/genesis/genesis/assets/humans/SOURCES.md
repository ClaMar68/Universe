# Genesis human benchmark assets

The two model archives are adapted from the MakeHuman core graphics assets,
released under CC0-1.0. They are original Genesis configurations of that public
domain mesh, not scans of specific people.

Upstream repository: https://github.com/makehumancommunity/makehuman
Pinned source revision: `a8bc2d54ff0ac92e78ff71431b1023eda42bf482`

- Base topology: [base.obj](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/data/3dobjs/base.obj).
- Adult male morph: [caucasian-male-young.target](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/data/targets/macrodetails/caucasian-male-young.target).
- Adult female morph: [caucasian-female-young.target](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/data/targets/macrodetails/caucasian-female-young.target).
- Skin weights: [default_weights.mhw](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/data/rigs/default_weights.mhw).
- License: https://static.makehumancommunity.org/about/license.html
- CC0 legal text: https://creativecommons.org/publicdomain/zero/1.0/legalcode

The MakeHuman code is not bundled or reused; only the CC0 mesh, morphs and weights.
Genesis converts the mesh to metre scale, uses the tights surface for neutral
benchmark clothing, creates colored eyes and scalp/skin vertex colors and
reduces the original skin weights to eight moving limb segments plus torso.
The color palette is procedural. This is not a photoreal skin scan, a complete
anatomical rig, an ethnic classification of the agents, or a simulated clothing
decision. The adult shapes merely provide reproducible visual test cases.

The asset compiler `Genesis/tools/build_test_humans.py` accepts a folder
containing the four named source files, generates the two compressed NPZ files
and requires NumPy. Both assets ship with the project; runtime needs no
downloads or MakeHuman installation. The compiler also accepts an intermediate
JSON containing the parsed groups, morphed positions and collapsed weights.

## Genesis World 1.1 (separate adult models)

`world_adam.npz` and `world_eva.npz` are additional CC0-derived adult body
assets for the manual continent mode. They use the full `body` surface of the
same base topology (not the tights helper surface), the same skin weights,
and the following different adult morphs at the pinned revision:

- [african-male-young.target](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/data/targets/macrodetails/african-male-young.target)
- [african-female-young.target](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/data/targets/macrodetails/african-female-young.target)

Procedural skull, jaw, brow, skin, hair and eye modifications are artistic
approximations inspired by early humans, not fossil-derived reconstructions.
The original body topology determines anatomical detail; there is no separate
medical anatomy or reproduction simulation. Source morph labels are technical
asset names, not claims about the ethnicity of prehistoric people. From the
Genesis directory, regenerate both archives with NumPy installed:

```
python tools/build_world_humans.py <source-directory>
```

The source directory must contain `base.obj`, both African morphs listed above,
and `default_weights.mhw`. The old benchmark assets and compiler are unchanged.
